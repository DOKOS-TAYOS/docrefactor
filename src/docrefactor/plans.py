"""Append-only blocked historical plan drafts; no execution or approval.

A save confirms the exact draft, not permission to move. All public reads
recompute the current evidence before exposing any saved paths.
"""
from __future__ import annotations

import json
import re
import sqlite3

from . import placement
from .core import AuditError, Config
from .inventory import now, source_id
from .storage import assert_policy_current, database

VERSION = 1
MAX_REVISIONS = 32
MAX_TOTAL_REVISIONS = 128
MAX_PAYLOAD_BYTES = 512 * 1024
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


def _proposal(db: sqlite3.Connection, config: Config, targets: list[str], *,
              root_index: int, expected_scope: str, scan_id: str | None,
              revision_id: int | None, previous_id: int | None,
              excluded_item_ids: list[str] | None = None) -> dict:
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
                                          revision_id=revision_id, connection=db)
    if placement_result["status"] != "completed":
        raise AuditError("placement_preview_abstained")
    return _assemble(config, source, root_index, previous_id, placement_result,
                     _context_digest(db, config, source), excluded_item_ids)


def _assemble(config: Config, source: str, root_index: int, previous_id: int | None,
              placement_result: dict, context: str, excluded_item_ids: list[str] | None) -> dict:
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
    encoded = _json(proposal)
    if len(encoded.encode("ascii")) > MAX_PAYLOAD_BYTES:
        raise AuditError("plan_payload_limit")
    digest = placement._digest({"purpose": "blocked_plan_draft_v1", "source_id": source, "proposal": proposal})
    return {**proposal, "revision_digest": digest}


def preview(config: Config, targets: list[str], *, expected_scope: str,
            root_index: int = 0, scan_id: str | None = None,
            revision_id: int | None = None, previous_id: int | None = None,
            excluded_item_ids: list[str] | None = None) -> dict:
    with database(config.state, create=False, config=config) as db:
        return {**_proposal(db, config, targets, root_index=root_index, expected_scope=expected_scope,
                            scan_id=scan_id, revision_id=revision_id, previous_id=previous_id,
                            excluded_item_ids=excluded_item_ids),
                "plan_persisted": False}


def save(config: Config, targets: list[str], expected_digest: str, *, expected_scope: str,
         root_index: int = 0, scan_id: str | None = None,
         revision_id: int | None = None, previous_id: int | None = None,
         confirmed: bool = False, excluded_item_ids: list[str] | None = None) -> dict:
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
                             excluded_item_ids=excluded_item_ids)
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
            targets = [f"{key}={value}" for key, value in stored["placement"]["targets"].items()]
            # Recompute the placement against the same snapshot. The current
            # revision is now itself the predecessor, so reconstruct the
            # historical binding from the trusted row rather than calling
            # the save proposal with its old predecessor.
            fresh = placement._preview(config, targets, expected_scope=config.scope_digest,
                                        root_index=root_index, scan_id=latest["scan_id"],
                                        revision_id=latest["taxonomy_revision_id"], connection=db)
            if fresh["status"] != "completed" or fresh["preview_digest"] != latest["preview_digest"]:
                return {**envelope, "status": "stale"}
            expected = _assemble(config, source, root_index, latest["previous_id"], fresh,
                                 latest["context_digest"], stored["excluded_item_ids"])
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
