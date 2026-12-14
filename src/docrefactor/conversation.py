"""Closed, model-free conversational extension outside native code identities."""
from __future__ import annotations

import hashlib
import json

from .analytics import ask as ask_metadata
from .core import AuditError, Config
from .evidence import LABELS, _canonical, _latest, _latest_review, _latest_scan, _review_data
from .inventory import select_scan, source_id
from .query import _validate_relative
from .review_queue import MAX_FILES, _allowed, _recorded_gaps, query as review_queue
from .storage import database

EXPLANATION_INTENT = "evidence_explanation"
EXPLANATION_FIELDS = ("relative_path", "item_id", "evidence_id", "evidence_digest",
                      "observation_status", "review_id", "review_state", "coverage_gaps")
_EXPLANATION_PREFIXES = ("explain evidence: ", "explicar evidencia: ")

REVIEW_INTENT = "review_coverage"
REVIEW_METRICS = (
    "permitted_files", "not_observed", "completed_observations",
    "partial_observations", "awaiting_review", "reviewed_documents",
)
_REVIEW_QUESTIONS = frozenset({
    "review coverage", "cobertura documental",
    "what document coverage is recorded", "qué cobertura documental está registrada",
})


def ask(config: Config, question: str, *, root_index: int = 0,
        scan_id: str | None = None) -> dict[str, object]:
    """Route one exact question; legacy grammar and authority remain unchanged."""
    if (isinstance(question, str) and 1 <= len(question) <= 300
            and not any(ord(c) < 32 for c in question)):
        alias = " ".join(question.strip().casefold().removeprefix("¿").removesuffix("?").split())
        if alias in _REVIEW_QUESTIONS:
            return _review_coverage(config, root_index=root_index, scan_id=scan_id)
        for prefix in _EXPLANATION_PREFIXES:
            if question[:len(prefix)].lower() == prefix:
                return _explain(config, question[len(prefix):], root_index=root_index, scan_id=scan_id)
    return ask_metadata(config, question, root_index=root_index, scan_id=scan_id)


def _review_coverage(config: Config, *, root_index: int, scan_id: str | None) -> dict[str, object]:
    # Reuse the current-scope read/AI-deny filtered historical review transaction.
    # The single internally returned item is discarded; only aggregate counts
    # computed before the item result cap are projected into conversation.
    queue = review_queue(config, root_index=root_index, scan_id=scan_id,
                         file_limit=MAX_FILES, limit=1)
    counts = queue["counts"]
    formats = queue["coverage_summary"]["by_format"]
    values = {
        "permitted_files": queue["examined_files"] - counts["read_or_ai_denied"],
        "not_observed": counts["not_observed"],
        "completed_observations": sum(group["completed"] for group in formats.values()),
        "partial_observations": sum(group["partial"] for group in formats.values()),
        "awaiting_review": counts["awaiting_review"],
        "reviewed_documents": queue["tag_summary"]["reviewed_documents"],
    }
    if (any(type(value) is not int or value < 0 or value > MAX_FILES for value in values.values())
            or values["not_observed"] + values["completed_observations"]
            + values["partial_observations"] != values["permitted_files"]
            or values["awaiting_review"] + values["reviewed_documents"]
            != values["completed_observations"] + values["partial_observations"]):
        raise AuditError("invalid_review_coverage_accounting")
    return {
        "intent": REVIEW_INTENT, "scan_id": queue["scan_id"],
        "scope_digest": queue["scope_digest"], "root_index": queue["root_index"],
        "inventory_status": queue["inventory_status"],
        "status": "partial", "freshness": "historical_inventory",
        "coverage": "latest_historical_observations_only",
        "examined": queue["examined_files"], "omitted": counts["read_or_ai_denied"],
        "row_limit_hit": not queue["examined_all_observed_files"],
        "results_truncated": False, "review_counts": values,
        "model_calls": 0, "source_content_read": False, "source_writes": False,
        "state_modified": False, "egress_authorized": False,
        "effective_acl_evaluated": False, "clearance_verified": False,
        "answer_language": "structured",
    }



def _explain(config: Config, path: str, *, root_index: int, scan_id: str | None) -> dict[str, object]:
    """Project one exact historical file revision; never reopen source content."""
    if type(root_index) is not int or not 0 <= root_index < len(config.roots):
        raise AuditError("invalid_analytics_root")
    _validate_relative(path)
    if not path or any(part in {"", "."} for part in path.split("/")):
        raise AuditError("invalid_relative_path")
    source = source_id(config.roots[root_index])
    with database(config.state, create=False, config=config) as db:
        current = _latest_scan(db, config, scan_id)
        snapshot = select_scan(db, config, current)
        entry = db.execute(
            "SELECT * FROM entries WHERE scan_id=? AND source_id=? AND relative_path=? AND kind='file'",
            (current, source, path),
        ).fetchone()
        if entry is None or not _allowed(config, root_index, path, directory=False, size=entry["size"]):
            raise AuditError("unknown_explanation_document")
        item = entry["item_id"]
        fields = dict.fromkeys(EXPLANATION_FIELDS)
        fields.update(relative_path=path, item_id=item, observation_status="not_observed",
                      review_state="not_observed")
        evidence = _latest(db, current, source, item)
        if evidence is not None:
            try:
                payload = json.loads(evidence["payload_json"])
                revision = {key: entry[key] for key in
                            ("device", "inode", "size", "mtime_ns", "mode", "nlink")}
                if (payload["scope_digest"] != config.scope_digest or payload["scan_id"] != current
                        or payload["root_index"] != root_index or payload["item_id"] != item
                        or payload["metadata_revision"] != revision
                        or payload["status"] not in ("completed", "partial")
                        or hashlib.sha256(_canonical(payload).encode()).hexdigest() != evidence["digest"]):
                    raise ValueError
                gaps = _recorded_gaps(payload) if payload["status"] == "partial" else None
                fields.update(evidence_id=str(evidence["id"]), evidence_digest=evidence["digest"],
                              observation_status=payload["status"], review_state="awaiting_review",
                              coverage_gaps=(", ".join(gaps) if gaps else "unknown")
                              if payload["status"] == "partial" else None)
                review = _latest_review(db, evidence["id"])
                if review is not None:
                    data = _review_data(review)
                    if data["label"] not in LABELS:
                        raise ValueError
                    fields.update(review_id=str(data["review_id"]), review_state=data["label"])
            except (KeyError, TypeError, ValueError, AuditError) as exc:
                raise AuditError("invalid_explanation_evidence") from exc
        return {
            "intent": EXPLANATION_INTENT, "scan_id": current, "scope_digest": config.scope_digest,
            "root_index": root_index, "inventory_status": snapshot["status"],
            "status": "partial", "freshness": "historical_inventory",
            "coverage": "latest_historical_observations_only", "examined": 1, "omitted": 0,
            "row_limit_hit": False, "results_truncated": False, "explanation": fields,
            "model_calls": 0, "source_content_read": False, "source_writes": False,
            "state_modified": False, "egress_authorized": False,
            "effective_acl_evaluated": False, "clearance_verified": False,
            "answer_language": "structured",
        }
