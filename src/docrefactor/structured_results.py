"""Finite literal presentations of trusted, scoped model-free query results.

No caller-supplied chart specification, Markdown, URL, graph or code is
executed. Presentation never performs a second retrieval or grants authority.
"""
from __future__ import annotations

import json

from .analytics import INTENTS, MAX_RESULTS, MAX_ROWS
from .conversation import EXPLANATION_FIELDS, EXPLANATION_INTENT, REVIEW_INTENT, REVIEW_METRICS, ask
from .core import AuditError, Config
from .organization import MAX_KEYS

VERSION = 1
FORMATS = ("table", "chart", "graph", "markdown")
MAX_CELL_CHARS = 4096
MAX_PRESENTATION_BYTES = 512 * 1024
CHART_INTENTS = ("summary", "extensions", "folders", "patterns")


class _PresentationLimit(Exception):
    pass


def _text(value: object) -> str:
    if type(value) is not str:
        raise AuditError("invalid_structured_evidence")
    if len(value) > MAX_CELL_CHARS:
        raise _PresentationLimit
    return value


def _integer(value: object, maximum: int | None = None) -> int:
    if type(value) is not int or value < 0:
        raise AuditError("invalid_structured_evidence")
    if maximum is not None and value > maximum:
        raise _PresentationLimit
    return value


def _count(value: object) -> int:
    return _integer(value, MAX_ROWS)


def _bytes(value: object) -> str:
    # Preserve exact integer bytes for clients with IEEE-754 numbers.
    return str(_integer(value))


def _items(answer: dict, key: str, limit: int) -> list:
    rows = answer[key]
    if type(rows) is not list:
        raise AuditError("invalid_structured_evidence")
    if len(rows) > limit:
        raise _PresentationLimit
    return rows


def _table(answer: dict) -> dict:
    intent = answer["intent"]
    if intent == "summary":
        columns = ["metric", "value"]
        rows = [["files", str(_count(answer["counts"].get("file", 0)))],
                ["directories", str(_count(answer["counts"].get("directory", 0)))],
                ["logical_bytes", _bytes(answer["logical_bytes"])]]
    elif intent == REVIEW_INTENT:
        columns = ["metric", "value"]
        rows = [[key, str(_count(answer["review_counts"][key]))] for key in REVIEW_METRICS]
    elif intent == EXPLANATION_INTENT:
        columns = ["metric", "value"]
        rows = [[key, None if answer["explanation"][key] is None else _text(answer["explanation"][key])]
                for key in EXPLANATION_FIELDS]
    elif intent == "context":
        columns = ["entry_key", "category", "statement", "provenance"]
        rows = [[_text(item[key]) for key in columns]
                for item in _items(answer, "entries", MAX_KEYS)]
    elif intent in {"classification_suggestions", "reference_classification_suggestions"}:
        columns = ["relative_path", "suggested_category", "supporting_families", "reason"]
        rows = [[_text(item["relative_path"]),
                 None if item["suggested_category"] is None else _text(item["suggested_category"]),
                 str(_count(item["supporting_families"])), _text(item["reason"])]
                for item in _items(answer, "items", MAX_RESULTS)]
    elif intent in ("search", "largest", "file_extension", "file_category"):
        columns = ["relative_path", "kind", "size_bytes"]
        rows = [[_text(item["relative_path"]), _text(item["kind"]),
                 None if item["size"] is None else _bytes(item["size"])]
                for item in _items(answer, "items", MAX_RESULTS)]
    elif intent == "folders":
        columns = ["folder", "count", "bytes"]
        rows = [[_text(item["folder"]), str(_count(item["count"])), _bytes(item["bytes"])]
                for item in _items(answer, "items", MAX_RESULTS)]
    else:
        label = "extension" if intent == "extensions" else "pattern"
        columns = [label, "count"]
        rows = [[_text(item[label]), str(_count(item["count"]))]
                for item in _items(answer, "items", MAX_RESULTS)]
    return {"kind": "table", "columns": columns, "rows": rows, "cell_encoding": "literal_text_or_null"}


def _points(answer: dict) -> list[dict]:
    intent = answer["intent"]
    if intent == "summary":
        return [{"label": label, "value": _count(answer["counts"].get(kind, 0))}
                for kind, label in (("file", "files"), ("directory", "directories"))]
    key = {"extensions": "extension", "folders": "folder", "patterns": "pattern"}[intent]
    return [{"label": _text(item[key]), "value": _count(item["count"])}
            for item in _items(answer, "items", MAX_RESULTS)]


def _graph(answer: dict) -> dict:
    points = _points(answer)
    nodes = [{"id": "root", "kind": "selected_source", "label": "selected_source", "count": None}]
    edges = []
    for index, point in enumerate(points):
        node_id = "bucket_" + str(index)
        nodes.append({"id": node_id, "kind": "top_level_bucket",
                      "label": point["label"], "count": point["value"]})
        edges.append({"source": "root", "target": node_id, "kind": "observed_grouping"})
    return {"kind": "graph", "semantics": "top_level_file_grouping_only",
            "nodes": nodes, "edges": edges, "dependency_graph": False,
            "placement_plan": False}


