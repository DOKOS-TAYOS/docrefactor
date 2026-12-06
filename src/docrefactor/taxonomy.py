"""Versioned operator-approved taxonomy and naming preferences.

Local state only. Rules and naming preferences are not effective access
policy, placement decisions, or source operations.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3

from .analytics import _query, _taxonomy_preview, _taxonomy_rules
from .core import AuditError, Config
from .inventory import now, select_scan, source_id
from .storage import assert_policy_current, database

VERSION = 1
MAX_REVISIONS = 128
MAX_TOTAL_REVISIONS = 4096
MAX_HISTORY = 50
NAMING_PATTERNS = (
    "lowercase_ascii", "no_whitespace", "no_leading_dot",
    "underscore_separator", "hyphen_separator",
)
DIGEST = re.compile(r"[0-9a-f]{64}", re.ASCII)


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def _source(config: Config, root_index: int) -> str:
    if type(root_index) is not int or not 0 <= root_index < len(config.roots):
        raise AuditError("invalid_taxonomy_root")
    return source_id(config.roots[root_index])


def _naming(values: list[str]) -> list[str]:
    if (type(values) is not list or len(values) > len(NAMING_PATTERNS)
            or any(type(value) is not str or value not in NAMING_PATTERNS for value in values)
            or len(set(values)) != len(values)
            or {"underscore_separator", "hyphen_separator"} <= set(values)):
        raise AuditError("invalid_naming_patterns")
    return sorted(values)


def _latest(db: sqlite3.Connection, config: Config, source: str) -> sqlite3.Row | None:
    return db.execute(
        "SELECT * FROM taxonomy_revisions WHERE scope_digest=? AND source_id=? "
        "ORDER BY id DESC LIMIT 1", (config.scope_digest, source),
    ).fetchone()


def _proposal(db: sqlite3.Connection, config: Config, rules: list[str],
              naming: list[str], *, root_index: int, withdrawn: bool) -> dict[str, object]:
    source = _source(config, root_index)
    if type(withdrawn) is not bool:
        raise AuditError("invalid_taxonomy_revision")
    latest = _latest(db, config, source)
    snapshot = select_scan(db, config)
    scan_id = snapshot["id"]
    if withdrawn:
        if (type(rules) is not list or rules or type(naming) is not list or naming
                or latest is None or latest["withdrawn"]):
            raise AuditError("invalid_taxonomy_withdrawal")
        mapping: dict[str, str] = {}
        patterns: list[str] = []
        report = None
    else:
        mapping = _taxonomy_rules(rules)
        patterns = _naming(naming)
        report = _taxonomy_preview(config, mapping, root_index=root_index,
                                   scan_id=scan_id, connection=db)
    proposal = {
        "contract_version": VERSION, "scope_digest": config.scope_digest,
        "root_index": root_index, "scan_id": scan_id,
        "previous_id": latest["id"] if latest is not None else None,
        "rules": mapping, "naming_patterns": patterns, "withdrawn": withdrawn,
        "report": report, "report_digest": report["preview_digest"] if report else None,
        "taxonomy_persisted": False, "effective_policy": False,
        "placement_authorized": False, "source_writes": False,
        "egress_authorized": False, "model_calls": 0,
    }
    # Bind the source identity too, even though it is not returned to callers.
    binding = {"purpose": "taxonomy_revision", "source_id": source, "proposal": proposal}
    return {**proposal, "approval_digest": hashlib.sha256(_json(binding).encode("ascii")).hexdigest()}


def preview_revision(config: Config, rules: list[str], naming: list[str], *,
                     root_index: int = 0, withdrawn: bool = False) -> dict[str, object]:
    with database(config.state, create=False, config=config) as db:
        return _proposal(db, config, rules, naming, root_index=root_index, withdrawn=withdrawn)


def _record(row: sqlite3.Row) -> dict[str, object]:
    return {
        "id": row["id"], "scan_id": row["scan_id"], "previous_id": row["previous_id"],
        "contract_version": row["contract_version"], "rules": json.loads(row["rules_json"]),
        "naming_patterns": json.loads(row["naming_json"]), "report_digest": row["report_digest"],
        "approval_digest": row["approval_digest"], "withdrawn": bool(row["withdrawn"]),
        "actor": row["actor"], "recorded_at": row["recorded_at"],
    }


def approve_revision(config: Config, rules: list[str], naming: list[str],
                     expected_digest: str, *, root_index: int = 0,
                     withdrawn: bool = False, confirmed: bool = False) -> dict[str, object]:
    if confirmed is not True:
        raise AuditError("explicit_taxonomy_revision_confirmation_required")
    if type(expected_digest) is not str or DIGEST.fullmatch(expected_digest) is None:
        raise AuditError("stale_taxonomy_revision_preview")
    source = _source(config, root_index)
    # Preview is required before approval; do not initialize missing state.
    with database(config.state, create=False, config=config):
        pass
    with database(config.state, create=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        assert_policy_current(db, config)
        proposal = _proposal(db, config, rules, naming, root_index=root_index, withdrawn=withdrawn)
        if proposal["approval_digest"] != expected_digest:
            raise AuditError("stale_taxonomy_revision_preview")
        count = db.execute(
            "SELECT COUNT(*) FROM taxonomy_revisions WHERE scope_digest=? AND source_id=?",
            (config.scope_digest, source),
        ).fetchone()[0]
        total = db.execute("SELECT COUNT(*) FROM taxonomy_revisions").fetchone()[0]
        if count >= MAX_REVISIONS or total >= MAX_TOTAL_REVISIONS:
            raise AuditError("taxonomy_revision_limit")
        cursor = db.execute(
            "INSERT INTO taxonomy_revisions(scope_digest,source_id,scan_id,previous_id,"
            "contract_version,rules_json,naming_json,report_digest,approval_digest,actor,recorded_at,withdrawn)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (config.scope_digest, source, proposal["scan_id"], proposal["previous_id"],
             VERSION, _json(proposal["rules"]), _json(proposal["naming_patterns"]),
             proposal["report_digest"], expected_digest, "local_operator", now(), int(withdrawn)),
        )
        saved = db.execute("SELECT * FROM taxonomy_revisions WHERE id=?", (cursor.lastrowid,)).fetchone()
        return {**proposal, "taxonomy_persisted": True, "revision": _record(saved)}


def _revision_status(row: sqlite3.Row | None, scan_id: str) -> str:
    if row is None:
        return "not_configured"
    if row["withdrawn"]:
        return "withdrawn"
    if row["scan_id"] != scan_id:
        return "stale_scan"
    return "current_historical"


def current_revision(config: Config, *, root_index: int = 0) -> dict[str, object]:
    source = _source(config, root_index)
    with database(config.state, create=False, config=config) as db:
        row = _latest(db, config, source)
        snapshot = select_scan(db, config)
        status = _revision_status(row, snapshot["id"])
        return {
            "status": status, "root_index": root_index, "scope_digest": config.scope_digest,
            "scan_id": snapshot["id"], "revision": _record(row) if row is not None else None,
            "effective_policy": False, "placement_authorized": False,
            "source_writes": False, "egress_authorized": False, "model_calls": 0,
        }


def assess_naming(config: Config, *, root_index: int = 0,
                  scan_id: str | None = None,
                  revision_id: int | None = None) -> dict[str, object]:
    """Assess only the current approved historical revision in one read snapshot."""
    source = _source(config, root_index)
    if revision_id is not None and (type(revision_id) is not int or not 1 <= revision_id <= 2**63 - 1):
        raise AuditError("invalid_naming_revision")
    with database(config.state, create=False, config=config) as db:
        snapshot = select_scan(db, config)
        if scan_id is not None and scan_id != snapshot["id"]:
            raise AuditError("stale_analytics_scan")
        row = _latest(db, config, source)
        if revision_id is not None and (row is None or row["id"] != revision_id):
            raise AuditError("stale_naming_revision")
        revision_status = _revision_status(row, snapshot["id"])
        result = {
            "intent": "naming_assessment", "assessment_version": 1,
            "root_index": root_index, "scope_digest": config.scope_digest,
            "scan_id": snapshot["id"], "inventory_status": snapshot["status"],
            "revision_id": row["id"] if row is not None else None,
            "revision_status": revision_status, "freshness": "historical_inventory",
            "model_calls": 0, "source_content_read": False, "source_writes": False,
            "egress_authorized": False, "effective_acl_evaluated": False,
            "placement_authorized": False, "effective_policy": False,
            "naming_assessed": False, "rename_authorized": False,
        }
        if revision_status != "current_historical":
            return {**result, "status": "abstained", "reason": revision_status}
        if row["contract_version"] != VERSION:
            return {**result, "status": "abstained", "reason": "unsupported_revision_version"}
        patterns = _naming(json.loads(row["naming_json"]))
        if not patterns:
            return {**result, "status": "abstained", "reason": "no_naming_patterns"}
        report = _query(config, "naming_assessment", None, root_index=root_index,
                        scan_id=snapshot["id"], naming=patterns, connection=db)
        return {**report, **result, "naming_assessed": True, "naming_patterns": patterns}


def history(config: Config, *, root_index: int = 0, after: int = 0,
            limit: int = MAX_HISTORY) -> dict[str, object]:
    source = _source(config, root_index)
    if (type(after) is not int or not 0 <= after <= 2**63 - 1
            or type(limit) is not int or not 1 <= limit <= MAX_HISTORY):
        raise AuditError("invalid_taxonomy_history")
    with database(config.state, create=False, config=config) as db:
        rows = db.execute(
            "SELECT * FROM taxonomy_revisions WHERE scope_digest=? AND source_id=? "
            "AND id>? ORDER BY id LIMIT ?", (config.scope_digest, source, after, limit + 1),
        ).fetchall()
        return {"scope_digest": config.scope_digest, "root_index": root_index,
                "revisions": [_record(row) for row in rows[:limit]],
                "next_after": rows[limit - 1]["id"] if len(rows) > limit else None,
                "placement_authorized": False, "egress_authorized": False}
