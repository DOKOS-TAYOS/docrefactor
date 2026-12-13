"""Append-only blocked historical plan drafts; no execution or approval.

A save confirms the exact draft, not permission to move. All public reads
recompute the current evidence before exposing any saved paths.
"""
from __future__ import annotations

import json
import os
import posixpath
import re
import sqlite3
import stat
import sys
import time
from collections import Counter
from pathlib import PurePosixPath

from . import duplicate_retirement, placement, versions
from .core import AuditError, Config, is_link
from .duplicates import fingerprint, matches, verified_path
from .permissions import matches_entry, windows_dacl_access
from .query import _validate_relative
from .inventory import now, source_id
from .move_graph import historical_move_graph
from .storage import assert_policy_current, database

VERSION = 1
MAX_REVISIONS = 32
MAX_TOTAL_REVISIONS = 128
MAX_PAYLOAD_BYTES = 512 * 1024
MAX_DEPENDENCY_EDGES = 128  # Per direction and selected item.
DEPENDENCY_SECONDS = 5
MAX_TARGET_SIBLINGS = 1024
TARGET_COLLISION_SECONDS = 5
DIGEST = re.compile(r"[0-9a-f]{64}", re.ASCII)


def _source(config: Config, root_index: int) -> str:
    if type(root_index) is not int or not 0 <= root_index < len(config.roots):
        raise AuditError("invalid_plan_root")
    return source_id(config.roots[root_index])


def _latest(db: sqlite3.Connection, config: Config, source: str) -> sqlite3.Row | None:
    return db.execute(
        "SELECT * FROM plan_revisions WHERE scope_digest=? AND source_id=? ORDER BY id DESC LIMIT 1",
        (config.scope_digest, source),
    ).fetchone()


def _context_digest(db: sqlite3.Connection, config: Config, source: str) -> str:
    # Bind the append-only revision frontier, including withdrawals, without
    # retrieving or copying any statements/provenance into the plan.
    rows = db.execute(
        "SELECT id,entry_key,withdrawn FROM organization_revisions WHERE scope_digest=? AND source_id=? "
        "ORDER BY id LIMIT 1001", (config.scope_digest, source),
    ).fetchall()
    if len(rows) > 1000:
        raise AuditError("plan_context_limit")
    return placement._digest([dict(row) for row in rows])


def _json(value: object) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def _version_binding(db: sqlite3.Connection, config: Config, source: str, root_index: int,
                     placement_result: dict, excluded_item_ids: list[str] | None,
                     requested: dict | None) -> dict | None:
    """Bind explicit archival candidates to the current historical human choice.

    A version family is a naming hint; neither designation nor this binding
    proves lineage, content equality, removability or archive permission.
    """
    if requested is None:
        return None
    if (type(requested) is not dict
            or set(requested) != {"keep_item_id", "designation_id", "family_digest"}
            or type(requested["keep_item_id"]) is not str
            or re.fullmatch(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}",
                            requested["keep_item_id"], re.ASCII) is None
            or type(requested["designation_id"]) is not int
            or not 1 <= requested["designation_id"] <= 2**53 - 1
            or type(requested["family_digest"]) is not str
            or DIGEST.fullmatch(requested["family_digest"]) is None
            or placement_result.get("planning_mode") != "manual"
            or excluded_item_ids not in (None, [])):
        raise AuditError("invalid_version_retirement_binding")
    keep = requested["keep_item_id"]
    family = versions._preview(db, config, source, root_index, keep, placement_result["scan_id"])
    designation = family["designation"]
    if (not family["designation_available"] or designation is None
            or designation["id"] != requested["designation_id"]
            or designation["selected_item_id"] != keep
            or family["family_digest"] != requested["family_digest"]):
        raise AuditError("stale_version_retirement_designation")
    members = {member["item_id"]: member["path"] for member in family["members"]}
    candidates = placement_result["candidates"]
    if (keep not in members or not candidates
            or any(item["item_id"] == keep or members.get(item["item_id"]) != item["source_path"]
                   or placement._key(PurePosixPath(item["source_path"]).parent.as_posix())
                   == placement._key(PurePosixPath(item["target_path"]).parent.as_posix())
                   or placement._key(item["target_path"]) == placement._key(members[keep])
                   for item in candidates)):
        raise AuditError("invalid_version_retirement_selection")
    return {**requested, "keep_path": members[keep], "lineage_verified": False,
            "content_verified": False, "archive_authorized": False}