def _markdown(answer: dict) -> dict:
    # Only fixed prose and verified decimal integers. Never interpolate a
    # filename, path, note, question, link or arbitrary Markdown string.
    files = _count(answer["counts"].get("file", 0))
    directories = _count(answer["counts"].get("directory", 0))
    logical_bytes = _bytes(answer["logical_bytes"])
    examined, omitted = _count(answer["examined"]), _count(answer["omitted"])
    coverage = "Partial" if answer["status"] == "partial" else "Completed metadata query"
    text = ("## Historical permitted metadata\n\n"
            f"- Files: {files}\n- Directories: {directories}\n"
            f"- Logical bytes: {logical_bytes}\n- Rows examined: {examined}\n"
            f"- Rows omitted: {omitted}\n\n{coverage}. "
            "Not proof of live access, complete coverage or authorization.")
    return {"kind": "markdown", "template": "historical_summary_v1", "text": text,
            "language": "en", "arbitrary_markup": False}


def _build(answer: dict, format_name: str) -> dict:
    if type(format_name) is not str or format_name not in FORMATS:
        raise AuditError("unsupported_structured_format")
    if type(answer) is not dict or answer.get("intent") not in (*INTENTS, REVIEW_INTENT, EXPLANATION_INTENT):
        raise AuditError("invalid_structured_evidence")
    intent = answer["intent"]
    context_only = intent == "context"
    result = {
        "presentation_version": VERSION, "requested_format": format_name,
        "intent": intent, "scope_digest": answer["scope_digest"],
        "root_index": answer["root_index"], "scan_id": answer["scan_id"],
        "inventory_status": answer["inventory_status"], "status": answer["status"],
        "coverage": answer["coverage"], "freshness": answer["freshness"],
        "context_only": context_only, "examined": answer.get("examined"),
        "omitted": answer.get("omitted"), "row_limit_hit": answer.get("row_limit_hit", False),
        "results_truncated": answer.get("results_truncated", False),
        "model_calls": 0, "source_content_read": False, "source_writes": False,
        "egress_authorized": False, "effective_acl_evaluated": False,
        "placement_authorized": False, "effective_policy": False,
        "presentation_status": "abstained", "reason": "unsupported_intent_format",
        "presentation": None,
    }
    if intent in (REVIEW_INTENT, EXPLANATION_INTENT):
        result.update(clearance_verified=False, state_modified=False)
    try:
        if intent in {"file_extension", "file_category", "classification_suggestions", "reference_classification_suggestions"}:
            result["matched"] = _count(answer["matched"])
        if intent == "file_category":
            result.update(taxonomy_revision_id=_text(answer["taxonomy_revision_id"]),
                          category=_text(answer["category"]), taxonomy_inferred=False)
        if intent in {"classification_suggestions", "reference_classification_suggestions"}:
            result.update(taxonomy_revision_id=_text(answer["taxonomy_revision_id"]),
                          suggestion_method=_text(answer["suggestion_method"]),
                          taxonomy_inferred=False, suggestions_approved=False)
        if format_name == "table":
            presentation = _table(answer)
        elif format_name == "chart" and intent in CHART_INTENTS:
            presentation = {"kind": "bar_chart", "unit": "entries" if intent == "summary" else "files",
                            "points": _points(answer), "overlapping": intent == "patterns",
                            "exhaustive": False}
        elif format_name == "graph" and intent == "folders":
            presentation = _graph(answer)
        elif format_name == "markdown" and intent == "summary":
            presentation = _markdown(answer)
        else:
            return result
        proposed = {**result, "presentation_status": "renderable", "reason": None,
                    "presentation": presentation}
        # Bound actual serialized result, including escaped text; never cut
        # individual labels or silently fabricate a smaller complete view.
        if len(json.dumps(proposed, ensure_ascii=True, allow_nan=False,
                          separators=(",", ":")).encode("ascii")) > MAX_PRESENTATION_BYTES:
            raise _PresentationLimit
        return proposed
    except _PresentationLimit:
        return {**result, "reason": "presentation_limit"}


def _exact(expected: object, supplied: object) -> bool:
    # Walk only the bounded expected shape; reject extra keys, wrong scalar
    # types (including bool-as-int) and additional list elements.
    if type(expected) is not type(supplied):
        return False
    if type(expected) is dict:
        return (len(expected) == len(supplied)
                and all(key in supplied and _exact(value, supplied[key])
                        for key, value in expected.items()))
    if type(expected) is list:
        return (len(expected) == len(supplied)
                and all(_exact(left, right) for left, right in zip(expected, supplied)))
    return expected == supplied


def validate_presentation(answer: dict, format_name: str, candidate: object) -> None:
    """Check exact derivation against a trusted in-memory answer, not caller evidence.

    This validates shape, values, evidence bindings and false authority flags.
    It is not authentication, fresh retrieval or a model-output admission gate.
    """
    if not _exact(_build(answer, format_name), candidate):
        raise AuditError("invalid_structured_presentation")


def ask_structured(config: Config, question: str, *, format_name: str,
                   root_index: int = 0, scan_id: str | None = None) -> dict:
    if type(format_name) is not str or format_name not in FORMATS:
        raise AuditError("unsupported_structured_format")
    # Use the same read/AI-deny filtered scoped snapshot as existing analytics.
    answer = ask(config, question, root_index=root_index, scan_id=scan_id)
    candidate = _build(answer, format_name)
    validate_presentation(answer, format_name, candidate)
    return candidate
