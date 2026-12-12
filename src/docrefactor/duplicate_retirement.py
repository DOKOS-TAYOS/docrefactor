"""Explicit sibling duplicate archival evidence, never authority to move.

Byte comparison is confined to preview/save with explicit consent. Saved
evidence is historical, not a live equality or deletion guarantee.
"""
from __future__ import annotations

import hashlib
import re
import sqlite3
from contextlib import ExitStack
from pathlib import PurePosixPath

from . import duplicates, placement
from .core import AuditError, Config

MAX_MEMBERS = 16
MAX_FILE_BYTES = 4 * duplicates.CHUNK
MAX_READ_BYTES = 64 * duplicates.CHUNK
UUID = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", re.ASCII)
DIGEST = re.compile(r"[0-9a-f]{64}", re.ASCII)


def binding(db: sqlite3.Connection, config: Config, source: str, root_index: int,
            result: dict, excluded: list[str] | None, keep: str,
            *, confirmed_read: bool = False, historical_digest: str | None = None) -> dict:
    if (type(keep) is not str or UUID.fullmatch(keep) is None
            or result.get("planning_mode") != "manual" or excluded not in (None, [])):
        raise AuditError("invalid_duplicate_retirement_binding")
    candidates = result["candidates"]
    ids = [keep, *sorted(item["item_id"] for item in candidates)]
    if not 2 <= len(ids) <= MAX_MEMBERS or len(set(ids)) != len(ids):
        raise AuditError("invalid_duplicate_retirement_selection")
    if historical_digest is None:
        if confirmed_read is not True:
            raise AuditError("explicit_duplicate_retirement_read_required")
    elif (confirmed_read is not False or type(historical_digest) is not str
          or DIGEST.fullmatch(historical_digest) is None):
        raise AuditError("invalid_duplicate_retirement_evidence")
    scan_id = result["scan_id"]
    rows = []
    for item in ids:
        row = db.execute("SELECT * FROM entries WHERE scan_id=? AND source_id=? AND item_id=?",
                         (scan_id, source, item)).fetchone()
        if (row is None or row["kind"] != "file" or row["nlink"] != 1
                or not placement._visible(config, root_index, row["relative_path"], "file", row["size"])):
            raise AuditError("invalid_duplicate_retirement_selection")
        rows.append(row)
    retained = rows[0]
    parent, size = retained["parent_path"], retained["size"]
    if (type(size) is not int or not 0 <= size <= MAX_FILE_BYTES
            or size * len(rows) > MAX_READ_BYTES):
        raise AuditError("duplicate_retirement_read_limit")
    if (any(row["parent_path"] != parent or row["size"] != size for row in rows)
            or len({(row["device"], row["inode"]) for row in rows}) != len(rows)
            or any(row["inode"] == "0" for row in rows)
            or any(placement._key(PurePosixPath(item["target_path"]).parent.as_posix())
                   == placement._key(parent) for item in candidates)):
        raise AuditError("invalid_duplicate_retirement_selection")
    observation = historical_digest
    if observation is None:
        sha = hashlib.sha256()
        try:
            # One bounded simultaneous comparison, all handles revalidated
            # by the existing snapshot checks before any result is published.
            with ExitStack() as stack:
                streams = [stack.enter_context(duplicates.verified_open(
                    db, scan_id, config.roots[root_index], source, row)) for row in rows]
                remaining = size
                while remaining:
                    length = min(duplicates.CHUNK, remaining)
                    raw = duplicates.read_exact(streams[0], length)
                    sha.update(raw)
                    for stream in streams[1:]:
                        if duplicates.read_exact(stream, length) != raw:
                            raise AuditError("duplicate_retirement_content_differs")
                    remaining -= length
        except OSError as exc:
            raise AuditError("duplicate_retirement_read_unavailable") from exc
        # The scoped digest binds the comparison, not a portable raw hash.
        observation = placement._digest(["duplicate-retirement-v1", config.scope_digest,
                                         scan_id, source, ids, sha.hexdigest()])
    return {"keep_item_id": keep, "keep_path": retained["relative_path"],
            "comparison_digest": observation, "compared_item_ids": ids,
            "comparison_bytes": size * len(rows), "evidence": "historical_selected_byte_equality",
            "live_equality_verified": False, "archive_authorized": False,
            "eligible_for_removal": False}