def _proposal(db: sqlite3.Connection, config: Config, targets: list[str], *,
              root_index: int, expected_scope: str, scan_id: str | None,
              revision_id: int | None, previous_id: int | None,
              excluded_item_ids: list[str] | None = None,
              renames: list[str] | None = None,
              destinations: list[str] | None = None,
              manual_moves: list[str] | None = None,
              version_retirement: dict | None = None,
              duplicate_keep_item_id: str | None = None,
              confirm_duplicate_read: bool = False) -> dict:
    source = _source(config, root_index)
    if expected_scope != config.scope_digest:
        raise AuditError("stale_placement_scope")
    if previous_id is not None and (type(previous_id) is not int or not 1 <= previous_id <= 2**63 - 1):
        raise AuditError("invalid_plan_predecessor")
    latest = _latest(db, config, source)
    if previous_id != (latest["id"] if latest is not None else None):
        raise AuditError("stale_plan_predecessor")
    placement_result = placement._preview(config, targets, expected_scope=expected_scope,
                                          root_index=root_index, scan_id=scan_id,
                                          revision_id=revision_id, connection=db, renames=renames,
                                          destinations=destinations, manual_moves=manual_moves)
    if placement_result["status"] != "completed":
        raise AuditError("placement_preview_abstained")
    if (type(confirm_duplicate_read) is not bool
            or (duplicate_keep_item_id is None and confirm_duplicate_read)
            or (duplicate_keep_item_id is not None and version_retirement is not None)):
        raise AuditError("invalid_duplicate_retirement_binding")
    duplicate = None
    if duplicate_keep_item_id is not None:
        duplicate = duplicate_retirement.binding(
            db, config, source, root_index, placement_result, excluded_item_ids,
            duplicate_keep_item_id, confirmed_read=confirm_duplicate_read)
    retirement = _version_binding(db, config, source, root_index, placement_result,
                                  excluded_item_ids, version_retirement)
    return _assemble(config, source, root_index, previous_id, placement_result,
                     _context_digest(db, config, source), excluded_item_ids, retirement, duplicate)


def _assemble(config: Config, source: str, root_index: int, previous_id: int | None,
              placement_result: dict, context: str, excluded_item_ids: list[str] | None,
              version_retirement: dict | None = None, duplicate: dict | None = None) -> dict:
    excluded = [] if excluded_item_ids is None else excluded_item_ids
    candidates = placement_result["candidates"]
    ids = {candidate["item_id"] for candidate in candidates}
    if (type(excluded) is not list or len(excluded) > placement.MAX_CANDIDATES
            or any(type(item) is not str or item not in ids for item in excluded)
            or len(set(excluded)) != len(excluded)):
        raise AuditError("invalid_plan_exclusions")
    excluded = sorted(excluded)
    chosen = [candidate for candidate in candidates if candidate["item_id"] not in excluded]
    counts: dict[str, int] = {}
    for candidate in chosen:
        for blocker in candidate["blockers"]:
            counts[blocker] = counts.get(blocker, 0) + 1
    # Keep conservative original collision blockers, even after an exclusion.
    known_sizes = all(candidate["size_bytes"] is not None for candidate in chosen)
    proposal = {
        "contract_version": VERSION, "scope_digest": config.scope_digest,
        "root_index": root_index, "scan_id": placement_result["scan_id"],
        "taxonomy_revision_id": placement_result["revision_id"],
        "managed_revision": config.managed_revision, "context_digest": context,
        "previous_id": previous_id, "placement": placement_result,
        "excluded_item_ids": excluded,
        "validation": {"status": "blocked", "actionable_count": 0,
                       "selected_count": len(chosen), "excluded_count": len(excluded),
                       "blocked_count": len(chosen), "blocker_counts": counts,
                       "selected_logical_bytes": str(sum(int(candidate["size_bytes"]) for candidate in chosen)) if known_sizes else None,
                       "historical_collisions_checked": True, "effective_rights_verified": False,
                       "complete_dependencies_verified": False, "storage_verified": False,
                       "recovery_verified": False, "live_identity_verified": False,
                       "dry_run_complete": False},
        "plan_approved": False, "execution_authorized": False, "source_writes": False,
        "model_calls": 0, "egress_authorized": False,
    }
    if version_retirement is not None:
        proposal["version_retirement"] = version_retirement
    if duplicate is not None:
        proposal["duplicate_retirement"] = duplicate
    encoded = _json(proposal)
    if len(encoded.encode("ascii")) > MAX_PAYLOAD_BYTES:
        raise AuditError("plan_payload_limit")
    digest = placement._digest({"purpose": "blocked_plan_draft_v1", "source_id": source, "proposal": proposal})
    return {**proposal, "revision_digest": digest}


