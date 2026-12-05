"""Explicit local-path selection for a new trusted-copy workspace.

Selection inspects only directory components, not descendants or contents.
It does not establish effective permissions, source immutability or locality
of a mounted filesystem. Existing configuration and policy state are never
modified or migrated.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
from pathlib import Path
from typing import Sequence

from .core import AuditError, Config, overlaps, plain_directory
from .storage import database

MAX_ROOTS = 32


def _absolute(path: Path) -> Path:
    if ".." in path.parts or not path.is_absolute():
        raise AuditError("absolute_selection_path_required")
    if os.name == "nt" and (path.drive.startswith("\\") or
                            any(":" in part for part in path.parts[1:])):
        raise AuditError("unsupported_selection_path")
    return path


def preview(workspace: Path, roots: Sequence[Path], *, max_depth: int = 64,
            max_entries: int = 100000) -> dict[str, object]:
    workspace = _absolute(workspace)
    plain_directory(workspace.parent)
    if os.path.lexists(workspace):
        raise AuditError("selection_workspace_exists")
    if not workspace.name or not 1 <= len(roots) <= MAX_ROOTS:
        raise AuditError("invalid_source_selection")
    if type(max_depth) is not int or not 1 <= max_depth <= 128:
        raise AuditError("invalid_max_depth")
    if type(max_entries) is not int or not 1 <= max_entries <= 10000000:
        raise AuditError("invalid_max_entries")
    parent = workspace.parent.resolve(strict=True)
    workspace = parent / workspace.name
    selected: list[Path] = []
    identities: set[tuple[int, int]] = set()
    observations = []
    for path in roots:
        candidate = _absolute(path)
        plain_directory(candidate)
        root = candidate.resolve(strict=True)
        info = root.stat()
        key = (info.st_dev, info.st_ino)
        if overlaps(workspace, root):
            raise AuditError("state_or_config_inside_source")
        if any(overlaps(root, other) for other in selected):
            raise AuditError("overlapping_roots")
        if key[1] and key in identities:
            raise AuditError("aliased_roots")
        selected.append(root)
        identities.add(key)
        observations.append({"index": len(selected) - 1, "path": str(root),
                             "device": info.st_dev, "inode": info.st_ino,
                             "identity_available": bool(info.st_ino)})
    parent_info = parent.stat()
    result = {
        "workspace": str(workspace), "workspace_parent_identity": [parent_info.st_dev, parent_info.st_ino],
        "roots": observations, "max_depth": max_depth, "max_entries": max_entries,
        "selection_kind": "explicit_new_trusted_copy_workspace",
        "source_contents_read": False, "source_modified": False,
        "effective_access_verified": False, "local_filesystem_verified": False,
        "read_only_mount_verified": False, "existing_policies_imported": False,
        "cloud_enabled": False, "source_writes_enabled": False,
    }
    digest = hashlib.sha256(json.dumps(result, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
    return {**result, "selection_digest": digest, "status": "preview"}


def create(workspace: Path, roots: Sequence[Path], selection_digest: str, *,
           confirmed: bool = False, max_depth: int = 64,
           max_entries: int = 100000) -> dict[str, object]:
    if confirmed is not True:
        raise AuditError("explicit_source_selection_required")
    if not isinstance(selection_digest, str) or len(selection_digest) != 64 or not selection_digest.isascii():
        raise AuditError("invalid_selection_digest")
    current = preview(workspace, roots, max_depth=max_depth, max_entries=max_entries)
    if not secrets.compare_digest(current["selection_digest"], selection_digest):
        raise AuditError("stale_source_selection")
    destination = Path(current["workspace"])
    # Do not accept an existing workspace, even if it is empty.
    destination.mkdir(mode=0o700, exist_ok=False)
    config_path = destination / "docrefactor.toml"
    # JSON basic strings are compatible with TOML basic strings for these
    # paths, except JSON's surrogate escapes: reject such paths explicitly.
    selected = [item["path"] for item in current["roots"]]
    try:
        for path in selected:
            path.encode("utf-8", errors="strict")
    except UnicodeError as exc:
        raise AuditError("unsupported_selection_path") from exc
    # UTF-8 literal non-ASCII is allowed in TOML. Escape DEL explicitly.
    root_list = json.dumps(selected, ensure_ascii=False).replace("\x7f", "\\u007f")
    contents = (f"schema_version = 1\nroots = {root_list}\n"
                f"max_depth = {max_depth}\nmax_entries = {max_entries}\n"
                "cloud_enabled = false\nsource_writes_enabled = false\n")
    with config_path.open("x", encoding="utf-8") as stream:
        if os.name == "posix":
            os.chmod(config_path, 0o600)
        stream.write(contents)
        stream.flush()
        os.fsync(stream.fileno())
    from .core import load_config

    config = load_config(config_path)
    if tuple(str(root) for root in config.roots) != tuple(selected):
        raise AuditError("source_selection_changed")
    return {**current, "status": "created", "scope_digest": config.scope_digest,
            "root_binding": config.root_binding, "inventory_created": False}


def observed_root(db: sqlite3.Connection, scan_id: str, root_index: int) -> tuple[str, str] | None:
    row = db.execute("SELECT device,inode FROM scan_roots WHERE scan_id=? AND root_index=?",
                     (scan_id, root_index)).fetchone()
    if row is None or row["inode"] == "0":
        return None
    return row["device"], row["inode"]


def status(config: Config, *, scan_id: str | None = None) -> dict[str, object]:
    """Compare directory identity observations, never establish live access rights."""
    from .inventory import select_scan, source_id

    baseline = None
    identities: dict[int, tuple[str, str] | None] = {}
    if os.path.lexists(config.state / "inventory.sqlite3"):
        with database(config.state, create=False, config=config) as db:
            try:
                baseline = select_scan(db, config, scan_id)["id"]
            except AuditError as exc:
                if scan_id is not None or str(exc) != "no_scan_for_current_scope":
                    raise
            if baseline is not None:
                identities = {i: observed_root(db, baseline, i) for i in range(len(config.roots))}
    elif scan_id is not None:
        raise AuditError("no_scan_for_current_scope")
    roots = []
    for index, root in enumerate(config.roots):
        prior = identities.get(index)
        state = "identity_unavailable"
        try:
            plain_directory(root)
            info = root.lstat()
            current = (str(info.st_dev), str(info.st_ino)) if info.st_ino else None
            if current is not None:
                if prior is None:
                    state = "no_baseline_identity"
                else:
                    state = "matches_observation" if current == prior else "identity_changed"
        except (AuditError, OSError):
            state = "root_unavailable"
        roots.append({"root_index": index, "source_id": source_id(root), "identity_status": state})
    return {
        "scope_digest": config.scope_digest, "baseline_scan_id": baseline, "roots": roots,
        "identity_kind": "path_id_and_observed_device_inode",
        "identity_continuity_proven": False, "effective_access_verified": False,
        "filesystem_locality_verified": False, "read_only_mount_verified": False,
        "source_contents_read": False, "source_modified": False,
        "provider_change_token_available": False,
    }
