"""Explicit local extraction of a single inventoried UTF-8 text document."""

from __future__ import annotations

import hashlib
import json
import os
import posixpath
import sqlite3
import subprocess
import sys
import uuid
from pathlib import PurePosixPath

from .core import AuditError, Config
from .duplicates import read_exact, verified_open
from .inventory import now, select_scan, source_id
from .storage import database
from .text_worker import MAX_BYTES, MAX_LINKS

MAX_OUTPUT = 2 * 1024 * 1024
WORKER_SECONDS = 10


def run_worker(raw: bytes, adapter: str) -> dict[str, object]:
    # The worker receives only the explicitly approved bytes via stdin.
    # No source paths or application secrets are supplied. This is not an
    # OS sandbox; parser code is trusted, pure Python and format-limited.
    env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP")
           if key in os.environ}
    try:
        completed = subprocess.run(
            [sys.executable, "-I", "-m", "docrefactor.text_worker", adapter],
            input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=WORKER_SECONDS, env=env, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise AuditError("extraction_timeout") from exc
    if completed.returncode != 0 or len(completed.stdout) > MAX_OUTPUT:
        raise AuditError("extraction_worker_failed")
    try:
        result = json.loads(completed.stdout)
    except (ValueError, UnicodeError) as exc:
        raise AuditError("extraction_worker_failed") from exc
    if not isinstance(result, dict):
        raise AuditError("extraction_worker_failed")
    if result.get("error") in {"file_size_limit", "unsupported_text_encoding",
                               "unsupported_control_characters"}:
        raise AuditError(str(result["error"]))
    if (
        set(result) != {"characters", "lines", "signals", "references", "references_truncated"}
        or any(type(result[k]) is not int or not 0 <= result[k] <= MAX_BYTES
               for k in ("characters", "lines"))
        or not isinstance(result["signals"], dict)
        or set(result["signals"]) != {"email_pattern", "credential_assignment", "private_key_marker"}
        or any(type(v) is not int or not 0 <= v <= MAX_BYTES for v in result["signals"].values())
        or type(result["references_truncated"]) is not bool
        or not isinstance(result["references"], list)
        or len(result["references"]) > MAX_LINKS
    ):
        raise AuditError("extraction_worker_failed")
    for ref in result["references"]:
        if (not isinstance(ref, dict) or set(ref) != {"line", "target"}
                or type(ref["line"]) is not int or not 1 <= ref["line"] <= result["lines"]
                or not isinstance(ref["target"], str) or not 1 <= len(ref["target"]) <= 2048):
            raise AuditError("extraction_worker_failed")
    return result


def resolve_reference(db: sqlite3.Connection, config: Config, scan_id: str,
                      source: str, root_index: int, relative: str,
                      ref: dict[str, object]) -> dict[str, object]:
    target = str(ref["target"])
    result = {"line": ref["line"]}
    # Never fetch, open or echo the raw reference. It may contain credentials,
    # absolute paths, tokens, fragments or external URLs.
    if target.startswith("#"):
        return {**result, "status": "anchor_unverified"}
    if ":" in target or target.startswith(("/", "\\")):
        return {**result, "status": "absolute_or_external_unresolved"}
    if any(c in target for c in ("%", "\\", "?", "\x00")):
        return {**result, "status": "unsupported_reference_syntax"}
    path = posixpath.normpath(posixpath.join(posixpath.dirname(relative), target.split("#", 1)[0]))
    if path == ".." or path.startswith("../") or path.startswith("/"):
        return {**result, "status": "outside_scope"}
    row = db.execute(
        "SELECT item_id,kind FROM entries WHERE scan_id=? AND source_id=? AND relative_path=?",
        (scan_id, source, path),
    ).fetchone()
    if row is None:
        return {**result, "status": "not_observed"}
    if (row["kind"] not in {"file", "directory"}
            or not config.allows("read", root_index, path, directory=row["kind"] == "directory")):
        return {**result, "status": "restricted_or_unsupported"}
    return {**result, "status": "observed_target", "target_item_id": row["item_id"],
            "fragment_unverified": "#" in target}


def extract(config: Config, item_id: str, *, root_index: int = 0,
            confirm_read: bool = False, scan_id: str | None = None,
            max_file_bytes: int = MAX_BYTES) -> dict[str, object]:
    if confirm_read is not True:
        raise AuditError("explicit_content_read_required")
    try:
        valid_id = str(uuid.UUID(item_id)) == item_id
    except (ValueError, AttributeError, TypeError):
        valid_id = False
    if (not valid_id or not 0 <= root_index < len(config.roots)
            or type(max_file_bytes) is not int or not 0 <= max_file_bytes <= MAX_BYTES):
        raise AuditError("invalid_extraction_request")
    with database(config.state, create=False, config=config) as db:
        return extract_in_snapshot(db, config, item_id, root_index=root_index,
                                   scan_id=scan_id, max_file_bytes=max_file_bytes)


def extract_in_snapshot(db: sqlite3.Connection, config: Config, item_id: str, *,
                        root_index: int, scan_id: str | None,
                        max_file_bytes: int = MAX_BYTES) -> dict[str, object]:
    """Internal adapter; caller owns confirmation and scoped DB transaction."""
    root = config.roots[root_index]
    source = source_id(root)
    snapshot = select_scan(db, config, scan_id)
    scan_id = snapshot["id"]
    row = db.execute(
        "SELECT * FROM entries WHERE scan_id=? AND source_id=? AND item_id=?",
        (scan_id, source, item_id),
    ).fetchone()
    if row is None:
        raise AuditError("unknown_item_for_current_scope")
    relative = row["relative_path"]
    if not config.allows("read", root_index, relative, directory=row["kind"] == "directory"):
        raise AuditError("read_restricted")
    if row["kind"] != "file" or row["nlink"] != 1:
        raise AuditError("unsupported_extraction_item")
    suffix = PurePosixPath(relative).suffix.casefold()
    if suffix not in {".txt", ".md", ".markdown"}:
        raise AuditError("unsupported_extraction_format")
    if row["size"] > max_file_bytes:
        raise AuditError("file_size_limit")
    root_row = db.execute(
        "SELECT device FROM entries WHERE scan_id=? AND source_id=? AND relative_path='.'",
        (scan_id, source),
    ).fetchone()
    if root_row is None or root_row["device"] != row["device"]:
        raise AuditError("mount_boundary")
    with verified_open(db, scan_id, root, source, row) as stream:
        raw = read_exact(stream, row["size"])
    adapter = "markdown" if suffix in {".md", ".markdown"} else "text"
    data = run_worker(raw, adapter)
    refs = [resolve_reference(db, config, scan_id, source, root_index, relative, ref)
            for ref in data["references"]]
    return {
        "status": "completed", "scan_id": scan_id, "root_index": root_index,
        "item_id": item_id, "observed_at": now(), "adapter": adapter + "_utf8_v1",
        "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
        "characters": data["characters"], "lines": data["lines"],
        "signals": data["signals"], "sensitivity": "unclassified",
        "sensitivity_coverage": "heuristic_only", "requires_human_review": True,
        "reference_coverage": "limited_inline_markdown" if adapter == "markdown" else "not_evaluated",
        "references_truncated": data["references_truncated"], "references": refs,
        "inventory_status": snapshot["status"], "content_persisted": False,
        "external_access": False, "egress_authorized": False, "eligible_for_removal": False,
    }