def preview(config: Config, targets: list[str], *, expected_scope: str,
            root_index: int = 0, scan_id: str | None = None,
            revision_id: int | None = None, previous_id: int | None = None,
            excluded_item_ids: list[str] | None = None,
            renames: list[str] | None = None,
            destinations: list[str] | None = None,
            manual_moves: list[str] | None = None,
            version_retirement: dict | None = None,
            duplicate_keep_item_id: str | None = None,
            confirm_duplicate_read: bool = False) -> dict:
    with database(config.state, create=False, config=config) as db:
        return {**_proposal(db, config, targets, root_index=root_index, expected_scope=expected_scope,
                            scan_id=scan_id, revision_id=revision_id, previous_id=previous_id,
                            excluded_item_ids=excluded_item_ids, renames=renames,
                            destinations=destinations, manual_moves=manual_moves,
                            version_retirement=version_retirement,
                            duplicate_keep_item_id=duplicate_keep_item_id,
                            confirm_duplicate_read=confirm_duplicate_read),
                "plan_persisted": False}


def save(config: Config, targets: list[str], expected_digest: str, *, expected_scope: str,
         root_index: int = 0, scan_id: str | None = None,
         revision_id: int | None = None, previous_id: int | None = None,
         confirmed: bool = False, excluded_item_ids: list[str] | None = None,
         renames: list[str] | None = None,
         destinations: list[str] | None = None,
         manual_moves: list[str] | None = None,
         version_retirement: dict | None = None,
         duplicate_keep_item_id: str | None = None,
         confirm_duplicate_read: bool = False) -> dict:
    if confirmed is not True:
        raise AuditError("explicit_plan_draft_confirmation_required")
    if type(expected_digest) is not str or DIGEST.fullmatch(expected_digest) is None:
        raise AuditError("invalid_plan_revision_digest")
    source = _source(config, root_index)
    # No initialization or migration on a missing or outdated database during
    # draft save. A normal authorized scan writer handles state upgrades.
    with database(config.state, create=False, config=config):
        pass
    with database(config.state, create=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        assert_policy_current(db, config)
        proposal = _proposal(db, config, targets, root_index=root_index, expected_scope=expected_scope,
                             scan_id=scan_id, revision_id=revision_id, previous_id=previous_id,
                             excluded_item_ids=excluded_item_ids, renames=renames,
                             destinations=destinations, manual_moves=manual_moves,
                             version_retirement=version_retirement,
                             duplicate_keep_item_id=duplicate_keep_item_id,
                             confirm_duplicate_read=confirm_duplicate_read)
        if proposal["revision_digest"] != expected_digest:
            raise AuditError("stale_plan_revision_preview")
        count = db.execute("SELECT COUNT(*) FROM plan_revisions WHERE scope_digest=? AND source_id=?",
                           (config.scope_digest, source)).fetchone()[0]
        total = db.execute("SELECT COUNT(*) FROM plan_revisions").fetchone()[0]
        if count >= MAX_REVISIONS or total >= MAX_TOTAL_REVISIONS:
            raise AuditError("plan_revision_limit")
        cursor = db.execute(
            "INSERT INTO plan_revisions(scope_digest,source_id,scan_id,taxonomy_revision_id,previous_id,"
            "contract_version,context_digest,managed_revision,preview_digest,revision_digest,payload_json,"
            "actor,recorded_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (config.scope_digest, source, proposal["scan_id"], proposal["taxonomy_revision_id"],
             previous_id, VERSION, proposal["context_digest"], config.managed_revision,
             proposal["placement"]["preview_digest"], expected_digest, _json(proposal),
             "local_operator", now()),
        )
        return {**proposal, "id": cursor.lastrowid, "plan_persisted": True}


def current(config: Config, *, root_index: int = 0) -> dict:
    source = _source(config, root_index)
    with database(config.state, create=False, config=config) as db:
        return _current(db, config, source, root_index)


