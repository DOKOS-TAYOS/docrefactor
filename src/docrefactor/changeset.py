"""Targeted metadata observations against a complete inventory.

Operator-provided paths are hints, not a trusted change journal. Never
publish a new inventory, infer unchanged unvisited paths, or reuse content
evidence. Only previously observed parent directories may be traversed.
"""

from __future__ import annotations

import os
import sqlite3
import stat
from pathlib import Path, PureWindowsPath
from typing import Sequence

from .core import AuditError, Config
from .change_source import active_scan
from .duplicates import fingerprint, verified_path
from .inventory import _kind, now, select_scan, source_id
from .sources import observed_root
from .storage import database

MAX_PATHS = 128
MAX_PATH_LENGTH = 4096
MAX_TOTAL_LENGTH = 65536


def _validate(config: Config, paths: Sequence[str]) -> tuple[str, ...]:
    if isinstance(paths, str) or not 1 <= len(paths) <= MAX_PATHS:
        raise AuditError("invalid_change_set_size")
    seen: set[str] = set()
    total = 0
    for relative in paths:
        if not isinstance(relative, str) or not 1 <= len(relative) <= MAX_PATH_LENGTH:
            raise AuditError("invalid_change_path")
        total += len(relative)
        parts = relative.split("/")
        if (len(parts) > config.max_depth or any(
                not part or part in {".", ".."} or "\\" in part or ":" in part
                or any(ord(char) < 32 or ord(char) == 127 for char in part)
                for part in parts)):
            raise AuditError("invalid_change_path")
        if os.name == "nt" and any(
                part.endswith((" ", ".")) or "~" in part
                or PureWindowsPath(part).is_reserved() for part in parts):
            raise AuditError("ambiguous_windows_change_path")
        try:
            relative.encode("utf-8", errors="strict")
        except UnicodeError as exc:
            raise AuditError("invalid_change_path") from exc
        key = relative.casefold() if os.name == "nt" else relative
        if key in seen:
            raise AuditError("duplicate_change_path")
        seen.add(key)
    if total > MAX_TOTAL_LENGTH:
        raise AuditError("invalid_change_set_size")
    return tuple(paths)


def _allowed(config: Config, root_index: int, relative: str) -> bool:
    # Kind is unknown before lstat. Conservatively check both possibilities.
    return all(config.allows(operation, root_index, relative, directory=directory)
               for operation in ("scan", "read") for directory in (False, True))


def _metadata(info: os.stat_result) -> dict[str, object]:
    kind = _kind(info)
    return {"kind": kind, "size": info.st_size if kind == "file" else None,
            "mtime_ns": info.st_mtime_ns, "device": str(info.st_dev),
            "inode": str(info.st_ino), "mode": stat.S_IMODE(info.st_mode),
            "nlink": info.st_nlink}


def _leaf(path: Path, root: Path, relative: str, root_device: str) -> os.stat_result | None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if (_kind(info) not in {"file", "directory"} or not info.st_ino
            or str(info.st_dev) != root_device):
        raise AuditError("unsupported_change_item")
    # Reject alternate spellings of existing paths on Windows, including
    # short-name aliases. This is not a general alias or race-proof sandbox.
    if os.name == "nt" and path.resolve(strict=True).relative_to(root).as_posix() != relative:
        raise AuditError("ambiguous_windows_change_path")
    return info


def _observe(db: sqlite3.Connection, config: Config, baseline: str,
             root_index: int, relative: str, root_identity: tuple[str, str]) -> dict[str, object]:
    if not _allowed(config, root_index, relative):
        return {"relative_path": relative, "observation": "unknown", "reason": "restricted"}
    root = config.roots[root_index]
    source = source_id(root)
    prior = db.execute(
        "SELECT * FROM entries WHERE scan_id=? AND source_id=? AND relative_path=?",
        (baseline, source, relative),
    ).fetchone()
    try:
        path = verified_path(db, baseline, root, source, relative)
        parent_before = path.parent.lstat()
        if str(parent_before.st_dev) != root_identity[0]:
            raise AuditError("mount_boundary")
        first = _leaf(path, root, relative, root_identity[0])
        verified_path(db, baseline, root, source, relative)
        second = _leaf(path, root, relative, root_identity[0])
        if (fingerprint(parent_before) != fingerprint(path.parent.lstat())
                or (first is None) != (second is None)
                or (first is not None and second is not None
                    and fingerprint(first) != fingerprint(second))):
            raise AuditError("change_observation_unstable")
        if first is None:
            result = "observed_path_missing" if prior is not None else "unlisted_path_absent"
            changed = []
        elif prior is None:
            result, changed = "unlisted_path_present", []
        else:
            changed = [key for key, value in _metadata(first).items() if value != prior[key]]
            result = "metadata_changed" if changed else "metadata_matches"
        return {"relative_path": relative, "observation": result, "changed_fields": changed,
                "descendants_inspected": False}
    except AuditError as exc:
        return {"relative_path": relative, "observation": "unknown", "reason": str(exc)}
    except (OSError, ValueError):
        return {"relative_path": relative, "observation": "unknown", "reason": "metadata_unavailable"}


def inspect_changes(config: Config, baseline: str, paths: Sequence[str], *,
                    root_index: int = 0, confirmed: bool = False) -> dict[str, object]:
    if confirmed is not True:
        raise AuditError("explicit_change_inspection_required")
    if type(root_index) is not int or not 0 <= root_index < len(config.roots):
        raise AuditError("invalid_root_index")
    selected = _validate(config, paths)
    with database(config.state, create=False, config=config) as db:
        if active_scan(db, config):
            raise AuditError("change_inspection_requires_idle_scan")
        snapshot = select_scan(db, config, baseline)
        if snapshot["status"] != "completed":
            raise AuditError("change_inspection_requires_complete_baseline")
        if select_scan(db, config)["id"] != baseline:
            raise AuditError("stale_change_baseline")
        identity = observed_root(db, baseline, root_index)
        if identity is None:
            raise AuditError("change_root_identity_unknown")
        root = config.roots[root_index]
        from .core import plain_directory

        plain_directory(root)
        info = root.lstat()
        if (str(info.st_dev), str(info.st_ino)) != identity:
            raise AuditError("change_root_identity_changed")
        items = [_observe(db, config, baseline, root_index, path, identity) for path in selected]
        plain_directory(root)
        end = root.lstat()
        if (str(end.st_dev), str(end.st_ino)) != identity:
            raise AuditError("change_root_identity_changed")
        counts: dict[str, int] = {}
        for item in items:
            key = str(item["observation"])
            counts[key] = counts.get(key, 0) + 1
        return {"status": "partial", "coverage": "operator_supplied_paths_only",
                "change_source": "operator_hints", "recommended_action": "full_scan",
                "baseline_scan_id": baseline, "scope_digest": config.scope_digest,
                "root_index": root_index, "observed_at": now(), "items": items, "counts": counts,
                "requested_paths": len(selected), "unlisted_paths_verified": False,
                "change_set_complete": False, "trusted_change_token": False,
                "full_scan_required_for_complete_inventory": True,
                "inventory_published": False, "state_modified": False,
                "source_contents_read": False, "source_modified": False,
                "content_equality_verified": False, "rename_inference": False,
                "deletion_authorized": False}
