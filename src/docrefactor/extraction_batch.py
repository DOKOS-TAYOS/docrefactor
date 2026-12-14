"""Explicit, bounded and durable evidence extraction jobs.

One item and its derived evidence commit together. No automatic driver,
source changes, egress, live freshness inference or clearance.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
import uuid
from pathlib import PurePosixPath
from typing import Sequence

from .change_source import active_scan
from .core import AuditError, Config
from .evidence import record_in_snapshot
from .extraction import ADAPTERS, MAX_BYTES, isolation_rejection, pdf_availability
from .inventory import now, select_scan, source_id
from .storage import assert_policy_current, database

CONTRACT_VERSION = 1
MAX_ITEMS = 128
MAX_BATCH_BYTES = 32 * 1024**2
MAX_BATCHES = 64
CATEGORY = re.compile(r"[a-z_]{1,80}", re.ASCII)


def _valid_uuid(value: object) -> bool:
    try:
        return isinstance(value, str) and str(uuid.UUID(value)) == value
    except (ValueError, AttributeError):
        return False


def _selection(config: Config, root_index: int, scan_id: str, items: Sequence[str]) -> tuple[str, ...]:
    if (type(root_index) is not int or not 0 <= root_index < len(config.roots)
            or not _valid_uuid(scan_id) or isinstance(items, (str, bytes))
            or not 1 <= len(items) <= MAX_ITEMS or any(not _valid_uuid(item) for item in items)
            or len(set(items)) != len(items)):
        raise AuditError("invalid_extraction_batch_selection")
    return tuple(items)


def _current(db: sqlite3.Connection, config: Config, scan_id: str) -> sqlite3.Row:
    if active_scan(db, config):
        raise AuditError("extraction_batch_requires_idle_scan")
    snapshot = select_scan(db, config)
    if snapshot["id"] != scan_id:
        raise AuditError("stale_extraction_batch_scan")
    return snapshot



MAX_READINESS_FILES = 10_000


def _admission_reason(config: Config, root_index: int, row: sqlite3.Row) -> str | None:
    """Historical metadata eligibility shared with exact batch preview."""
    if not config.allows("read", root_index, row["relative_path"],
                         directory=row["kind"] == "directory", size=row["size"]):
        return "read_restricted"
    if row["kind"] != "file" or row["nlink"] != 1 or row["inode"] == "0":
        return "unsupported_extraction_item"
    adapter = ADAPTERS.get(PurePosixPath(row["relative_path"]).suffix.casefold())
    if adapter is None:
        return "unsupported_extraction_format"
    if (rejection := isolation_rejection(config, adapter)) is not None:
        return rejection
    if adapter == "pdf" and (availability := pdf_availability()) != "available":
        return availability
    if type(row["size"]) is not int or not 0 <= row["size"] <= MAX_BYTES:
        return "file_size_limit"
    return None


def readiness(config: Config, *, root_index: int = 0, scan_id: str | None = None,
              limit: int = MAX_READINESS_FILES) -> dict[str, object]:
    """Count candidates and blockers without reading or revealing file contents."""
    if (type(root_index) is not int or not 0 <= root_index < len(config.roots)
            or type(limit) is not int or not 1 <= limit <= MAX_READINESS_FILES
            or (scan_id is not None and not _valid_uuid(scan_id))):
        raise AuditError("invalid_extraction_readiness_request")
    counts = dict.fromkeys(("candidate", "blocked", "read_denied"), 0)
    by_format: dict[str, dict[str, int]] = {}
    reasons: dict[str, int] = {}
    with database(config.state, create=False, config=config) as db:
        current = scan_id if scan_id is not None else select_scan(db, config)["id"]
        snapshot = _current(db, config, current)
        rows = db.execute(
            "SELECT kind,relative_path,size,nlink,inode FROM entries "
            "WHERE scan_id=? AND source_id=? AND kind='file' ORDER BY relative_path LIMIT ?",
            (current, source_id(config.roots[root_index]), limit + 1),
        ).fetchall()
        for row in rows[:limit]:
            reason = _admission_reason(config, root_index, row)
            if reason == "read_restricted":
                counts["read_denied"] += 1
                continue  # Do not expose even the format of a denied file.
            adapter = ADAPTERS.get(PurePosixPath(row["relative_path"]).suffix.casefold(), "other")
            category = "candidate" if reason is None else "blocked"
            counts[category] += 1
            group = by_format.setdefault(adapter, {"candidate": 0, "blocked": 0})
            group[category] += 1
            if reason is not None:
                reasons[reason] = reasons.get(reason, 0) + 1
        all_observed = len(rows) <= limit
        return {
            "status": "observed" if all_observed and snapshot["status"] == "completed" else "partial",
            "scan_id": current, "scope_digest": config.scope_digest, "root_index": root_index,
            "inventory_status": snapshot["status"], "examined_files": min(len(rows), limit),
            "file_limit": limit, "examined_all_observed_files": all_observed,
            "counts": counts, "by_format": dict(sorted(by_format.items())),
            "blocked_by_reason": dict(sorted(reasons.items())),
            "coverage": "historical_metadata_only", "read_permission_verified": False,
            "source_contents_read": False, "state_modified": False, "source_modified": False,
            "egress_authorized": False, "eligible_for_removal": False,
        }


def _preview(db: sqlite3.Connection, config: Config, scan_id: str,
             root_index: int, selected: tuple[str, ...]) -> dict[str, object]:
    snapshot = _current(db, config, scan_id)
    source = source_id(config.roots[root_index])
    rows = []
    total = 0
    for item in selected:
        row = db.execute(
            "SELECT kind,relative_path,size,nlink,device,inode,mtime_ns,mode FROM entries "
            "WHERE scan_id=? AND source_id=? AND item_id=?", (scan_id, source, item),
        ).fetchone()
        if row is None:
            raise AuditError("unknown_item_for_current_scope")
        reason = _admission_reason(config, root_index, row)
        if reason is None:
            total += row["size"]
        # Never disclose a denied path, size, metadata or format in this view.
        rows.append({"item_id": item, "status": "pending" if reason is None else "rejected",
                     "reason": reason, "approved_bytes": row["size"] if reason is None else 0,
                     "revision": {key: row[key] for key in ("device", "inode", "size", "mtime_ns", "mode", "nlink")}
                     if reason is None else None})
    if total > MAX_BATCH_BYTES:
        raise AuditError("extraction_batch_byte_limit")
    result = {
        "status": "preview", "contract_version": CONTRACT_VERSION, "scan_id": scan_id,
        "scope_digest": config.scope_digest, "root_index": root_index,
        "inventory_status": snapshot["status"], "items": rows, "approved_bytes": total,
        **({"required_extraction_isolation": config.extraction_isolation}
           if config.extraction_isolation is not None else {}),
        "source_contents_read": False, "source_modified": False, "state_modified": False,
        "egress_authorized": False, "eligible_for_removal": False,
    }
    digest = hashlib.sha256(json.dumps(result, sort_keys=True, ensure_ascii=True,
                                       separators=(",", ":")).encode("ascii")).hexdigest()
    return {**result, "approval_digest": digest}


def preview(config: Config, scan_id: str, items: Sequence[str], *,
            root_index: int = 0) -> dict[str, object]:
    selected = _selection(config, root_index, scan_id, items)
    with database(config.state, create=False, config=config) as db:
        return _preview(db, config, scan_id, root_index, selected)


def _job(db: sqlite3.Connection, config: Config, batch_id: str) -> sqlite3.Row:
    if not _valid_uuid(batch_id):
        raise AuditError("invalid_extraction_batch_id")
    row = db.execute("SELECT * FROM extraction_batches WHERE id=? AND scope_digest=?",
                     (batch_id, config.scope_digest)).fetchone()
    if row is None:
        raise AuditError("unknown_extraction_batch_for_current_scope")
    return row


def _result(db: sqlite3.Connection, config: Config, job: sqlite3.Row) -> dict[str, object]:
    rows = [dict(row) for row in db.execute(
        "SELECT ordinal,item_id,status,reason,evidence_id FROM extraction_batch_items "
        "WHERE batch_id=? ORDER BY ordinal", (job["id"],))]
    counts = {key: sum(row["status"] == key for row in rows)
              for key in ("pending", "completed", "partial", "rejected")}
    current = select_scan(db, config)["id"] == job["scan_id"]
    state = job["state"]
    status = ("cancelled" if state == "cancelled" else "completed"
              if state == "finished" and counts["completed"] == len(rows) else "partial")
    return {
        "batch_id": job["id"], "scan_id": job["scan_id"], "scope_digest": job["scope_digest"],
        "root_index": job["root_index"], "approval_digest": job["approval_digest"],
        "contract_version": job["contract_version"], "state": state, "status": status,
        "created_at": job["created_at"], "updated_at": job["updated_at"], "counts": counts,
        "items": rows, "current_scan": current,
        "resume_allowed": state == "active" and current and not active_scan(db, config)
                          and job["contract_version"] == CONTRACT_VERSION,
        "coverage": "approved_selected_items_only", "freshness": "historical_observations_only",
        **({"required_extraction_isolation": config.extraction_isolation}
           if config.extraction_isolation is not None else {}),
        "complete_inventory_coverage": False, "dependency_absence_proven": False,
        "source_modified": False, "egress_authorized": False, "eligible_for_removal": False,
    }


def start(config: Config, scan_id: str, items: Sequence[str], approval_digest: str, *,
          root_index: int = 0, confirmed: bool = False) -> dict[str, object]:
    if confirmed is not True:
        raise AuditError("explicit_extraction_batch_approval_required")
    if not isinstance(approval_digest, str) or re.fullmatch(r"[a-f0-9]{64}", approval_digest) is None:
        raise AuditError("invalid_extraction_batch_digest")
    selected = _selection(config, root_index, scan_id, items)
    with database(config.state, create=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        assert_policy_current(db, config)
        proposal = _preview(db, config, scan_id, root_index, selected)
        if not secrets.compare_digest(proposal["approval_digest"], approval_digest):
            raise AuditError("stale_extraction_batch_preview")
        if db.execute("SELECT 1 FROM extraction_batches WHERE scope_digest=? AND state='active' "
                      "AND scan_id=? LIMIT 1", (config.scope_digest, scan_id)).fetchone():
            raise AuditError("extraction_batch_already_active")
        if db.execute("SELECT COUNT(*) FROM extraction_batches").fetchone()[0] >= MAX_BATCHES:
            raise AuditError("extraction_batch_storage_limit")
        if not any(row["status"] == "pending" for row in proposal["items"]):
            raise AuditError("no_eligible_extraction_batch_items")
        batch_id = str(uuid.uuid4())
        timestamp = now()
        db.execute("INSERT INTO extraction_batches VALUES (?,?,?,?,?,?,?,?,?)",
                   (batch_id, scan_id, config.scope_digest, root_index, approval_digest,
                    CONTRACT_VERSION, "active", timestamp, timestamp))
        db.executemany("INSERT INTO extraction_batch_items VALUES (?,?,?,?,?,NULL)",
                       ((batch_id, ordinal, row["item_id"], row["status"], row["reason"])
                        for ordinal, row in enumerate(proposal["items"])))
        return _result(db, config, _job(db, config, batch_id))


def status(config: Config, batch_id: str) -> dict[str, object]:
    with database(config.state, create=False, config=config) as db:
        return _result(db, config, _job(db, config, batch_id))


def list_batches(config: Config, *, root_index: int = 0) -> dict[str, object]:
    """Bounded current-scope job discovery without opening source files."""
    if type(root_index) is not int or not 0 <= root_index < len(config.roots):
        raise AuditError("invalid_root_index")
    with database(config.state, create=False, config=config) as db:
        rows = db.execute(
            "SELECT * FROM extraction_batches WHERE scope_digest=? AND root_index=? "
            "ORDER BY (state='active') DESC,created_at DESC,id LIMIT ?",
            (config.scope_digest, root_index, MAX_BATCHES),
        ).fetchall()
        jobs = []
        for row in rows:
            summary = _result(db, config, row)
            summary.pop("items")
            jobs.append(summary)
        return {"batches": jobs, "root_index": root_index, "scope_digest": config.scope_digest,
                "source_contents_read": False, "state_modified": False}


def step(config: Config, batch_id: str, *, confirmed: bool = False,
         expected_ordinal: int | None = None) -> dict[str, object]:
    if confirmed is not True:
        raise AuditError("explicit_extraction_batch_step_required")
    if expected_ordinal is not None and (
        type(expected_ordinal) is not int or not 0 <= expected_ordinal < MAX_ITEMS
    ):
        raise AuditError("invalid_extraction_batch_ordinal")
    with database(config.state, create=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        assert_policy_current(db, config)
        job = _job(db, config, batch_id)
        if job["state"] != "active":
            return _result(db, config, job)
        if job["contract_version"] != CONTRACT_VERSION:
            raise AuditError("stale_extraction_batch_contract")
        _current(db, config, job["scan_id"])
        pending = db.execute(
            "SELECT ordinal,item_id FROM extraction_batch_items WHERE batch_id=? "
            "AND status='pending' ORDER BY ordinal LIMIT 1", (batch_id,),
        ).fetchone()
        if pending is None:
            raise AuditError("extraction_batch_inconsistent")
        if expected_ordinal is not None and pending["ordinal"] != expected_ordinal:
            raise AuditError("stale_extraction_batch_checkpoint")
        db.execute("SAVEPOINT item_observation")
        try:
            observation = record_in_snapshot(db, config, pending["item_id"],
                                             root_index=job["root_index"], scan_id=job["scan_id"])
        except (AuditError, OSError) as exc:
            db.execute("ROLLBACK TO item_observation")
            db.execute("RELEASE item_observation")
            reason = str(exc) if isinstance(exc, AuditError) and CATEGORY.fullmatch(str(exc)) else "extraction_failed"
            result_status, evidence_id = "rejected", None
        else:
            db.execute("RELEASE item_observation")
            result_status, evidence_id = observation["observation"]["status"], observation["evidence_id"]
            reason = None
        db.execute("UPDATE extraction_batch_items SET status=?,reason=?,evidence_id=? "
                   "WHERE batch_id=? AND ordinal=?",
                   (result_status, reason, evidence_id, batch_id, pending["ordinal"]))
        remaining = db.execute("SELECT 1 FROM extraction_batch_items WHERE batch_id=? AND status='pending'",
                               (batch_id,)).fetchone()
        db.execute("UPDATE extraction_batches SET state=?,updated_at=? WHERE id=?",
                   ("active" if remaining else "finished", now(), batch_id))
        return _result(db, config, _job(db, config, batch_id))


def cancel(config: Config, batch_id: str, *, confirmed: bool = False) -> dict[str, object]:
    if confirmed is not True:
        raise AuditError("explicit_extraction_batch_cancel_required")
    with database(config.state, create=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        assert_policy_current(db, config)
        job = _job(db, config, batch_id)
        if job["state"] == "active":
            db.execute("UPDATE extraction_batches SET state='cancelled',updated_at=? WHERE id=?",
                       (now(), batch_id))
        return _result(db, config, _job(db, config, batch_id))