def _current(db: sqlite3.Connection, config: Config, source: str, root_index: int) -> dict:
    latest = _latest(db, config, source)
    envelope = {"scope_digest": config.scope_digest, "root_index": root_index,
                "id": latest["id"] if latest is not None else None,
                "plan_approved": False, "execution_authorized": False,
                "source_writes": False, "revision": None}
    if latest is None:
        return {**envelope, "status": "not_configured"}
    # Never disclose stale historical candidate paths, including after a
    # new context declaration or inventory. Re-derive using the stored
    # target mapping only; no external proposal is accepted.
    if (latest["contract_version"] != VERSION or latest["managed_revision"] != config.managed_revision
            or latest["context_digest"] != _context_digest(db, config, source)):
        return {**envelope, "status": "stale"}
    try:
        stored = json.loads(latest["payload_json"])
        if type(stored) is not dict or len(latest["payload_json"]) > MAX_PAYLOAD_BYTES + 128:
            raise ValueError
        placement_data = stored["placement"]
        manual = latest["taxonomy_revision_id"] is None
        if manual != (placement_data.get("planning_mode") == "manual"):
            raise ValueError
        manual_moves = ([f"{key}={value}" for key, value in placement_data["manual_moves"].items()]
                        if manual else None)
        targets = [f"{key}={value}" for key, value in placement_data["targets"].items()]
        renames = [f"{key}={value}" for key, value in stored["placement"].get("renames", {}).items()]
        destinations = [f"{key}={value}" for key, value in stored["placement"].get("destinations", {}).items()]
        # Recompute the placement against the same snapshot. The current
        # revision is now itself the predecessor, so reconstruct the
        # historical binding from the trusted row rather than calling
        # the save proposal with its old predecessor.
        fresh = placement._preview(config, targets, expected_scope=config.scope_digest,
                                    root_index=root_index, scan_id=latest["scan_id"],
                                    revision_id=latest["taxonomy_revision_id"], connection=db, renames=renames,
                                    destinations=destinations, manual_moves=manual_moves)
        if fresh["status"] != "completed" or fresh["preview_digest"] != latest["preview_digest"]:
            return {**envelope, "status": "stale"}
        retirement = None
        if "version_retirement" in stored:
            binding = stored["version_retirement"]
            if type(binding) is not dict:
                raise ValueError
            retirement = _version_binding(
                db, config, source, root_index, fresh, stored["excluded_item_ids"],
                {key: binding[key] for key in ("keep_item_id", "designation_id", "family_digest")})
        duplicate = None
        if "duplicate_retirement" in stored:
            if retirement is not None:
                raise ValueError
            binding = stored["duplicate_retirement"]
            if type(binding) is not dict:
                raise ValueError
            duplicate = duplicate_retirement.binding(
                db, config, source, root_index, fresh, stored["excluded_item_ids"],
                binding["keep_item_id"], historical_digest=binding["comparison_digest"])
        expected = _assemble(config, source, root_index, latest["previous_id"], fresh,
                             latest["context_digest"], stored["excluded_item_ids"], retirement, duplicate)
        # Compare the entire saved envelope, including placement and flags.
        if (expected["revision_digest"] != latest["revision_digest"]
                or _json(expected) != _json(stored)):
            raise ValueError
    except AuditError:
        return {**envelope, "status": "stale"}
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise AuditError("invalid_plan_state") from exc
    return {**envelope, "status": "current_blocked", "revision": {**expected, "id": latest["id"],
                                                                    "plan_persisted": True}}

def _require_current(db: sqlite3.Connection, config: Config, source: str,
                     root_index: int, revision_digest: str) -> dict:
    if type(revision_digest) is not str or DIGEST.fullmatch(revision_digest) is None:
        raise AuditError("invalid_plan_revision_digest")
    current = _current(db, config, source, root_index)
    revision = current["revision"]
    if current["status"] != "current_blocked" or revision["revision_digest"] != revision_digest:
        raise AuditError("stale_plan_revision")
    return revision


def _selected(revision: dict) -> list[dict]:
    excluded = set(revision["excluded_item_ids"])
    return [candidate for candidate in revision["placement"]["candidates"]
            if candidate["item_id"] not in excluded]


def _binding(revision: dict) -> dict:
    return {"scope_digest": revision["scope_digest"], "root_index": revision["root_index"],
            "scan_id": revision["scan_id"], "revision_digest": revision["revision_digest"],
            "plan_approved": False, "execution_authorized": False, "source_writes": False,
            "source_content_read": False, "egress_authorized": False, "model_calls": 0}


