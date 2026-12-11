"""Local model-free evaluation of a separately authored fictional holdout.

The caller supplies only bounded in-memory fictional text and closed fixture
choices. No external paths, network, model, persistence or product endpoint.
Digests bind the review protocol, not reviewer identity, chronology or truth.
"""
from __future__ import annotations

import hashlib
import json
import re
import tempfile
import time
import unicodedata
from pathlib import Path

from .classification_benchmark import CANDIDATE, Case, METHODS, RULES, _run_case, score
from .core import AuditError
from .semantic_evaluation import CATEGORIES

VERSION = 1
CANDIDATE_REPORT_VERSION = 2
CONTENT_REPORT_VERSION = 3
CONTENT_CANDIDATE = "content_lexical"
MAX_CASES = 64
SUPPORTERS = frozenset({
    "work/agenda.txt", "work/protocol.txt", "work/cost.csv", "work/revenue.csv",
    "ledger/cost.csv", "ledger/revenue.csv", "archive/agenda.txt", "archive/protocol.txt",
})
LINKS = frozenset({
    "agenda.txt", "protocol.txt", "cost.csv", "revenue.csv", "missing.txt",
    "../ledger/cost.csv", "../ledger/revenue.csv", "../archive/agenda.txt",
    "../archive/protocol.txt", "agenda.txt#section",
})
DENIED = "private/hidden.txt"

# Closed diagnostic vocabulary. Unexpected report values are aggregated,
# never echoed into a shareable result.
REASONS = frozenset({
    "partial_coverage", "mixed_categories", "insufficient_support",
    "reference_not_observed", "reference_unavailable", "reference_folder_conflict",
    "unanimous_folder_heuristic", "unanimous_reference_heuristic",
    "corroborated_folder_reference_heuristic",
    "content_mixed_signals", "content_insufficient_signals", "content_lexical_suggestion",
})


def _abstention_reasons(rows: list[dict], methods: tuple[str, ...] = tuple(METHODS)) -> dict[str, dict[str, int]]:
    counts = {method: {} for method in methods}
    for row in rows:
        for method in methods:
            result = row[method]
            if result["suggested_category"] is None:
                reason = result["reason"] if result["reason"] in REASONS else "other"
                counts[method][reason] = counts[method].get(reason, 0) + 1
    return counts


def _require(condition: bool, code: str) -> None:
    if not condition:
        raise AuditError(code)


def _digest(value: object) -> str:
    raw = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("ascii")).hexdigest()


def _choices(value: object, allowed: frozenset[str], maximum: int, *, unique: bool) -> bool:
    return (type(value) is list and len(value) <= maximum
            and all(type(item) is str and item in allowed for item in value)
            and (not unique or len(set(value)) == len(value)))


def freeze_cases(cases: list[dict]) -> dict:
    """Validate and bind a reviewer-authored packet; never infer its independence."""
    _require(type(cases) is list and 4 <= len(cases) <= MAX_CASES, "holdout_case_bound")
    keys, organizations, families, contents, locales = set(), set(), set(), set(), set()
    normalized = []
    fields = {"key", "organization", "family", "locale", "content", "supporters", "links", "restricted"}
    for row in cases:
        _require(type(row) is dict and set(row) == fields, "holdout_case_shape")
        for field, pattern, seen in (
            ("key", r"c[0-9]{3}", keys),
            ("organization", r"org-[0-9]{3}", organizations),
            ("family", r"family-[0-9]{3}", families),
        ):
            value = row[field]
            _require(type(value) is str and re.fullmatch(pattern, value) is not None
                     and value not in seen, "holdout_group_or_key_conflict")
            seen.add(value)
        locale, content = row["locale"], row["content"]
        _require(type(locale) is str and locale in {"en", "es"}, "holdout_locale_invalid")
        # No caller-supplied Markdown destinations or controls. All path
        # construction and references are from the fixed choices below.
        _require(type(content) is str and 0 < len(content) <= 2048 and content.isprintable()
                 and not any(ch in content for ch in "[]<>`\\")
                 and bool(content.strip()), "holdout_content_invalid")
        try:
            byte_count = len(content.encode("utf-8"))
        except UnicodeError as exc:
            raise AuditError("holdout_content_invalid") from exc
        _require(byte_count <= 2048, "holdout_content_invalid")
        key = " ".join(content.casefold().split())
        _require(key not in contents, "holdout_duplicate_content")
        contents.add(key)
        locales.add(locale)
        _require(_choices(row["supporters"], SUPPORTERS, 8, unique=True)
                 and (row["links"] is None or _choices(row["links"], LINKS, 8, unique=False))
                 and type(row["restricted"]) is bool, "holdout_fixture_choice_invalid")
        normalized.append({**row, "supporters": sorted(row["supporters"]),
                           "links": None if row["links"] is None else list(row["links"])})
    _require(locales == {"en", "es"}, "holdout_bilingual_required")
    manifest = {"version": VERSION, "profile": "fictional-semantic-holdout",
                "synthetic_only": True, "categories": CATEGORIES.copy(), "rules": list(RULES),
                "cases": sorted(normalized, key=lambda row: row["key"])}
    return {"manifest": manifest, "manifest_sha256": _digest(manifest)}


