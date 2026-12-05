"""Explicit local derived evidence and conservative human review.

Observations are immutable, bound to a finalized scan and byte digest.
They are historical, never a proof of current filesystem state or clearance.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import uuid

from .core import AuditError, Config
from .extraction import extract_in_snapshot
from .inventory import now, select_scan, source_id
from .storage import assert_policy_current, database

MAX_PAGE = 100
LABELS = frozenset({"S2", "S3", "S4"})


def _identity(config: Config, root_index: int, item_id: str) -> str:
    try:
        valid = str(uuid.UUID(item_id)) == item_id
    except (TypeError, ValueError, AttributeError):
        valid = False
    if not valid or not 0 <= root_index < len(config.roots):
        raise AuditError("invalid_evidence_request")
    return source_id(config.roots[root_index])


def _latest_scan(db: sqlite3.Connection, config: Config, scan_id: str | None) -> str:
    current = select_scan(db, config)["id"]
    if scan_id is not None and scan_id != current:
        raise AuditError("stale_evidence_scan")
    return current


def _entry(db: sqlite3.Connection, config: Config, scan_id: str, source: str,
           root_index: int, item_id: str) -> sqlite3.Row:
    row = db.execute(
        "SELECT * FROM entries WHERE scan_id=? AND source_id=? AND item_id=?",
        (scan_id, source, item_id),
    ).fetchone()
    if row is None:
        raise AuditError("unknown_item_for_current_scope")
    if not config.allows("read", root_index, row["relative_path"],
                         directory=row["kind"] == "directory"):
        raise AuditError("read_restricted")
    return row


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def _latest(db: sqlite3.Connection, scan_id: str, source: str,
            item_id: str) -> sqlite3.Row | None:
    return db.execute(
        "SELECT * FROM document_evidence WHERE scan_id=? AND source_id=? AND item_id=? "
        "ORDER BY id DESC LIMIT 1", (scan_id, source, item_id),
    ).fetchone()


def _result(db: sqlite3.Connection, row: sqlite3.Row) -> dict[str, object]:
    review = db.execute(
        "SELECT label,actor,reviewed_at FROM sensitivity_reviews WHERE evidence_id=?",
        (row["id"],),
    ).fetchone()
    return {
        "evidence_id": row["id"], "evidence_digest": row["digest"],
        "observation": json.loads(row["payload_json"]),
        "review": dict(review) if review else None,
        "freshness": "historical_observation_not_live_revalidated",
        "egress_authorized": False, "eligible_for_removal": False,
    }


def record(config: Config, item_id: str, *, root_index: int = 0,
           scan_id: str | None = None, confirmed: bool = False) -> dict[str, object]:
    if confirmed is not True:
        raise AuditError("explicit_evidence_recording_required")
    source = _identity(config, root_index, item_id)
    with database(config.state, create=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        assert_policy_current(db, config)
        scan_id = _latest_scan(db, config, scan_id)
        entry = _entry(db, config, scan_id, source, root_index, item_id)
        # Re-read even on identical metadata. No cache hit grants access.
        data = extract_in_snapshot(db, config, item_id, root_index=root_index, scan_id=scan_id)
        payload = {
            **data, "scope_digest": config.scope_digest,
            "metadata_revision": {k: entry[k] for k in
                                  ("device", "inode", "size", "mtime_ns", "mode", "nlink")},
            "derived_evidence_persisted": True,
        }
        digest = hashlib.sha256(_canonical(payload).encode()).hexdigest()
        db.execute("INSERT OR IGNORE INTO evidence_sources VALUES (?,?)", (scan_id, source))
        cursor = db.execute(
            "INSERT INTO document_evidence(scan_id,source_id,item_id,digest,payload_json) "
            "VALUES (?,?,?,?,?)", (scan_id, source, item_id, digest, _canonical(payload)),
        )
        evidence_id = cursor.lastrowid
        for ordinal, ref in enumerate(data["references"]):
            db.execute(
                "INSERT INTO reference_edges VALUES (?,?,?,?,?,?)",
                (evidence_id, ordinal, ref["line"], ref["status"],
                 ref.get("target_item_id"), int(ref.get("fragment_unverified", False))),
            )
        row = _latest(db, scan_id, source, item_id)
        if row is None:
            raise AuditError("evidence_record_failed")
        return _result(db, row)


def get_evidence(config: Config, item_id: str, *, root_index: int = 0,
                 scan_id: str | None = None) -> dict[str, object]:
    source = _identity(config, root_index, item_id)
    with database(config.state, create=False, config=config) as db:
        scan_id = _latest_scan(db, config, scan_id)
        _entry(db, config, scan_id, source, root_index, item_id)
        row = _latest(db, scan_id, source, item_id)
        if row is None:
            return {"status": "not_observed", "scan_id": scan_id, "item_id": item_id,
                    "egress_authorized": False, "eligible_for_removal": False}
        return _result(db, row)


def review(config: Config, item_id: str, evidence_digest: str, label: str, *,
           root_index: int = 0, scan_id: str | None = None,
           confirmed: bool = False) -> dict[str, object]:
    if confirmed is not True:
        raise AuditError("explicit_sensitivity_review_required")
    if label not in LABELS:
        raise AuditError("unsupported_sensitivity_label_for_coverage")
    if len(evidence_digest) != 64 or not evidence_digest.isascii():
        raise AuditError("invalid_evidence_digest")
    source = _identity(config, root_index, item_id)
    with database(config.state, create=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        assert_policy_current(db, config)
        scan_id = _latest_scan(db, config, scan_id)
        _entry(db, config, scan_id, source, root_index, item_id)
        row = _latest(db, scan_id, source, item_id)
        if row is None or not secrets.compare_digest(row["digest"], evidence_digest):
            raise AuditError("stale_evidence_digest")
        if db.execute("SELECT 1 FROM sensitivity_reviews WHERE evidence_id=?", (row["id"],)).fetchone():
            raise AuditError("evidence_already_reviewed")
        prior = json.loads(row["payload_json"])
        fresh = extract_in_snapshot(db, config, item_id, root_index=root_index, scan_id=scan_id)
        # The operator approves this observation only. A changed content hash
        # or adapter/result requires a new observation, even if size/mtime agree.
        keys = ("sha256", "adapter", "signals", "references", "references_truncated",
                "reference_coverage", "sensitivity_coverage", "content_coverage",
                "format_details", "coverage_gaps")
        if any(prior.get(k) != fresh.get(k) for k in keys):
            raise AuditError("evidence_revision_changed")
        db.execute("INSERT INTO sensitivity_reviews VALUES (?,?,?,?)",
                   (row["id"], label, "local_operator", now()))
        return _result(db, row)


def dependencies(config: Config, item_id: str, *, root_index: int = 0,
                 scan_id: str | None = None, direction: str = "incoming",
                 after: int = 0, limit: int = 50) -> dict[str, object]:
    source = _identity(config, root_index, item_id)
    if (direction not in {"incoming", "outgoing"} or type(after) is not int
            or not 0 <= after <= 2**63 - 1):
        raise AuditError("invalid_dependency_page")
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
        raise AuditError("invalid_dependency_page")
    with database(config.state, create=False, config=config) as db:
        scan_id = _latest_scan(db, config, scan_id)
        _entry(db, config, scan_id, source, root_index, item_id)
        # Latest successful observation of each source item only. No raw target
        # strings, no cross-scope joins and no inference about missing edges.
        # Cursor packs the evidence id and edge ordinal (max 128).
        condition = "e.item_id=?" if direction == "outgoing" else "r.target_item_id=?"
        rows = db.execute(
            "SELECT e.id AS evidence_id,e.item_id AS source_item_id,e.digest,r.ordinal,r.line,"
            "r.status,r.target_item_id,r.fragment_unverified "
            "FROM reference_edges r JOIN document_evidence e ON e.id=r.evidence_id "
            "WHERE e.scan_id=? AND e.source_id=? AND " + condition +
            " AND e.id=(SELECT MAX(n.id) FROM document_evidence n "
            "WHERE n.scan_id=e.scan_id AND n.source_id=e.source_id AND n.item_id=e.item_id) "
            "AND (e.id*256+r.ordinal)>? ORDER BY e.id,r.ordinal LIMIT ?",
            (scan_id, source, item_id, after, limit + 1),
        ).fetchall()
        items = []
        for row in rows[:limit]:
            _entry(db, config, scan_id, source, root_index, row["source_item_id"])
            if row["target_item_id"] is not None:
                _entry(db, config, scan_id, source, root_index, row["target_item_id"])
            items.append(dict(row))
        cursor = rows[limit - 1]["evidence_id"] * 256 + rows[limit - 1]["ordinal"] if len(rows) > limit else None
        return {
            "scan_id": scan_id, "item_id": item_id, "direction": direction,
            "items": items, "next_after": cursor, "coverage": "partial_observed_edges_only",
            "freshness": "historical_observations_not_live_revalidated",
            "absence_proven": False, "egress_authorized": False, "eligible_for_removal": False,
        }