def tree(config: Config, revision_digest: str, *, root_index: int = 0,
         parent: str = ".", offset: int = 0, limit: int = 50,
         term: str | None = None) -> dict:
    """Paged paired historical inventory, preserving colliding candidates by ID."""
    if (type(parent) is not str or not parent or type(offset) is not int
            or not 0 <= offset <= placement.MAX_ROWS or type(limit) is not int or not 1 <= limit <= 100
            or (term is not None and (type(term) is not str or not 1 <= len(term) <= 256))):
        raise AuditError("invalid_plan_tree_page")
    _validate_relative(parent)
    source = _source(config, root_index)
    with database(config.state, create=False, config=config) as db:
        revision = _require_current(db, config, source, root_index, revision_digest)
        rows = db.execute(
            "SELECT item_id,relative_path,parent_path,kind,size FROM entries "
            "WHERE scan_id=? AND source_id=? ORDER BY relative_path LIMIT ?",
            (revision["scan_id"], source, placement.MAX_ROWS + 1),
        ).fetchall()
        if len(rows) > placement.MAX_ROWS:
            raise AuditError("plan_tree_limit")
        # _require_current has already rechecked the entire current scoped
        # inventory's read/AI policy in this same database snapshot.
        if not any(row["relative_path"] == parent and row["kind"] == "directory" for row in rows):
            raise AuditError("plan_directory_unavailable")
        mapping = {candidate["item_id"]: candidate["target_path"] for candidate in _selected(revision)}
        projected = [mapping.get(row["item_id"], row["relative_path"]) for row in rows]
        collisions = Counter(placement._key(path) for path in projected)
        before, after = [], []
        for row, proposed in zip(rows, projected):
            original = row["relative_path"]
            if original == ".":
                continue
            item = {"item_id": row["item_id"], "kind": row["kind"],
                    "size_bytes": None if row["size"] is None else str(row["size"]),
                    "moved": original != proposed,
                    "collision": collisions[placement._key(proposed)] > 1}
            for path, directory, out in ((original, row["parent_path"], before),
                                         (proposed, PurePosixPath(proposed).parent.as_posix(), after)):
                if ((term is None and directory == parent)
                        or (term is not None and term.casefold() in path.casefold())):
                    out.append({**item, "relative_path": path})
        for items in (before, after):
            items.sort(key=lambda item: (item["relative_path"], item["item_id"]))
        result = {**_binding(revision), "status": "historical_projection",
                  "parent": parent, "term": term, "offset": offset, "limit": limit,
                  "before": before[offset:offset + limit], "after": after[offset:offset + limit],
                  "before_count": len(before), "after_count": len(after),
                  "next_offset": offset + limit if offset + limit < max(len(before), len(after)) else None,
                  "collision_groups": sum(count > 1 for count in collisions.values()),
                  "live_metadata_read": False}
        if len(_json(result).encode("ascii")) > MAX_PAYLOAD_BYTES:
            raise AuditError("plan_tree_payload_limit")
        return result


def _process_access(db: sqlite3.Connection, config: Config, root_index: int,
                    scan_id: str, source: str, row: sqlite3.Row, destination: str) -> dict:
    """Observe limited native process access, never certify move authority."""
    windows = os.name == "nt"
    if not windows:
        if (sys.platform != "linux" or os.access not in os.supports_effective_ids
                or os.access not in os.supports_follow_symlinks):
            return {"status": "unsupported"}
        if os.geteuid() == 0:
            return {"status": "privileged_process"}
    original = row["relative_path"]
    parents = (str(PurePosixPath(original).parent), str(PurePosixPath(destination).parent))
    parent_rows = []
    for parent in parents:
        if not placement._visible(config, root_index, parent, "directory", None):
            return {"status": "restricted"}
        observed = db.execute(
            "SELECT * FROM entries WHERE scan_id=? AND source_id=? AND relative_path=?",
            (scan_id, source, parent),
        ).fetchone()
        if observed is None or observed["kind"] != "directory":
            return {"status": "unavailable_or_changed"}
        parent_rows.append(observed)
    root = config.roots[root_index]

    def snapshot():
        origin = verified_path(db, scan_id, root, source, original, leaf_device=row["device"])
        target = verified_path(db, scan_id, root, source, destination, leaf_device=row["device"])
        paths = (origin, origin.parent, target.parent)
        stats = tuple(path.lstat() for path in paths)
        if not matches(stats[0], row) or any(
            not matches_entry(info, observed) for info, observed in zip(stats[1:], parent_rows, strict=True)
        ):
            raise AuditError("permission_snapshot_mismatch")
        try:
            target.lstat()
        except FileNotFoundError:
            pass
        else:
            raise AuditError("permission_snapshot_mismatch")
        # No principal identifiers are returned or persisted.
        revision = tuple((fingerprint(info), info.st_uid, info.st_gid) for info in stats)
        principal = None if windows else (os.geteuid(), os.getegid(), tuple(sorted(os.getgroups())))
        if principal is not None and principal[0] == 0:
            raise AuditError("privileged_process")
        return paths, stats, revision, principal

    def checks(paths):
        if windows:
            return windows_dacl_access(paths)
        return tuple(os.access(path, mode, effective_ids=True, follow_symlinks=False)
                     for path, mode in zip(paths, (os.R_OK, os.W_OK | os.X_OK,
                                                  os.W_OK | os.X_OK), strict=True))

    try:
        paths, stats, revision, principal = snapshot()
        first = checks(paths)
        again, _, middle, middle_principal = snapshot()
        second = checks(again)
        _, _, final, final_principal = snapshot()
        if (first != second or revision != middle or middle != final
                or principal != middle_principal or middle_principal != final_principal):
            raise AuditError("permission_revision_changed")
    except (AuditError, OSError, NotImplementedError):
        return {"status": "unavailable_or_changed"}
    if windows:
        # Descriptor/token observation only. Sharing, integrity labels,
        # filesystem semantics and actual operation authority are unresolved.
        return first[0]
    # Sticky directories, immutable flags, mount/share semantics, LSMs,
    # capabilities, identity races and recovery are not settled by access().
    values = tuple("observed_allowed" if value else "not_confirmed" for value in first)
    return {"status": "observed", "source_read": values[0],
            "source_parent_write_search": values[1], "target_parent_write_search": values[2],
            "sticky_parent_observed": any(info.st_mode & stat.S_ISVTX for info in stats[1:])}


