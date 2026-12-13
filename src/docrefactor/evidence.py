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
TAG_CODES = frozenset({
    "personal_data", "special_category_data", "commercial_confidentiality",
    "technical_confidentiality", "credentials", "security", "contractual_restriction",
    "intellectual_property", "third_party_rights", "lifecycle_issue", "quality_issue",
})
TAG_STATES = frozenset({"suspected", "present"})


def review_capabilities() -> dict[str, object]:
    return {"labels": sorted(LABELS), "tag_codes": sorted(TAG_CODES),
            "tag_states": sorted(TAG_STATES), "unlisted_tag_state": "unknown",
            "egress_authorized": False}


def validate_tags(tags: object) -> dict[str, str]:
    if not isinstance(tags, dict) or len(tags) > len(TAG_CODES):
        raise AuditError("invalid_review_tags")
    result = {}
    for key, value in tags.items():
        if (not isinstance(key, str) or key not in TAG_CODES
                or not isinstance(value, str) or value not in TAG_STATES):
            raise AuditError("invalid_review_tags")
        result[key] = value
    return result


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
                         directory=row["kind"] == "directory", size=row["size"]):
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


def _latest_review(db: sqlite3.Connection, evidence_id: int) -> sqlite3.Row | None:
    return db.execute(
        "SELECT id AS review_id,label,tags_json,actor,reviewed_at,previous_id "
        "FROM review_revisions WHERE evidence_id=? ORDER BY id DESC LIMIT 1",
        (evidence_id,),
    ).fetchone()


def _review_data(row: sqlite3.Row) -> dict[str, object]:
    value = dict(row)
    value["tags"] = validate_tags(json.loads(value.pop("tags_json")))
    value["unlisted_tag_state"] = "unknown"
    return value