def _packet(packet: dict, expected_sha256: str) -> list[dict]:
    _require(type(packet) is dict and set(packet) == {"manifest", "manifest_sha256"}
             and type(packet["manifest"]) is dict and "cases" in packet["manifest"],
             "holdout_manifest_mismatch")
    canonical = freeze_cases(packet["manifest"]["cases"])
    _require(canonical == packet and packet["manifest_sha256"] == expected_sha256,
             "holdout_manifest_mismatch")
    return canonical["manifest"]["cases"]


def freeze_labels(packet: dict, manifest_sha256: str, labels: dict) -> dict:
    """Reviewer freezes exact labels separately, before any baseline run."""
    cases = _packet(packet, manifest_sha256)
    _require(type(labels) is dict and set(labels) == {case["key"] for case in cases}
             and all(label is None or (type(label) is str and label in CATEGORIES)
                     for label in labels.values()), "holdout_label_invalid")
    body = {"manifest_sha256": manifest_sha256, "labels": dict(labels)}
    return {"annotation": body, "annotation_sha256": _digest(body)}


# Version 3 is a fixed, author-defined lexical comparator for synthetic text.
# Each tuple member is one concept; inflections, synonyms, repetitions and
# translations of a concept contribute at most one vote. No fitting on holdouts.
_CONTENT_CONCEPTS = {
    "records": (
        frozenset("meeting meetings session sessions reunión reuniones sesión sesiones".split()),
        frozenset("committee committees council councils board boards assembly assemblies comité comités consejo consejos junta juntas asamblea asambleas".split()),
        frozenset("minutes acta actas".split()),
        frozenset("decision decisions resolution resolutions agreement agreements decisión decisiones resolución resoluciones acuerdo acuerdos".split()),
        frozenset("vote votes voting voted votación votaciones voto votos".split()),
        frozenset("approval approvals approved aprobación aprobaciones aprobado aprobada aprobó".split()),
        frozenset("attendance attendees asistencia asistentes".split()),
    ),
    "finance": (
        frozenset("budget budgets presupuesto presupuestos".split()),
        frozenset("invoice invoices factura facturas".split()),
        frozenset("payment payments paid pago pagos pagado pagada".split()),
        frozenset("revenue revenues income ingresos ingreso".split()),
        frozenset("expense expenses expenditure expenditures gasto gastos".split()),
        frozenset("accounting ledger ledgers contabilidad".split()),
        frozenset("balance balances saldo saldos".split()),
        frozenset("tax taxes impuesto impuestos".split()),
        frozenset("forecast forecasts previsión previsiones pronóstico pronósticos".split()),
    ),
}
_CONTENT_TOKEN = re.compile(r"[^\W\d_]+", re.UNICODE)


def _content_suggestion(content: str) -> dict:
    """Only invoked after the frozen fictional packet and coverage checks."""
    words = set(_CONTENT_TOKEN.findall(unicodedata.normalize("NFC", content).casefold()))
    counts = {category: sum(bool(words & concept) for concept in concepts)
              for category, concepts in _CONTENT_CONCEPTS.items()}
    active = [category for category, count in counts.items() if count]
    category = None
    if len(active) > 1:
        reason = "content_mixed_signals"
    elif len(active) == 1 and counts[active[0]] >= 2:
        category = active[0]
        reason = "content_lexical_suggestion"
    else:
        reason = "content_insufficient_signals"
    return {"suggested_category": category, "reason": reason, "status": "completed", "evaluated": True}