def _dependency_impact(db: sqlite3.Connection, config: Config, root_index: int,
                       scan_id: str, source: str, candidate: dict, proposed: dict[str, str],
                       retained: str | None = None) -> dict:
    """Compare normalized relative relations of latest historical edges.

    This is not a link resolver, a patch preview or proof of preservation.
    Report only counts, never additional endpoint names or raw references.
    """
    item_id = candidate["item_id"]
    observation = db.execute(
        "SELECT payload_json FROM document_evidence WHERE scan_id=? AND source_id=? AND item_id=? "
        "ORDER BY id DESC LIMIT 1", (scan_id, source, item_id),
    ).fetchone()
    coverage = "not_observed"
    if observation is not None:
        try:
            data = json.loads(observation["payload_json"])
            if (not isinstance(data, dict)
                    or not isinstance(data.get("reference_coverage"), str)
                    or type(data.get("references_truncated")) is not bool):
                return {"status": "unavailable"}
            if data["reference_coverage"] not in {
                "limited_inline_markdown", "limited_office_external_relationships",
                "limited_pdf_remote_links"
            }:
                coverage = "reference_not_evaluated"
            elif data["references_truncated"]:
                coverage = "reference_truncated"
            else:
                coverage = "limited_reference_observed"
        except (ValueError, TypeError):
            return {"status": "unavailable"}
    result = {
        "status": "partial", "outgoing_observed": observation is not None,
        "outgoing_coverage": coverage,
        "incoming_edges": 0, "incoming_relation_changes": 0,
        "outgoing_resolved_edges": 0, "outgoing_relation_changes": 0,
        "outgoing_unresolved_edges": 0,
    }
    if retained is not None:
        # Keep distinct item identities even for byte-equal files. Incoming
        # edges to an archival candidate do not become edges to the kept file.
        result["archival_edges"] = {
            "incoming_from_retained": 0, "incoming_from_selected": 0,
            "incoming_from_other": 0, "incoming_from_unmoved_changed": 0,
            "outgoing_to_retained": 0, "outgoing_to_retained_changed": 0,
        }
    for direction, condition in (("incoming", "r.target_item_id=?"), ("outgoing", "e.item_id=?")):
        rows = db.execute(
            "SELECT e.item_id AS from_id,r.target_item_id AS to_id,r.status,"
            "src.relative_path AS from_path,src.kind AS from_kind,src.size AS from_size,"
            "dst.relative_path AS to_path,dst.kind AS to_kind,dst.size AS to_size "
            "FROM reference_edges r JOIN document_evidence e ON e.id=r.evidence_id "
            "LEFT JOIN entries src ON src.scan_id=e.scan_id AND src.source_id=e.source_id AND src.item_id=e.item_id "
            "LEFT JOIN entries dst ON dst.scan_id=e.scan_id AND dst.source_id=e.source_id AND dst.item_id=r.target_item_id "
            "WHERE e.scan_id=? AND e.source_id=? AND " + condition +
            " AND e.id=(SELECT MAX(n.id) FROM document_evidence n "
            "WHERE n.scan_id=e.scan_id AND n.source_id=e.source_id AND n.item_id=e.item_id) "
            "ORDER BY r.evidence_id,r.ordinal LIMIT ?",
            (scan_id, source, item_id, MAX_DEPENDENCY_EDGES + 1),
        ).fetchall()
        if len(rows) > MAX_DEPENDENCY_EDGES:
            return {"status": "limit"}
        for row in rows:
            if (row["from_path"] is None or row["from_kind"] != "file"
                    or not placement._visible(config, root_index, row["from_path"],
                                              row["from_kind"], row["from_size"])):
                return {"status": "unavailable"}
            if row["to_id"] is None and row["status"] != "observed_target" and direction == "outgoing":
                result["outgoing_unresolved_edges"] += 1
                continue
            if (row["to_path"] is None or row["status"] != "observed_target"
                    or not placement._visible(config, root_index, row["to_path"],
                                              row["to_kind"], row["to_size"])):
                return {"status": "unavailable"}
            # Both endpoints use the exact selected draft's projection;
            # exclusions and basename edits have already been applied.
            old_from, old_to = row["from_path"], row["to_path"]
            new_from = proposed.get(row["from_id"], old_from)
            new_to = proposed.get(row["to_id"], old_to)
            changed = posixpath.relpath(old_to, posixpath.dirname(old_from) or ".") != (
                posixpath.relpath(new_to, posixpath.dirname(new_from) or "."))
            if direction == "incoming":
                result["incoming_edges"] += 1
                result["incoming_relation_changes"] += int(changed)
                if retained is not None:
                    origin = row["from_id"]
                    group = ("retained" if origin == retained else
                             "selected" if origin in proposed else "other")
                    result["archival_edges"]["incoming_from_" + group] += 1
                    if origin not in proposed:
                        result["archival_edges"]["incoming_from_unmoved_changed"] += int(changed)
            else:
                result["outgoing_resolved_edges"] += 1
                result["outgoing_relation_changes"] += int(changed)
                if retained is not None and row["to_id"] == retained:
                    result["archival_edges"]["outgoing_to_retained"] += 1
                    result["archival_edges"]["outgoing_to_retained_changed"] += int(changed)
    return result


