"""Bounded local review queue over the latest historical inventory.

Never opens source documents, infers labels, or grants clearance.
"""
from __future__ import annotations

import json
from pathlib import PurePosixPath

from .core import AuditError, Config
from .extraction import ADAPTERS
from .extraction_batch import _admission_reason
from .evidence import LABELS, TAG_CODES, TAG_STATES, _latest, _latest_review, _latest_scan, _review_data
from .inventory import select_scan, source_id
from .query import _validate_relative
from .storage import database

MAX_FILES = 10_000
MAX_RESULTS = 100
FILTERS = frozenset({"all", "not_observed", "extraction_candidate", "partial_observation",
                     "awaiting_review", *LABELS})
GAP_CODES = frozenset({"ocr_images", "annotations_forms", "attachments", "actions_links",
                       "hidden_layers_metadata", "images_ocr", "unselected_parts",
                       "relationships_unresolved", "format_semantics_hidden_content"})


def _recorded_gaps(payload: dict[str, object]) -> tuple[str, ...] | None:
    """Only expose recognized, explicit historical gap codes, never raw values."""
    gaps = payload.get("coverage_gaps")
    if (not isinstance(gaps, list) or not gaps or len(gaps) > len(GAP_CODES)
            or any(type(code) is not str or code not in GAP_CODES for code in gaps)
            or len(set(gaps)) != len(gaps)):
        return None
    return tuple(gaps)


def _allowed(config: Config, root_index: int, path: str, *, directory: bool,
             size: int | None = None) -> bool:
    return config.allows("read", root_index, path, directory=directory, size=size) and not any(
        rule.operation == "ai" and rule.matches(root_index, path, directory=directory, size=size)
        for rule in config.policies
    )


