"""Bounded historical AI-collection assessment; never a retrieval or export grant."""
from __future__ import annotations

import hashlib
import json
import secrets
import uuid
from collections import Counter

from . import evidence
from .core import AuditError, Config
from .inventory import select_scan, source_id
from .storage import database

VERSION = 1
MAX_ITEMS = 128
PURPOSES = {
    "local_retrieval": ("ai",),
    "external_retrieval": ("ai", "cloud", "export"),
    "model_training": ("ai", "export", "cloud"),
}
BLOCKERS = (
    "effective_rights_unverified", "purpose_grant_unavailable",
    "live_revision_unverified", "sensitivity_coverage_unverified",
    "quality_and_rights_unverified",
)


def capabilities() -> dict:
    return {"historical_assessment": True, "purposes": sorted(PURPOSES),
            "max_selected_items": MAX_ITEMS, "collection_publication_enabled": False,
            "retrieval_enabled": False, "training_enabled": False,
            "manifest_export_enabled": False, "live_revalidation_enabled": False}


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                                     separators=(",", ":"), allow_nan=False).encode("ascii")).hexdigest()


def _uuid(value: object) -> bool:
    if type(value) is not str or len(value) != 36:
        return False
    try:
        return str(uuid.UUID(value)) == value
    except ValueError:
        return False


def preview(config: Config, items: list[str], *, purpose: str, expected_scope: str,
            scan_id: str, root_index: int = 0,
            expected_preview: str | None = None) -> dict:
    """Assess explicit IDs in one current scoped read snapshot.

    Counts only: no item identities, paths, hashes, review labels or source bytes
    are returned. The digest binds the historical evidence frontier, not a grant.
    Unknown or restricted evidence is never admitted, including for local use.
    """
    if type(purpose) is not str or purpose not in PURPOSES:
        raise AuditError("invalid_collection_purpose")
    if type(root_index) is not int or not 0 <= root_index < len(config.roots):
        raise AuditError("invalid_collection_root")
    if type(expected_scope) is not str or expected_scope != config.scope_digest:
        raise AuditError("stale_collection_scope")
    if (type(items) is not list or not 1 <= len(items) <= MAX_ITEMS
            or not all(_uuid(item) for item in items) or len(set(items)) != len(items)):
        raise AuditError("invalid_collection_selection")
    if type(scan_id) is not str or not 1 <= len(scan_id) <= 64:
        raise AuditError("invalid_collection_scan")
    if expected_preview is not None and (
        type(expected_preview) is not str or len(expected_preview) != 64
        or any(c not in "0123456789abcdef" for c in expected_preview)
    ):
        raise AuditError("invalid_collection_preview_digest")
    source = source_id(config.roots[root_index])
    counts: Counter[str] = Counter()
    frontier = []
    with database(config.state, create=False, config=config) as db:
        snapshot = select_scan(db, config)
        if scan_id != snapshot["id"]:
            raise AuditError("stale_collection_scan")
        for item in sorted(items):
            rows = db.execute(
                "SELECT relative_path,kind,size FROM entries "
                "WHERE scan_id=? AND source_id=? AND item_id=? LIMIT 2",
                (scan_id, source, item),
            ).fetchall()
            marker = {"item": item}
            if len(rows) != 1 or rows[0]["kind"] != "file":
                reason = "unavailable_or_restricted"
            else:
                row = rows[0]
                path, size = row["relative_path"], row["size"]
                if (not config.allows("read", root_index, path, directory=False, size=size)
                        or any(rule.operation in PURPOSES[purpose]
                               and rule.matches(root_index, path, directory=False, size=size)
                               for rule in config.policies)):
                    reason = "unavailable_or_restricted"
                else:
                    observation = evidence._latest(db, scan_id, source, item)
                    if observation is None:
                        reason = "no_derived_evidence"
                    else:
                        review = evidence._latest_review(db, observation["id"])
                        marker.update(evidence_id=observation["id"],
                                      evidence_digest=observation["digest"],
                                      review_id=review["review_id"] if review else None)
                        reason = ("reviewed_indeterminate_or_restricted" if review
                                  else "unclassified_evidence")
            counts[reason] += 1
            frontier.append({**marker, "reason": reason})
        digest = _digest({"version": VERSION, "purpose": purpose, "scope": expected_scope,
                          "source": source, "scan": scan_id, "status": snapshot["status"],
                          "managed_revision": config.managed_revision, "frontier": frontier})
        if expected_preview is not None and not secrets.compare_digest(digest, expected_preview):
            raise AuditError("stale_collection_preview")
        blockers = list(BLOCKERS)
        if snapshot["status"] != "completed":
            blockers.append("partial_inventory")
        if purpose != "local_retrieval":
            blockers.append("separate_export_approval_unavailable")
        return {"contract_version": VERSION, "purpose": purpose, "scope_digest": expected_scope,
                "scan_id": scan_id, "root_index": root_index, "inventory_status": snapshot["status"],
                "status": "blocked", "freshness": "historical_not_live_revalidated",
                "selected_count": len(items), "eligible_count": 0, "excluded_count": len(items),
                "exclusions": dict(sorted(counts.items())), "blockers": blockers,
                "assessment_digest": digest, "historical_match": expected_preview is not None,
                "collection_persisted": False, "retrieval_authorized": False,
                "training_authorized": False, "manifest_export_authorized": False,
                "egress_authorized": False, "source_content_read": False, "source_writes": False}