def _dependency_impacts(db: sqlite3.Connection, config: Config, root_index: int,
                        scan_id: str, source: str, selected: list[dict],
                        retained: str | None = None) -> dict[str, dict]:
    proposed = {candidate["item_id"]: candidate["target_path"] for candidate in selected}
    deadline = time.monotonic() + DEPENDENCY_SECONDS
    results = {}
    # Bound SQL work cooperatively across all selected operations. This is
    # not a hard disk I/O deadline. No partial counts are published on limits.
    db.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
    try:
        for candidate in selected:
            if "explicit_operation_denial" in candidate["blockers"]:
                impact = {"status": "not_evaluated"}
            elif time.monotonic() >= deadline:
                impact = {"status": "limit"}
            else:
                try:
                    impact = _dependency_impact(db, config, root_index, scan_id, source,
                                                candidate, proposed, retained)
                except sqlite3.OperationalError as exc:
                    if exc.sqlite_errorcode != sqlite3.SQLITE_INTERRUPT:
                        raise
                    impact = {"status": "limit"}
            results[candidate["item_id"]] = impact
    finally:
        db.set_progress_handler(None, 0)
    return results


def _portable_target_observation(
    db: sqlite3.Connection, config: Config, root_index: int, scan_id: str,
    source: str, destination: str, device: str, deadline: float,
) -> str:
    """Bounded names-only observation, never a proof of native target absence."""
    if config.restrictions or any(
        rule.operation in {"scan", "read", "ai"}
        and rule.root_index in (None, root_index)
        for rule in config.policies
    ):
        return "restricted"
    if time.monotonic() >= deadline:
        return "limit"
    root = config.roots[root_index]
    try:
        target = verified_path(db, scan_id, root, source, destination, leaf_device=device)
        before = target.parent.lstat()
        if is_link(before) or not stat.S_ISDIR(before.st_mode):
            return "unavailable_or_changed"
        key = placement._key(target.name)
        collision = False
        with os.scandir(target.parent) as siblings:
            for index, entry in enumerate(siblings):
                if index >= MAX_TARGET_SIBLINGS or time.monotonic() >= deadline:
                    return "limit"
                if placement._key(entry.name) == key:
                    collision = True
        verified_path(db, scan_id, root, source, destination, leaf_device=device)
        if fingerprint(target.parent.lstat()) != fingerprint(before):
            return "unavailable_or_changed"
        try:
            target.lstat()
        except FileNotFoundError:
            pass
        else:
            return "occupied"
        if time.monotonic() >= deadline:
            return "limit"
        return "equivalent_name" if collision else "not_observed"
    except (AuditError, OSError):
        return "unavailable_or_changed"


