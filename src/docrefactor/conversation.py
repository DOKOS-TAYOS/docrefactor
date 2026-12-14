"""Closed, model-free conversational extension outside native code identities."""
from __future__ import annotations

from .analytics import ask as ask_metadata
from .core import AuditError, Config
from .review_queue import MAX_FILES, query as review_queue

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
