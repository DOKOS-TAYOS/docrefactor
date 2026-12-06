"""Explicit, scoped local organization context. Notes never grant authority."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3

from .core import AuditError, Config
from .inventory import now, source_id
from .storage import assert_policy_current, database

CATEGORIES = ("fact", "preference", "policy_note", "hypothesis")
INTERVIEW_TOPICS = (
    {"key": "business", "category": "fact"},
    {"key": "departments", "category": "fact"},
    {"key": "projects", "category": "fact"},
    {"key": "historical_conventions", "category": "hypothesis"},
    {"key": "desired_structure", "category": "preference"},
    {"key": "constraints", "category": "policy_note"},
    {"key": "goals", "category": "preference"},
)
MAX_KEYS = 100
MAX_REVISIONS = 1000
KEY = re.compile(r"[a-z][a-z0-9_-]{0,63}", re.ASCII)


def _source(config: Config, root_index: int) -> str:
    if type(root_index) is not int or not 0 <= root_index < len(config.roots):
        raise AuditError("invalid_context_root")
    return source_id(config.roots[root_index])


def _text(value: object, maximum: int, *, empty: bool = False) -> bool:
    return (isinstance(value, str) and len(value) <= maximum
            and (empty or bool(value.strip()))
            and all(ord(c) >= 32 or c in "\n\t" for c in value)
            and not any(0xD800 <= ord(c) <= 0xDFFF for c in value))


def _entry(row: sqlite3.Row) -> dict[str, object]:
    result = dict(row)
    result["withdrawn"] = bool(result["withdrawn"])
    result["verified_fact"] = False
    result["effective_policy"] = False
    return result


def _result(config: Config, root_index: int, entries: list[dict[str, object]]) -> dict[str, object]:
    return {"scope_digest": config.scope_digest, "root_index": root_index,
            "entries": entries, "categories": list(CATEGORIES),
            "interview_topics": [dict(topic) for topic in INTERVIEW_TOPICS],
            "authorization_changed": False, "egress_authorized": False}


def current(config: Config, *, root_index: int = 0) -> dict[str, object]:
    source = _source(config, root_index)
    # No state is created by a read. A missing database is an empty context
    # only when no managed policy revision is expected.
    try:
        (config.state / "inventory.sqlite3").lstat()
    except FileNotFoundError:
        if config.managed_revision:
            raise AuditError("stale_policy_revision")
        return _result(config, root_index, [])
    with database(config.state, create=False, config=config) as db:
        return _result(config, root_index, current_entries(db, config, source))


def current_entries(db: sqlite3.Connection, config: Config, source: str) -> list[dict[str, object]]:
    rows = db.execute(
        "SELECT id,entry_key,category,statement,provenance,previous_id,actor,recorded_at,withdrawn "
        "FROM organization_revisions r WHERE scope_digest=? AND source_id=? "
        "AND id=(SELECT MAX(n.id) FROM organization_revisions n WHERE "
        "n.scope_digest=r.scope_digest AND n.source_id=r.source_id AND n.entry_key=r.entry_key) "
        "AND withdrawn=0 ORDER BY entry_key LIMIT ?",
        (config.scope_digest, source, MAX_KEYS),
    ).fetchall()
    return [_entry(row) for row in rows]


def _validate_revision(config: Config, key: str, category: str, statement: str, provenance: str,
                       *, root_index: int, expected_scope: str, previous_id: int | None,
                       withdrawn: bool) -> str:
    source = _source(config, root_index)
    if expected_scope != config.scope_digest:
        raise AuditError("stale_context_scope")
    if (not isinstance(key, str) or KEY.fullmatch(key) is None
            or category not in CATEGORIES or type(withdrawn) is not bool
            or not _text(statement, 1000, empty=withdrawn)
            or not _text(provenance, 300)
            or (withdrawn and (statement or previous_id is None))
            or (previous_id is not None and
                (type(previous_id) is not int or not 1 <= previous_id <= 2**53 - 1))):
        raise AuditError("invalid_context_revision")
    return source


def _check_revision(db: sqlite3.Connection, config: Config, source: str, key: str, category: str,
                    previous_id: int | None, withdrawn: bool) -> None:
    row = db.execute(
        "SELECT id,category,withdrawn FROM organization_revisions "
        "WHERE scope_digest=? AND source_id=? AND entry_key=? ORDER BY id DESC LIMIT 1",
        (config.scope_digest, source, key),
    ).fetchone()
    if previous_id != (row["id"] if row else None):
        raise AuditError("stale_context_revision")
    if row and row["category"] != category:
        raise AuditError("context_category_immutable")
    if withdrawn and row["withdrawn"]:
        raise AuditError("context_already_withdrawn")
    count = db.execute(
        "SELECT COUNT(*) AS revisions,COUNT(DISTINCT entry_key) AS keys "
        "FROM organization_revisions WHERE scope_digest=? AND source_id=?",
        (config.scope_digest, source),
    ).fetchone()
    if count["revisions"] >= MAX_REVISIONS or (row is None and count["keys"] >= MAX_KEYS):
        raise AuditError("context_revision_limit")


def revise(config: Config, key: str, category: str, statement: str, provenance: str, *,
           root_index: int = 0, expected_scope: str, previous_id: int | None = None,
           withdrawn: bool = False, confirmed: bool = False) -> dict[str, object]:
    if confirmed is not True:
        raise AuditError("explicit_context_confirmation_required")
    source = _validate_revision(config, key, category, statement, provenance, root_index=root_index,
                                expected_scope=expected_scope, previous_id=previous_id, withdrawn=withdrawn)
    with database(config.state, create=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        assert_policy_current(db, config)
        _check_revision(db, config, source, key, category, previous_id, withdrawn)
        cursor = db.execute(
            "INSERT INTO organization_revisions(scope_digest,source_id,entry_key,category,statement,"
            "provenance,previous_id,actor,recorded_at,withdrawn) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (config.scope_digest, source, key, category, statement, provenance,
             previous_id, "local_operator", now(), int(withdrawn)),
        )
        saved = db.execute(
            "SELECT id,entry_key,category,statement,provenance,previous_id,actor,recorded_at,withdrawn "
            "FROM organization_revisions WHERE id=?", (cursor.lastrowid,),
        ).fetchone()
        return _result(config, root_index, [_entry(saved)])


def _reentry_proposal(config: Config, key: str, category: str, statement: str, provenance: str,
                      *, root_index: int, expected_scope: str) -> dict[str, object]:
    source = _validate_revision(config, key, category, statement, provenance, root_index=root_index,
                                expected_scope=expected_scope, previous_id=None, withdrawn=False)
    payload = {
        "intent": "context_reentry", "contract_version": 1,
        "scope_digest": config.scope_digest, "root_index": root_index, "source_id": source,
        "entry_key": key, "category": category, "statement": statement, "provenance": provenance,
        "previous_id": None, "withdrawn": False, "actor": "local_operator",
        "verified_fact": False, "effective_policy": False, "authorization_changed": False,
        "egress_authorized": False, "source_writes": False, "source_content_read": False,
        "model_calls": 0, "prior_scope_read": False,
    }
    canonical = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return {**payload, "approval_digest": hashlib.sha256(canonical.encode("ascii")).hexdigest()}


def preview_reentry(config: Config, key: str, category: str, statement: str, provenance: str, *,
                    root_index: int = 0, expected_scope: str) -> dict[str, object]:
    """Preview operator-supplied declarations, never read or copy previous scopes."""
    proposal = _reentry_proposal(config, key, category, statement, provenance,
                                root_index=root_index, expected_scope=expected_scope)
    # As with current(), do not create state just to present a declaration.
    try:
        (config.state / "inventory.sqlite3").lstat()
    except FileNotFoundError:
        if config.managed_revision:
            raise AuditError("stale_policy_revision")
        if MAX_KEYS < 1 or MAX_REVISIONS < 1:
            raise AuditError("context_revision_limit")
    else:
        with database(config.state, create=False, config=config) as db:
            _check_revision(db, config, str(proposal["source_id"]), key, category, None, False)
    return {**proposal, "context_persisted": False}


def approve_reentry(config: Config, key: str, category: str, statement: str, provenance: str,
                    expected_digest: str, *, root_index: int = 0, expected_scope: str,
                    confirmed: bool = False) -> dict[str, object]:
    """Record a fresh local declaration after exact scope-bound approval."""
    if confirmed is not True:
        raise AuditError("explicit_context_confirmation_required")
    proposal = _reentry_proposal(config, key, category, statement, provenance,
                                root_index=root_index, expected_scope=expected_scope)
    if not isinstance(expected_digest, str) or proposal["approval_digest"] != expected_digest:
        raise AuditError("stale_context_reentry_preview")
    # revise checks the managed policy, empty predecessor and quota again in
    # its write transaction; a concurrent insertion or replay cannot replace it.
    result = revise(config, key, category, statement, provenance, root_index=root_index,
                    expected_scope=expected_scope, confirmed=True)
    return {**result, "intent": "context_reentry", "approval_digest": expected_digest,
            "context_persisted": True, "prior_scope_read": False, "source_writes": False,
            "source_content_read": False, "model_calls": 0}


def history(config: Config, key: str, *, root_index: int = 0, after: int = 0,
            limit: int = 20) -> dict[str, object]:
    source = _source(config, root_index)
    if (not isinstance(key, str) or KEY.fullmatch(key) is None
            or type(after) is not int or not 0 <= after <= 2**63 - 1
            or type(limit) is not int or not 1 <= limit <= 100):
        raise AuditError("invalid_context_history")
    with database(config.state, create=False, config=config) as db:
        rows = db.execute(
            "SELECT id,entry_key,category,statement,provenance,previous_id,actor,recorded_at,withdrawn "
            "FROM organization_revisions WHERE scope_digest=? AND source_id=? AND entry_key=? "
            "AND id>? ORDER BY id LIMIT ?", (config.scope_digest, source, key, after, limit + 1),
        ).fetchall()
        result = _result(config, root_index, [_entry(row) for row in rows[:limit]])
        result["next_after"] = rows[limit - 1]["id"] if len(rows) > limit else None
        return result