def _result(db: sqlite3.Connection, row: sqlite3.Row) -> dict[str, object]:
    review = _latest_review(db, row["id"])
    return {
        "evidence_id": row["id"], "evidence_digest": row["digest"],
        "observation": json.loads(row["payload_json"]),
        "review": _review_data(review) if review else None,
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
        return record_in_snapshot(db, config, item_id, root_index=root_index, scan_id=scan_id)


def record_in_snapshot(db: sqlite3.Connection, config: Config, item_id: str, *,
                       root_index: int, scan_id: str) -> dict[str, object]:
    """Internal: caller owns confirmation, current-policy lock and transaction."""
    source = _identity(config, root_index, item_id)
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
           confirmed: bool = False, tags: dict[str, str] | None = None,
           previous_review_id: int | None = None) -> dict[str, object]:
    if confirmed is not True:
        raise AuditError("explicit_sensitivity_review_required")
    if label not in LABELS:
        raise AuditError("unsupported_sensitivity_label_for_coverage")
    if len(evidence_digest) != 64 or not evidence_digest.isascii():
        raise AuditError("invalid_evidence_digest")
    if previous_review_id is not None and (
        type(previous_review_id) is not int or not 1 <= previous_review_id <= 2**53 - 1
    ):
        raise AuditError("invalid_previous_review")
    chosen_tags = validate_tags(tags) if tags is not None else None
    source = _identity(config, root_index, item_id)
    with database(config.state, create=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        assert_policy_current(db, config)
        scan_id = _latest_scan(db, config, scan_id)
        _entry(db, config, scan_id, source, root_index, item_id)
        row = _latest(db, scan_id, source, item_id)
        if row is None or not secrets.compare_digest(row["digest"], evidence_digest):
            raise AuditError("stale_evidence_digest")
        current = _latest_review(db, row["id"])
        current_id = current["review_id"] if current else None
        if current_id is not None and previous_review_id is None:
            raise AuditError("evidence_already_reviewed")
        if previous_review_id != current_id:
            raise AuditError("stale_previous_review")
        if chosen_tags is None:
            chosen_tags = _review_data(current)["tags"] if current else {}
        prior = json.loads(row["payload_json"])
        fresh = extract_in_snapshot(db, config, item_id, root_index=root_index, scan_id=scan_id)
        # The operator approves this observation only. A changed content hash
        # or adapter/result requires a new observation, even if size/mtime agree.
        keys = ("sha256", "adapter", "signals", "references", "references_truncated",
                "reference_coverage", "sensitivity_coverage", "content_coverage",
                "format_details", "coverage_gaps", "extraction_isolation", "extraction_worker_profile")
        if any(prior.get(k) != fresh.get(k) for k in keys):
            raise AuditError("evidence_revision_changed")
        db.execute(
            "INSERT INTO review_revisions(evidence_id,label,tags_json,actor,reviewed_at,previous_id) "
            "VALUES (?,?,?,?,?,?)",
            (row["id"], label, _canonical(chosen_tags), "local_operator", now(), current_id),
        )
        return _result(db, row)


def review_history(config: Config, item_id: str, *, root_index: int = 0,
                   scan_id: str | None = None, evidence_digest: str | None = None,
                   after: int = 0, limit: int = 50) -> dict[str, object]:
    source = _identity(config, root_index, item_id)
    if (type(after) is not int or not 0 <= after <= 2**63 - 1
            or type(limit) is not int or not 1 <= limit <= MAX_PAGE
            or (after and evidence_digest is None)):
        raise AuditError("invalid_review_history_page")
    if evidence_digest is not None and (len(evidence_digest) != 64 or not evidence_digest.isascii()):
        raise AuditError("invalid_evidence_digest")
    with database(config.state, create=False, config=config) as db:
        scan_id = _latest_scan(db, config, scan_id)
        _entry(db, config, scan_id, source, root_index, item_id)
        evidence = _latest(db, scan_id, source, item_id)
        if evidence_digest is not None and (
            evidence is None or not secrets.compare_digest(evidence["digest"], evidence_digest)
        ):
            raise AuditError("stale_evidence_digest")
        rows = [] if evidence is None else db.execute(
            "SELECT id AS review_id,label,tags_json,actor,reviewed_at,previous_id "
            "FROM review_revisions WHERE evidence_id=? AND id>? ORDER BY id LIMIT ?",
            (evidence["id"], after, limit + 1),
        ).fetchall()
        return {
            "scan_id": scan_id, "item_id": item_id,
            "evidence_digest": evidence["digest"] if evidence else None,
            "items": [_review_data(row) for row in rows[:limit]],
            "next_after": rows[limit - 1]["review_id"] if len(rows) > limit else None,
            "freshness": "historical_observation_not_live_revalidated",
            "egress_authorized": False, "eligible_for_removal": False,
        }


def dependencies(config: Config, item_id: str, *, root_index: int = 0,
                 scan_id: str | None = None, direction: str = "incoming",
                 after: int = 0, limit: int = 50,
                 include_paths: bool = False) -> dict[str, object]:
    source = _identity(config, root_index, item_id)
    if type(include_paths) is not bool:
        raise AuditError("invalid_dependency_page")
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
        def display_path(entry: sqlite3.Row) -> str | None:
            # Optional UI labels use only admitted inventory metadata, never
            # the original link text. Omit overlong labels rather than truncate.
            path = entry["relative_path"]
            return path if len(path.encode("utf-8")) <= 1024 else None

        for row in rows[:limit]:
            origin = _entry(db, config, scan_id, source, root_index, row["source_item_id"])
            target = None
            if row["target_item_id"] is not None:
                target = _entry(db, config, scan_id, source, root_index, row["target_item_id"])
            item = dict(row)
            if include_paths:
                item["source_path"] = display_path(origin)
                item["target_path"] = display_path(target) if target is not None else None
            items.append(item)
        cursor = rows[limit - 1]["evidence_id"] * 256 + rows[limit - 1]["ordinal"] if len(rows) > limit else None
        return {
            "scan_id": scan_id, "item_id": item_id, "direction": direction,
            "items": items, "next_after": cursor, "coverage": "partial_observed_edges_only",
            "freshness": "historical_observations_not_live_revalidated",
            "absence_proven": False, "egress_authorized": False, "eligible_for_removal": False,
        }


MAX_COVERAGE_FILES = 10_000


def graph_coverage(config: Config, *, root_index: int = 0,
                   scan_id: str | None = None, limit: int = MAX_COVERAGE_FILES) -> dict[str, object]:
    """Bounded historical evidence accounting; never infer absent dependencies."""
    if (type(root_index) is not int or not 0 <= root_index < len(config.roots)
            or type(limit) is not int or not 1 <= limit <= MAX_COVERAGE_FILES):
        raise AuditError("invalid_graph_coverage_request")
    source = source_id(config.roots[root_index])
    counts = dict.fromkeys(("read_denied", "not_observed", "reference_not_evaluated",
                            "limited_reference_observed", "reference_truncated"), 0)
    edges: dict[str, int] = {}
    partial_content = 0
    with database(config.state, create=False, config=config) as db:
        current = _latest_scan(db, config, scan_id)
        snapshot = select_scan(db, config, current)
        rows = db.execute(
            "SELECT item_id,relative_path,size FROM entries WHERE scan_id=? AND source_id=? "
            "AND kind='file' ORDER BY relative_path LIMIT ?",
            (current, source, limit + 1),
        ).fetchall()
        for row in rows[:limit]:
            if not config.allows("read", root_index, row["relative_path"],
                                 directory=False, size=row["size"]):
                counts["read_denied"] += 1
                continue
            evidence = _latest(db, current, source, row["item_id"])
            if evidence is None:
                counts["not_observed"] += 1
                continue
            data = json.loads(evidence["payload_json"])
            partial_content += int(data["status"] != "completed")
            if data["reference_coverage"] not in {
                "limited_inline_markdown", "limited_office_external_relationships",
                "limited_pdf_remote_links"
            }:
                counts["reference_not_evaluated"] += 1
            elif data["references_truncated"]:
                counts["reference_truncated"] += 1
            else:
                counts["limited_reference_observed"] += 1
            for edge in db.execute(
                "SELECT status,COUNT(*) AS n FROM reference_edges WHERE evidence_id=? GROUP BY status",
                (evidence["id"],),
            ):
                edges[edge["status"]] = edges.get(edge["status"], 0) + edge["n"]
        return {
            "status": "partial", "scope_digest": config.scope_digest, "scan_id": current,
            "root_index": root_index, "inventory_status": snapshot["status"],
            "examined_files": min(len(rows), limit), "file_limit": limit,
            "examined_all_observed_files": len(rows) <= limit,
            "counts": counts, "observed_partial_content": partial_content,
            "edges_by_status": edges, "coverage": "latest_historical_observations_only",
            "absence_proven": False, "complete_graph": False,
            "source_contents_read": False, "state_modified": False,
            "egress_authorized": False, "eligible_for_removal": False,
        }