def query(config: Config, *, root_index: int = 0, scan_id: str | None = None,
          parent: str = ".", filter_by: str = "all", tag: str | None = None,
          tag_state: str | None = None,
          file_limit: int = MAX_FILES, limit: int = MAX_RESULTS) -> dict[str, object]:
    """Return bounded historical paths and exact latest review status only."""
    if (type(root_index) is not int or not 0 <= root_index < len(config.roots)
            or type(filter_by) is not str or filter_by not in FILTERS
            or (tag is not None and (type(tag) is not str or tag not in TAG_CODES))
            or (tag_state is not None and (tag is None or type(tag_state) is not str
                                           or tag_state not in TAG_STATES))
            or type(file_limit) is not int or not 1 <= file_limit <= MAX_FILES
            or type(limit) is not int or not 1 <= limit <= MAX_RESULTS):
        raise AuditError("invalid_review_queue_request")
    if type(parent) is not str or not parent:
        raise AuditError("invalid_relative_path")
    _validate_relative(parent)
    if parent != "." and any(part in {"", "."} for part in parent.split("/")):
        raise AuditError("invalid_relative_path")
    source = source_id(config.roots[root_index])
    counts = dict.fromkeys(("read_or_ai_denied", "not_observed", "awaiting_review",
                            "S2", "S3", "S4"), 0)
    items: list[dict[str, object]] = []
    tag_counts = {code: dict.fromkeys(sorted(TAG_STATES), 0) for code in sorted(TAG_CODES)}
    tagged_documents = 0
    matched = partial_content = 0
    unobserved = {"candidate": 0, "blocked": 0, "previously_rejected": 0}
    blocked_by_reason: dict[str, int] = {}
    by_format: dict[str, dict[str, int]] = {}
    gap_counts: dict[str, int] = {}
    partial_without_gap_details = 0
    with database(config.state, create=False, config=config) as db:
        current = _latest_scan(db, config, scan_id)
        snapshot = select_scan(db, config, current)
        # The retained batch ledger is bounded. Use only its opaque item IDs
        # in this scope/scan/root, never historical rejection data from another.
        previously_rejected = {row["item_id"] for row in db.execute(
            "SELECT DISTINCT i.item_id FROM extraction_batch_items i "
            "JOIN extraction_batches b ON b.id=i.batch_id "
            "WHERE b.scope_digest=? AND b.scan_id=? AND b.root_index=? AND i.status='rejected'",
            (config.scope_digest, current, root_index),
        )}
        columns = (
            "SELECT item_id,relative_path,size,kind,nlink,inode FROM entries WHERE scan_id=? AND source_id=? "
            "AND kind='file'"
        )
        bounds: tuple[str, ...] = ()
        if parent != ".":
            # Unknown and restricted directories have the same refusal.
            if not _allowed(config, root_index, parent, directory=True):
                raise AuditError("unknown_review_queue_directory")
            directory = db.execute(
                "SELECT 1 FROM entries WHERE scan_id=? AND source_id=? "
                "AND relative_path=? AND kind='directory'", (current, source, parent),
            ).fetchone()
            if directory is None:
                raise AuditError("unknown_review_queue_directory")
            # Literal indexed range, never a wildcard expression.
            columns += " AND relative_path>=? AND relative_path<?"
            bounds = (parent + "/", parent + "0")
        rows = db.execute(
            columns + " ORDER BY relative_path LIMIT ?",
            (current, source, *bounds, file_limit + 1),
        ).fetchall()
        for row in rows[:file_limit]:
            path = row["relative_path"]
            if not _allowed(config, root_index, path, directory=False, size=row["size"]):
                counts["read_or_ai_denied"] += 1
                continue
            observed = _latest(db, current, source, row["item_id"])
            observation_status = None
            tags: dict[str, str] = {}
            review_id = evidence_id = None
            state = "not_observed"
            if observed is not None:
                evidence_id = observed["id"]
                try:
                    payload = json.loads(observed["payload_json"])
                    observation_status = payload["status"]
                    if observation_status not in ("completed", "partial"):
                        raise ValueError
                    latest = _latest_review(db, evidence_id)
                    state = "awaiting_review"
                    if latest is not None:
                        data = _review_data(latest)
                        state = data["label"]
                        if state not in LABELS:
                            raise ValueError
                        tags = data["tags"]
                        review_id = data["review_id"]
                except (KeyError, TypeError, ValueError) as exc:
                    raise AuditError("invalid_review_queue_evidence") from exc
                partial_content += int(observation_status == "partial")
                if observation_status == "partial":
                    gaps = _recorded_gaps(payload)
                    if gaps is None:
                        partial_without_gap_details += 1
                    else:
                        for gap in gaps:
                            gap_counts[gap] = gap_counts.get(gap, 0) + 1
            # Fixed format buckets, after the existing read/AI-denial gate.
            adapter = ADAPTERS.get(PurePosixPath(path).suffix.casefold(), "other")
            group = by_format.setdefault(adapter, {"not_observed": 0, "completed": 0, "partial": 0})
            group[observation_status or "not_observed"] += 1
            counts[state] += 1
            readiness = None
            if state == "not_observed":
                reason = _admission_reason(config, root_index, row)
                eligible = reason is None
                prior = eligible and row["item_id"] in previously_rejected
                category = "previously_rejected" if prior else "candidate" if eligible else "blocked"
                unobserved[category] += 1
                if reason is not None:
                    blocked_by_reason[reason] = blocked_by_reason.get(reason, 0) + 1
                readiness = {"candidate": eligible, "previously_rejected": prior,
                             "reason": reason, "approved_bytes": row["size"] if eligible else 0}
            # Aggregate permitted latest human findings before result filters and caps.
            tagged_documents += int(bool(tags))
            for code, finding in tags.items():
                tag_counts[code][finding] += 1
            if filter_by == "extraction_candidate":
                if readiness is None or not readiness["candidate"] or readiness["previously_rejected"]:
                    continue
            elif filter_by == "partial_observation":
                if observation_status != "partial":
                    continue
            elif filter_by != "all" and state != filter_by:
                continue
            if tag is not None and (tag not in tags or
                                    (tag_state is not None and tags[tag] != tag_state)):
                continue
            matched += 1
            if len(items) < limit:
                items.append({
                    "item_id": row["item_id"], "relative_path": path,
                    "review_state": state, "observation_status": observation_status,
                    "evidence_id": evidence_id, "review_id": review_id, "tags": tags,
                    "extraction_readiness": readiness,
                })
        return {
            "status": "partial", "scope_digest": config.scope_digest,
            "scan_id": current, "root_index": root_index, "parent": parent,
            "inventory_status": snapshot["status"], "filter": filter_by,
            "tag": tag, "tag_state": tag_state, "counts": counts,
            "unobserved_extraction": {**unobserved, "blocked_by_reason": blocked_by_reason},
            "coverage_summary": {
                "scope": "examined_permitted_files_before_result_filters",
                "by_format": dict(sorted(by_format.items())),
                "recorded_gap_counts": dict(sorted(gap_counts.items())),
                "partial_without_gap_details": partial_without_gap_details,
            },
            "tag_summary": {
                "scope": "examined_permitted_files_before_result_filters",
                "reviewed_documents": sum(counts[label] for label in LABELS),
                "documents_with_positive_tags": tagged_documents,
                "counts": tag_counts,
            },
            "examined_files": min(len(rows), file_limit), "file_limit": file_limit,
            "examined_all_observed_files": len(rows) <= file_limit,
            "matched_in_examined": matched, "result_limit": limit,
            "result_limit_reached": matched > len(items), "items": items,
            "partial_content_observations": partial_content,
            "coverage": "latest_historical_observations_only",
            "unlisted_tag_state": "unknown", "clearance_verified": False,
            "source_contents_read": False, "state_modified": False,
            "egress_authorized": False, "eligible_for_removal": False,
        }