def run_baselines(packet: dict, manifest_sha256: str, *, include_candidate: bool = False,
                  include_content: bool = False) -> dict:
    """Run existing baselines and at most one evaluation-only candidate, without labels."""
    _require(type(include_candidate) is bool and type(include_content) is bool
             and not (include_candidate and include_content), "holdout_candidate_option_invalid")
    cases = _packet(packet, manifest_sha256)
    rows = []
    with tempfile.TemporaryDirectory(prefix="docrefactor-private-holdout-") as directory:
        for row in cases:
            supporters = tuple(row["supporters"]) + ((DENIED,) if row["restricted"] else ())
            case = Case(row["key"], row["locale"], None, row["content"], supporters,
                        None if row["links"] is None else tuple(row["links"]),
                        DENIED if row["restricted"] else None)
            start = time.perf_counter_ns()
            result = _run_case(Path(directory).resolve() / case.key, case,
                               include_candidate=include_candidate)
            if include_content:
                # The synthetic manifest is the only content representation.
                # Never call the lexical classifier for restricted or partial cases.
                if row["restricted"] or any(result[method]["status"] != "completed" for method in METHODS):
                    result[CONTENT_CANDIDATE] = {"suggested_category": None, "reason": "partial_coverage",
                                                 "status": "partial", "evaluated": False}
                else:
                    result[CONTENT_CANDIDATE] = _content_suggestion(row["content"])
            elapsed = time.perf_counter_ns() - start
            # Return only the bounded structured baseline output, never the
            # input text, references, local paths or annotation values.
            result.pop("truth")
            result["elapsed_ns"] = elapsed
            rows.append(result)
    version = CONTENT_REPORT_VERSION if include_content else CANDIDATE_REPORT_VERSION if include_candidate else VERSION
    body = {"version": version,
            "manifest_sha256": manifest_sha256, "rows": rows,
            "model_calls": 0, "execution_authorized": False,
            "source_fixture_bytes_and_directories_verified": True}
    return {"report": body, "report_sha256": _digest(body)}


