"""Read-only, scope-bound impact assessment for historical state retention.

No deletion API, approval token, or eligibility claim. All previews abstain
until independent authority, holds, dependency and recovery gates exist.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import uuid

from .core import AuditError, Config
from .storage import SCHEMA_VERSION, database

MAX_SECONDS = 10

# Fixed SQL only. The counts describe relationships, not ownership or
# permission to remove any record. In particular a delta can link two scans.
COUNTS = {
    "entries": "SELECT COUNT(*) FROM entries WHERE scan_id=?",
    "issues": "SELECT COUNT(*) FROM issues WHERE scan_id=?",
    "scan_jobs": "SELECT COUNT(*) FROM scan_jobs WHERE scan_id=?",
    "scan_roots": "SELECT COUNT(*) FROM scan_roots WHERE scan_id=?",
    "scan_queue": "SELECT COUNT(*) FROM scan_queue WHERE scan_id=?",
    "scan_events": "SELECT COUNT(*) FROM scan_events WHERE scan_id=?",
    "scan_efficiency": "SELECT COUNT(*) FROM scan_efficiency WHERE scan_id=?",
    "policy_revisions": "SELECT COUNT(*) FROM policy_revisions WHERE scan_id=?",
    "document_evidence": "SELECT COUNT(*) FROM document_evidence WHERE scan_id=?",
    "extraction_batches": "SELECT COUNT(*) FROM extraction_batches WHERE scan_id=?",
    "extraction_batch_items": "SELECT COUNT(*) FROM extraction_batch_items i JOIN extraction_batches b ON b.id=i.batch_id WHERE b.scan_id=?",
    "evidence_sources": "SELECT COUNT(*) FROM evidence_sources WHERE scan_id=?",
    "reference_edges": "SELECT COUNT(*) FROM reference_edges r JOIN document_evidence e ON e.id=r.evidence_id WHERE e.scan_id=?",
    "sensitivity_reviews": "SELECT COUNT(*) FROM sensitivity_reviews r JOIN document_evidence e ON e.id=r.evidence_id WHERE e.scan_id=?",
    "review_revisions": "SELECT COUNT(*) FROM review_revisions r JOIN document_evidence e ON e.id=r.evidence_id WHERE e.scan_id=?",
    "version_designations": "SELECT COUNT(*) FROM version_designations WHERE scan_id=?",
    "taxonomy_revisions": "SELECT COUNT(*) FROM taxonomy_revisions WHERE scan_id=?",
    "plan_revisions": "SELECT COUNT(*) FROM plan_revisions WHERE scan_id=?",
}
DELTA_COUNT = "SELECT COUNT(*) FROM inventory_deltas WHERE base_id=? OR target_id=?"
DELTA_ITEMS = (
    "SELECT COUNT(*) FROM inventory_delta_items i JOIN inventory_deltas d ON d.id=i.delta_id "
    "WHERE d.base_id=? OR d.target_id=?"
)


def preview(config: Config, scan_id: str) -> dict[str, object]:
    try:
        if not isinstance(scan_id, str) or str(uuid.UUID(scan_id)) != scan_id:
            raise ValueError
    except ValueError as exc:
        raise AuditError("invalid_retention_scan_id") from exc
    with database(config.state, create=False, config=config) as db:
        deadline = time.monotonic() + MAX_SECONDS
        db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
        try:
            row = db.execute(
                "SELECT id,status,started_at,finished_at FROM scans WHERE id=? AND scope_digest=?",
                (scan_id, config.scope_digest),
            ).fetchone()
            if row is None:
                # Do not expose the existence or contents of other scopes.
                raise AuditError("no_scan_for_current_scope")
            latest = db.execute(
                "SELECT id FROM scans WHERE scope_digest=? AND status!='running' "
                "ORDER BY started_at DESC,id DESC LIMIT 1", (config.scope_digest,),
            ).fetchone()
            job = db.execute("SELECT state FROM scan_jobs WHERE scan_id=?", (scan_id,)).fetchone()
            counts = {name: db.execute(sql, (scan_id,)).fetchone()[0] for name, sql in COUNTS.items()}
            counts["inventory_deltas"] = db.execute(DELTA_COUNT, (scan_id, scan_id)).fetchone()[0]
            counts["inventory_delta_items"] = db.execute(DELTA_ITEMS, (scan_id, scan_id)).fetchone()[0]
            blockers = [
                "retention_authority_unverified", "holds_not_evaluated",
                "recovery_not_verified", "dependency_completeness_unverified",
                "deletion_not_implemented",
            ]
            if latest is not None and latest["id"] == scan_id:
                blockers.append("latest_finalized_inventory")
            if row["status"] != "completed" or job is None or job["state"] != "finished":
                blockers.append("not_completed_managed_inventory")
            if job is not None and job["state"] == "active":
                blockers.append("active_job")
            if counts["policy_revisions"]:
                blockers.append("policy_authority_dependency")
            if any(counts[name] for name in (
                "document_evidence", "evidence_sources", "reference_edges",
                "sensitivity_reviews", "review_revisions",
            )):
                blockers.append("document_evidence_dependency")
            if counts["extraction_batches"]:
                blockers.append("extraction_batch_dependency")
            if db.execute("SELECT 1 FROM extraction_batches WHERE scan_id=? AND state='active' LIMIT 1",
                          (scan_id,)).fetchone():
                blockers.append("active_extraction_batch")
            if counts["version_designations"]:
                blockers.append("version_decision_dependency")
            if counts["taxonomy_revisions"]:
                blockers.append("taxonomy_revision_dependency")
            if counts["plan_revisions"]:
                blockers.append("plan_revision_dependency")
            if counts["inventory_deltas"]:
                blockers.append("shared_delta_dependency")
            result = {
                "status": "blocked", "scan_id": scan_id, "scope_digest": config.scope_digest,
                "schema_version": SCHEMA_VERSION, "managed_revision": config.managed_revision,
                "inventory_status": row["status"], "job_state": job["state"] if job else None,
                "started_at": row["started_at"], "finished_at": row["finished_at"],
                "latest_finalized": latest is not None and latest["id"] == scan_id,
                "related_record_counts": counts, "blockers": blockers,
                "coverage": "known_schema_relationship_counts_only",
                "organization_history_included": False,
                "backups_included": False,
                "eligible_record_ids": [], "deletion_authorized": False,
                "source_deletion_authorized": False, "secure_erasure_verified": False,
                "source_bytes_read": False, "state_modified": False,
            }
            # Diagnostic binding only, never an approval or a deletion plan.
            digest = hashlib.sha256(json.dumps(result, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
            return {**result, "assessment_digest": digest, "approval_digest": None}
        except sqlite3.OperationalError as exc:
            if time.monotonic() > deadline:
                raise AuditError("retention_assessment_resource_limit") from exc
            raise
        finally:
            db.set_progress_handler(None, 0)
