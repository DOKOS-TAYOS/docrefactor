"""Read-only, nonpersisted historical placement candidates (E1a).

Explicitly mapped existing directories and approved taxonomy rules, or
an independent operator-selected historical move preview.
No native lookup, plan approval, inferred permissions, or source operations.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
from collections import Counter
from contextlib import nullcontext
from pathlib import PurePosixPath, PureWindowsPath

from . import taxonomy
from .analytics import CATEGORY, MAX_TAXONOMY_RULES, _naming_violations, _taxonomy_rules
from .core import AuditError, Config
from .inventory import select_scan, source_id
from .storage import database

VERSION = 1
MAX_ROWS = 25_000
MAX_CANDIDATES = 128
MAX_PATH = 512
MAX_OUTPUT_BYTES = 512 * 1024
COMPONENT = re.compile(r"[A-Za-z0-9._ -]{1,120}", re.ASCII)
BASE_BLOCKERS = ("effective_rights_unknown", "dependency_coverage_unknown",
                 "recovery_unverified", "live_state_unverified", "operation_unsupported")


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=True, sort_keys=True,
                                     separators=(",", ":"), allow_nan=False).encode("ascii")).hexdigest()


def _portable(path: str, max_depth: int) -> bool:
    if type(path) is not str or not 1 <= len(path) <= MAX_PATH:
        return False
    parts = path.split("/")
    return len(parts) <= max_depth and all(
        COMPONENT.fullmatch(part) is not None and part not in {".", ".."}
        and not part.startswith(" ") and not part.endswith((" ", "."))
        and not PureWindowsPath(part).is_reserved()
        for part in parts)


def _mapping(config: Config, targets: list[str]) -> dict[str, str]:
    if type(targets) is not list or not 1 <= len(targets) <= MAX_TAXONOMY_RULES:
        raise AuditError("invalid_placement_targets")
    result = {}
    for value in targets:
        if type(value) is not str or len(value) > MAX_PATH + 33:
            raise AuditError("invalid_placement_targets")
        category, sep, folder = value.partition("=")
        if (not sep or CATEGORY.fullmatch(category) is None or category == "unclassified"
                or category in result or not _portable(folder, config.max_depth)):
            raise AuditError("invalid_placement_targets")
        result[category] = folder
    return dict(sorted(result.items()))


def _rename_mapping(renames: list[str] | None) -> dict[str, str]:
    """Bound explicit candidate basename overrides; no arbitrary destination paths."""
    if renames is None:
        return {}
    if type(renames) is not list or len(renames) > MAX_CANDIDATES:
        raise AuditError("invalid_plan_renames")
    result = {}
    for value in renames:
        if type(value) is not str or len(value) > 157:
            raise AuditError("invalid_plan_renames")
        item, sep, name = value.partition("=")
        if (not sep or re.fullmatch(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", item, re.ASCII) is None
                or item in result or not _portable(name, 1)):
            raise AuditError("invalid_plan_renames")
        result[item] = name
    return dict(sorted(result.items()))


def _destination_mapping(config: Config, destinations: list[str] | None) -> dict[str, str]:
    """Bind explicit per-candidate existing directory overrides."""
    if destinations is None:
        return {}
    if type(destinations) is not list or len(destinations) > MAX_CANDIDATES:
        raise AuditError("invalid_plan_destinations")
    result: dict[str, str] = {}
    for value in destinations:
        if type(value) is not str or len(value) > 37 + MAX_PATH:
            raise AuditError("invalid_plan_destinations")
        item, sep, folder = value.partition("=")
        if (not sep or re.fullmatch(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", item, re.ASCII) is None
                or item in result or not _portable(folder, config.max_depth)):
            raise AuditError("invalid_plan_destinations")
        result[item] = folder
    return dict(sorted(result.items()))


def _manual_mapping(config: Config, moves: list[str]) -> dict[str, str]:
    """Parse explicit file-ID to complete target-path choices."""
    try:
        if not moves:
            raise AuditError("invalid_manual_moves")
        mapping = _destination_mapping(config, moves)
        if any(PurePosixPath(path).parent.as_posix() == "." for path in mapping.values()):
            raise AuditError("invalid_manual_moves")
    except AuditError as exc:
        raise AuditError("invalid_manual_moves") from exc
    return mapping


def manual_preview(config: Config, moves: list[str], *, expected_scope: str,
                   root_index: int = 0, scan_id: str | None = None) -> dict[str, object]:
    """Preview operator-selected files without a taxonomy or persistence."""
    return _preview(config, [], expected_scope=expected_scope, root_index=root_index,
                    scan_id=scan_id, manual_moves=moves)


def _key(path: str) -> str:
    # Conservative portable collision grouping, not a native identity claim.
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", path).casefold())


def _visible(config: Config, root: int, path: str, kind: str, size: int | None) -> bool:
    directory = kind == "directory"
    return (kind in {"file", "directory"}
            and config.allows("read", root, path, directory=directory, size=size)
            and not any(rule.operation == "ai" and rule.matches(root, path, directory=directory, size=size)
                        for rule in config.policies))


def _operation_denied(config: Config, root: int, path: str, size: int | None) -> bool:
    return any(rule.operation in {"move", "rename"} and
               rule.matches(root, path, directory=False, size=size) for rule in config.policies)


def preview(config: Config, targets: list[str], *, expected_scope: str,
            root_index: int = 0, scan_id: str | None = None,
            revision_id: int | None = None) -> dict[str, object]:
    """Derive bounded, blocked file-move candidates from one scoped read snapshot."""
    return _preview(config, targets, expected_scope=expected_scope, root_index=root_index,
                    scan_id=scan_id, revision_id=revision_id)


def _preview(config: Config, targets: list[str], *, expected_scope: str,
             root_index: int = 0, scan_id: str | None = None,
             revision_id: int | None = None,
             connection: sqlite3.Connection | None = None,
             renames: list[str] | None = None,
             destinations: list[str] | None = None,
             manual_moves: list[str] | None = None) -> dict[str, object]:
    # Internal callers may supply a policy-checked transaction.
    if type(root_index) is not int or not 0 <= root_index < len(config.roots):
        raise AuditError("invalid_placement_root")
    if type(expected_scope) is not str or expected_scope != config.scope_digest:
        raise AuditError("stale_placement_scope")
    if revision_id is not None and (type(revision_id) is not int or not 1 <= revision_id <= 2**63 - 1):
        raise AuditError("invalid_placement_revision")
    manual = manual_moves is not None
    if manual and (targets or renames or destinations or revision_id is not None):
        raise AuditError("mixed_placement_modes")
    selected_moves = _manual_mapping(config, manual_moves) if manual_moves is not None else {}
    mapping = {} if manual else _mapping(config, targets)
    overrides = _rename_mapping(renames)
    destination_overrides = _destination_mapping(config, destinations)
    source = source_id(config.roots[root_index])
    access = database(config.state, create=False, config=config) if connection is None else nullcontext(connection)
    with access as db:
        snapshot = select_scan(db, config)
        if scan_id is not None and scan_id != snapshot["id"]:
            raise AuditError("stale_placement_scan")
        revision = None if manual else taxonomy._latest(db, config, source)
        if revision_id is not None and (revision is None or revision["id"] != revision_id):
            raise AuditError("stale_placement_revision")
        revision_status = "not_required" if manual else taxonomy._revision_status(revision, snapshot["id"])
        result = {
            "placement_version": VERSION, "scope_digest": config.scope_digest,
            "root_index": root_index, "scan_id": snapshot["id"],
            "revision_id": revision["id"] if revision is not None else None,
            "revision_status": revision_status, "inventory_status": snapshot["status"],
            "freshness": "historical_inventory", "status": "abstained",
            "reason": None, "examined": 0, "omitted": 0, "candidates": [],
            "preview_digest": None, "plan_persisted": False, "plan_approved": False,
            "placement_authorized": False, "source_writes": False, "source_content_read": False,
            "live_metadata_read": False, "effective_acl_evaluated": False,
            "dependency_coverage_verified": False, "recovery_verified": False,
            "egress_authorized": False, "model_calls": 0, "context_used": False,
            "actionable_count": 0,
        }
        if manual:
            result.update(planning_mode="manual", taxonomy_used=False, naming_assessed=False)
            rules, naming = {}, []
        else:
            if revision_status != "current_historical":
                return {**result, "reason": revision_status}
            if revision["contract_version"] != taxonomy.VERSION:
                return {**result, "reason": "unsupported_revision_version"}
            rules = _taxonomy_rules([f"{key}={value}" for key, value in json.loads(revision["rules_json"]).items()])
            naming = taxonomy._naming(json.loads(revision["naming_json"]))
            if not set(mapping) <= set(rules.values()):
                raise AuditError("unknown_placement_category")
        # A partial scan may omit a conflict, an ancestor or other evidence.
        # Do not publish even a hypothetical path set in that case.
        if snapshot["status"] != "completed":
            return {**result, "reason": "partial_inventory"}
        rows = db.execute(
            "SELECT item_id,relative_path,kind,size,mtime_ns,device,inode,mode,nlink "
            "FROM entries WHERE scan_id=? AND source_id=? ORDER BY relative_path LIMIT ?",
            (snapshot["id"], source, MAX_ROWS + 1),
        ).fetchall()
        result["examined"] = min(len(rows), MAX_ROWS)
        if len(rows) > MAX_ROWS:
            return {**result, "reason": "row_limit"}
        omitted = sum(not _visible(config, root_index, row["relative_path"], row["kind"], row["size"])
                      for row in rows)
        result["omitted"] = omitted
        if omitted:
            # No target-existence oracle or restricted paths in the output.
            return {**result, "reason": "restricted_or_unsupported_inventory"}
        by_path = {row["relative_path"]: row for row in rows}
        spellings = Counter(_key(path) for path in by_path)
        manual_folders = {PurePosixPath(path).parent.as_posix() for path in selected_moves.values()}
        for folder in sorted(set(mapping.values()) | set(destination_overrides.values()) | manual_folders):
            # Targets must be explicitly named, already observed directories.
            parts = folder.split("/")
            for depth in range(1, len(parts) + 1):
                prefix = "/".join(parts[:depth])
                row = by_path.get(prefix)
                if (row is None or row["kind"] != "directory" or spellings[_key(prefix)] != 1
                        or not _visible(config, root_index, prefix, "directory", None)):
                    return {**result, "reason": "target_directory_unavailable"}
        candidates = []
        used_overrides = set()
        used_destinations = set()
        used_moves = set()
        unchanged = unclassified = unmapped = 0
        for row in rows:
            if row["kind"] != "file":
                continue
            path = row["relative_path"]
            name = PurePosixPath(path)
            if manual:
                if row["item_id"] not in selected_moves:
                    continue
                target = selected_moves[row["item_id"]]
                if path == target or PurePosixPath(target).suffix != name.suffix:
                    raise AuditError("invalid_manual_moves")
                used_moves.add(row["item_id"])
                category = None
                override = destination = None
            else:
                category = rules.get(name.suffix.casefold() or "none")
                if category is None:
                    unclassified += 1
                    continue
                if category not in mapping:
                    unmapped += 1
                    continue
                target = mapping[category] + "/" + name.name
                if path == target:
                    unchanged += 1
                    continue
                override = overrides.get(row["item_id"])
                destination = destination_overrides.get(row["item_id"])
                # Individual edits are limited to already derived candidates.
                # Both override and mapped directories were checked above.
                folder = mapping[category] if destination is None else destination
                if destination is not None:
                    used_destinations.add(row["item_id"])
                if override is not None:
                    if override == name.name or PurePosixPath(override).suffix != name.suffix:
                        raise AuditError("invalid_plan_renames")
                    used_overrides.add(row["item_id"])
                target = folder + "/" + (name.name if override is None else override)
                if path == target:
                    # The existing exclusion control expresses a keep-in-place choice.
                    raise AuditError("invalid_plan_destinations")
            if (not _portable(path, config.max_depth) or not _portable(target, config.max_depth)):
                return {**result, "reason": "unsupported_candidate_path"}
            if not _visible(config, root_index, target, "file", row["size"]):
                return {**result, "reason": "target_restricted"}
            blockers = list(BASE_BLOCKERS)
            if _operation_denied(config, root_index, path, row["size"]) or _operation_denied(
                    config, root_index, target, row["size"]):
                blockers.append("explicit_operation_denial")
            if row["nlink"] != 1:
                blockers.append("link_identity_unverified")
            parts = path.split("/")
            if any(spellings[_key("/".join(parts[:depth]))] != 1
                   for depth in range(1, len(parts) + 1)):
                blockers.append("ambiguous_source_spelling")
            if spellings[_key(target)]:
                blockers.append("observed_target_collision")
            if len(candidates) >= MAX_CANDIDATES:
                return {**result, "reason": "candidate_limit"}
            candidates.append({
                "item_id": row["item_id"], "observed_revision_digest": _digest(dict(row)),
                "source_path": path, "target_path": target, "category": category,
                "reason": ("explicit_operator_file_and_target" if manual else
                           "approved_extension_category_and_explicit_file_destination"
                           if destination is not None else "approved_extension_category_and_explicit_target_and_name"
                           if override is not None else "approved_extension_category_and_explicit_target"),
                "size_bytes": None if row["size"] is None else str(row["size"]),
                "naming_violations": [] if manual else _naming_violations(target, naming),
                "status": "blocked", "blockers": blockers,
            })
        if used_moves != set(selected_moves):
            raise AuditError("invalid_manual_moves")
        if used_overrides != set(overrides):
            raise AuditError("invalid_plan_renames")
        if used_destinations != set(destination_overrides):
            raise AuditError("invalid_plan_destinations")
        proposed = Counter(_key(candidate["target_path"]) for candidate in candidates)
        for candidate in candidates:
            if proposed[_key(candidate["target_path"])] > 1:
                candidate["blockers"].append("candidate_target_collision")
        if not candidates:
            return {**result, "reason": "no_candidate_moves", "unchanged": unchanged,
                    "unclassified": unclassified, "unmapped": unmapped}
        payload = {**result, "status": "completed", "reason": None, "candidates": candidates,
                   "candidate_count": len(candidates), "blocked_count": len(candidates),
                   "unchanged": unchanged, "unclassified": unclassified, "unmapped": unmapped,
                   "targets": mapping, "taxonomy_approval_digest": None if manual else revision["approval_digest"]}
        if manual:
            payload["manual_moves"] = selected_moves
        # Omit the optional field for unchanged v1 drafts: their original
        # exact digest and reconstruction stay compatible.
        if overrides:
            payload["renames"] = overrides
        if destination_overrides:
            payload["destinations"] = destination_overrides
        digest = _digest({"purpose": "placement_preview_v1", "source_id": source, "payload": payload})
        payload["preview_digest"] = digest
        if len(json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("ascii")) > MAX_OUTPUT_BYTES:
            return {**result, "reason": "presentation_limit"}
        return payload