def score_baselines(packet: dict, manifest_sha256: str, frozen_labels: dict, annotation_sha256: str,
                    frozen_report: dict, report_sha256: str) -> dict:
    """Join independently committed labels and observations; no new run or tuning."""
    cases = _packet(packet, manifest_sha256)
    _require(type(frozen_labels) is dict and set(frozen_labels) == {"annotation", "annotation_sha256"}
             and type(frozen_labels["annotation"]) is dict
             and "labels" in frozen_labels["annotation"], "holdout_annotation_mismatch")
    canonical = freeze_labels(packet, manifest_sha256, frozen_labels["annotation"]["labels"])
    _require(canonical == frozen_labels and canonical["annotation_sha256"] == annotation_sha256,
             "holdout_annotation_mismatch")
    _require(type(frozen_report) is dict and set(frozen_report) == {"report", "report_sha256"}
             and type(frozen_report["report"]) is dict, "holdout_report_mismatch")
    body = frozen_report["report"]
    _require(set(body) == {"version", "manifest_sha256", "rows", "model_calls",
                           "execution_authorized", "source_fixture_bytes_and_directories_verified"}
             and type(body["version"]) is int and body["version"] in {VERSION, CANDIDATE_REPORT_VERSION, CONTENT_REPORT_VERSION}
             and body["manifest_sha256"] == manifest_sha256
             and type(body["model_calls"]) is int and body["model_calls"] == 0
             and body["execution_authorized"] is False
             and body["source_fixture_bytes_and_directories_verified"] is True
             and type(body["rows"]) is list and len(body["rows"]) == len(cases),
             "holdout_report_mismatch")
    candidate = {CANDIDATE_REPORT_VERSION: CANDIDATE, CONTENT_REPORT_VERSION: CONTENT_CANDIDATE}.get(body["version"])
    methods = (*METHODS, candidate) if candidate is not None else tuple(METHODS)
    rows = []
    for case, row in zip(cases, body["rows"]):
        _require(type(row) is dict and set(row) == {"case", "locale", "restricted", "elapsed_ns", *methods}
                 and row["case"] == case["key"] and row["locale"] == case["locale"]
                 and row["restricted"] is case["restricted"]
                 and type(row["elapsed_ns"]) is int and row["elapsed_ns"] >= 0,
                 "holdout_report_mismatch")
        for method in methods:
            result = row[method]
            fields = {"suggested_category", "reason", "status"}
            if method == CONTENT_CANDIDATE:
                fields.add("evaluated")
            _require(type(result) is dict and set(result) == fields
                     and (result["suggested_category"] is None or
                          (type(result["suggested_category"]) is str and result["suggested_category"] in CATEGORIES))
                     and all(type(result[key]) is str and len(result[key]) <= 256 for key in ("reason", "status")),
                     "holdout_report_mismatch")
            _require(not case["restricted"] or result["suggested_category"] is None,
                     "holdout_restricted_suggestion")
            if method == CONTENT_CANDIDATE:
                permitted = not case["restricted"] and all(row[m]["status"] == "completed" for m in METHODS)
                _require(type(result["evaluated"]) is bool and result["evaluated"] is permitted,
                         "holdout_content_admission_mismatch")
                if permitted:
                    _require(result["status"] == "completed"
                             and ((result["suggested_category"] is not None
                                   and result["reason"] == "content_lexical_suggestion")
                                  or (result["suggested_category"] is None
                                      and result["reason"] in {"content_mixed_signals", "content_insufficient_signals"})),
                             "holdout_content_result_mismatch")
                else:
                    _require(result["status"] == "partial" and result["reason"] == "partial_coverage"
                             and result["suggested_category"] is None, "holdout_content_result_mismatch")
        rows.append({**row, "truth": canonical["annotation"]["labels"][case["key"]]})
    _require(_digest(body) == report_sha256 == frozen_report["report_sha256"], "holdout_report_mismatch")
    admitted = [row for row in rows if not row["restricted"]]
    metrics = {method: score(admitted, method) for method in methods}
    result = {
        "version": body["version"], "manifest_sha256": manifest_sha256, "annotation_sha256": annotation_sha256,
        "report_sha256": report_sha256, "synthetic_only": True,
        "independent_holdout_verified": False, "reviewer_identity_verified": False,
        "chronology_verified": False, "baseline_runner_verified_by_scorer": False,
        "model_calls": 0, "execution_authorized": False, "candidate_adopted": False,
        "metrics_all": {method: score(rows, method) for method in methods},
        "metrics_admissible": metrics,
        "by_locale_admissible": {
            locale: {method: score([row for row in admitted if row["locale"] == locale], method)
                     for method in methods} for locale in ("en", "es")},
        "restricted_cases": len(rows) - len(admitted),
        # Partition policy refusals from admissible classification limitations.
        # Report counts only; no document text, identifiers or raw reason values.
        "abstention_reasons_known_admissible": _abstention_reasons(
            [row for row in admitted if row["truth"] is not None], methods),
        "abstention_reasons_unknown_admissible": _abstention_reasons(
            [row for row in admitted if row["truth"] is None], methods),
        "abstention_reasons_restricted": _abstention_reasons(
            [row for row in rows if row["restricted"]], methods),
        "abstention_reasons_by_locale_known_admissible": {
            locale: _abstention_reasons([row for row in admitted
                                       if row["locale"] == locale and row["truth"] is not None], methods)
            for locale in ("en", "es")},
        # Incorrect suggestions require correction; abstentions require
        # manual classification. Neither quantity measures human time.
        "known_admissible_review_proxy": {
            method: {"incorrect_suggestions": metrics[method]["incorrect"],
                     "manual_classifications": metrics[method]["abstained"]}
            for method in methods},
        "reported_end_to_end_case_elapsed_ns": sum(row["elapsed_ns"] for row in rows),
        "human_review_time_measured": False, "peak_memory_measured": False,
    }
    if candidate is not None:
        known = [row for row in admitted if row["truth"] is not None]
        key = "candidate_paired_known_admissible" if candidate == CANDIDATE else "content_candidate_paired_known_admissible"
        result[key] = {
            baseline: {
                "correct_gains": sum(row[candidate]["suggested_category"] == row["truth"]
                                     and row[baseline]["suggested_category"] != row["truth"] for row in known),
                "correct_losses": sum(row[candidate]["suggested_category"] != row["truth"]
                                      and row[baseline]["suggested_category"] == row["truth"] for row in known),
                "new_incorrect_suggestions": sum(
                    row[candidate]["suggested_category"] not in (None, row["truth"])
                    and row[candidate]["suggested_category"] != row[baseline]["suggested_category"] for row in known),
            } for baseline in METHODS
        }
    if candidate == CONTENT_CANDIDATE:
        result["content_evaluated_cases"] = sum(row[CONTENT_CANDIDATE]["evaluated"] for row in rows)
    return result