def preflight(config: Config, revision_digest: str, *, root_index: int = 0,
              confirmed: bool = False) -> dict:
    """Explicit read-only metadata preflight of selected historical operations.

    Check observed ancestors and regular-file revision, and observe destination
    existence and limited current native process access. Never certify effective move rights, dependency absence, or safe writes.
    """
    if confirmed is not True:
        raise AuditError("explicit_plan_inspection_required")
    source = _source(config, root_index)
    root = config.roots[root_index]
    with database(config.state, create=False, config=config) as db:
        revision = _require_current(db, config, source, root_index, revision_digest)
        if db.execute("SELECT 1 FROM scans WHERE scope_digest=? AND status='running' LIMIT 1",
                      (config.scope_digest,)).fetchone():
            raise AuditError("plan_scan_active")
        scan_id = revision["scan_id"]
        results = []
        attempted = False
        selected = _selected(revision)
        retirement = revision.get("duplicate_retirement") or revision.get("version_retirement")
        retained = retirement["keep_item_id"] if retirement is not None else None
        impacts = _dependency_impacts(db, config, root_index, scan_id, source, selected, retained)
        target_deadline = time.monotonic() + TARGET_COLLISION_SECONDS
        for candidate in selected:
            original, destination = candidate["source_path"], candidate["target_path"]
            row = db.execute(
                "SELECT * FROM entries WHERE scan_id=? AND source_id=? AND item_id=?",
                (scan_id, source, candidate["item_id"]),
            ).fetchone()
            if row is None:
                raise AuditError("invalid_plan_state")
            source_state, target_state = "unverified", "unverified"
            blockers = list(candidate["blockers"])
            portable_target = "not_evaluated"
            # Do not probe a denied operation or expose new restricted paths.
            if "explicit_operation_denial" not in blockers:
                # Unknown current sizes must not bypass a metadata predicate.
                # Abstain before probing when visibility cannot be established.
                if placement._visible(config, root_index, original, "file", None):
                    attempted = True
                    try:
                        path = verified_path(db, scan_id, root, source, original, leaf_device=row["device"])
                        if matches(path.lstat(), row):
                            source_state = "matches_observation"
                        else:
                            source_state = "revision_changed"
                    except (AuditError, OSError):
                        source_state = "unavailable_or_changed"
                if (placement._visible(config, root_index, destination, "file", None)
                        and placement._visible(config, root_index, destination, "directory", None)):
                    attempted = True
                    try:
                        target = verified_path(db, scan_id, root, source, destination, leaf_device=row["device"])
                        try:
                            target.lstat()
                        except FileNotFoundError:
                            target_state = "not_observed"
                        else:
                            target_state = "occupied"
                    except (AuditError, OSError):
                        target_state = "unavailable_or_changed"
            if target_state == "not_observed":
                portable_target = _portable_target_observation(
                    db, config, root_index, scan_id, source, destination, row["device"], target_deadline,
                )
                if portable_target != "not_observed":
                    blockers.append("portable_target_" + portable_target)
            elif target_state == "occupied":
                portable_target = "occupied"
            if source_state != "matches_observation":
                blockers.append("live_source_unverified")
            if target_state != "not_observed":
                blockers.append("live_target_unverified")
            process_access = {"status": "not_evaluated"}
            if (source_state == "matches_observation" and target_state == "not_observed"
                    and portable_target == "not_observed"
                    and "explicit_operation_denial" not in blockers):
                process_access = _process_access(db, config, root_index, scan_id, source, row, destination)
            impact = impacts[candidate["item_id"]]
            if impact["status"] == "partial":
                if impact["outgoing_coverage"] != "limited_reference_observed":
                    blockers.append("historical_outgoing_" + impact["outgoing_coverage"])
                if impact["incoming_relation_changes"] or impact["outgoing_relation_changes"]:
                    blockers.append("historical_reference_relation_changed")
                if impact["outgoing_unresolved_edges"]:
                    blockers.append("historical_outgoing_reference_unresolved")
            results.append({"item_id": candidate["item_id"], "source_path": original,
                            "target_path": destination, "source_state": source_state,
                            "target_state": target_state, "portable_target_observation": portable_target,
                            "process_access": process_access,
                            "dependency_impact": impact,
                            "status": "blocked", "blockers": blockers})
        report = {**_binding(revision), "status": "blocked", "live_metadata_read": attempted,
                  "selected_count": len(results), "actionable_count": 0, "operations": results,
                  "historical_move_graph": historical_move_graph(selected),
                  "selected_logical_bytes": revision["validation"]["selected_logical_bytes"],
                  "effective_rights_verified": False, "complete_dependencies_verified": False,
                  "dependency_coverage": "latest_historical_edges_only",
                  "storage_verified": False, "recovery_verified": False,
                  "live_identity_verified": False, "dry_run_complete": False}
        if retirement is not None:
            # No partial aggregate counts when an observation was unavailable
            # or hit its existing limit. Individual successful rows remain
            # explicitly historical and cannot establish dependency absence.
            complete_rows = all(impact["status"] == "partial" for impact in impacts.values())
            report["retirement_impact"] = {
                "kind": "duplicate" if "duplicate_retirement" in revision else "version",
                "keep_item_id": retained, "keep_path": retirement["keep_path"],
                "status": "partial" if complete_rows else "incomplete",
                "observed_candidates": sum(impact["status"] == "partial"
                                           for impact in impacts.values()),
                "selected_candidates": len(selected),
                "reference_redirect_authorized": False,
                "dependency_absence_proven": False,
                "archive_authorized": False,
            }
            if complete_rows:
                keys = ("incoming_from_retained", "incoming_from_selected", "incoming_from_other",
                        "incoming_from_unmoved_changed", "outgoing_to_retained",
                        "outgoing_to_retained_changed")
                report["retirement_impact"]["counts"] = {
                    key: sum(impact["archival_edges"][key] for impact in impacts.values())
                    for key in keys
                }
        report["inspection_digest"] = placement._digest(report)
        if len(_json(report).encode("ascii")) > MAX_PAYLOAD_BYTES:
            raise AuditError("plan_inspection_limit")
        return report
