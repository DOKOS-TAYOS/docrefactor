"""Finite model-free conversational tools over scoped metadata only."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections import Counter
from contextlib import nullcontext
from pathlib import PurePosixPath

from .core import AuditError, Config
from .inventory import select_scan, source_id
from .organization import current_entries
from .storage import database
from .versions import name_key

MAX_ROWS = 25_000
MAX_RESULTS = 20
INTENTS = ("summary", "extensions", "largest", "search", "context", "folders", "patterns", "file_extension", "file_category", "classification_suggestions", "reference_classification_suggestions")
TAXONOMY_VERSION = 1
MAX_TAXONOMY_RULES = 16
EXTENSION = re.compile(r"(?:\.[a-z0-9]{1,12}|none)", re.ASCII)
CATEGORY = re.compile(r"[a-z][a-z0-9_-]{0,31}", re.ASCII)


def parse_question(question: str) -> tuple[str, str | None]:
    if (not isinstance(question, str) or not 1 <= len(question) <= 300
            or any(ord(c) < 32 for c in question)):
        raise AuditError("invalid_analytics_question")
    value = question.strip()
    normalized = value.casefold()
    aliases = {
        "summary": "summary", "resumen": "summary",
        "extensions": "extensions", "extensiones": "extensions",
        "largest files": "largest", "archivos más grandes": "largest",
        "context": "context", "contexto": "context",
        "folders": "folders", "carpetas": "folders",
        "naming patterns": "patterns", "patrones de nombres": "patterns",
        "how many files are there": "summary", "cuántos archivos hay": "summary",
        "what file types are there": "extensions", "qué tipos de archivo hay": "extensions",
        "which files are largest": "largest", "cuáles son los archivos más grandes": "largest",
        "show organization context": "context", "mostrar contexto empresarial": "context",
        "how are files distributed by folder": "folders", "cómo se distribuyen los archivos por carpeta": "folders",
        "show naming patterns": "patterns", "mostrar patrones de nombres": "patterns",
    }
    # Only the closed alias lookup normalizes question punctuation/spacing.
    # Literal search arguments retain the existing semantics.
    alias = " ".join(normalized.removeprefix("¿").removesuffix("?").split())
    if alias in aliases:
        return aliases[alias], None
    if alias in {"reference classification suggestions", "sugerencias por referencias"}:
        return "reference_classification_suggestions", None
    if alias in {"classification suggestions", "sugerencias de clasificación"}:
        return "classification_suggestions", None
    if alias in {"unclassified files", "archivos sin clasificar"}:
        return "file_category", "unclassified"
    for prefix in ("files in category: ", "archivos de categoría: "):
        if normalized.startswith(prefix):
            category = normalized[len(prefix):].strip()
            if CATEGORY.fullmatch(category) is None:
                raise AuditError("unsupported_question_use_listed_commands")
            return "file_category", category
    for prefix in ("files with extension: ", "archivos con extensión: "):
        if normalized.startswith(prefix):
            extension = normalized[len(prefix):].strip()
            if EXTENSION.fullmatch(extension) is None:
                raise AuditError("unsupported_question_use_listed_commands")
            return "file_extension", extension
    for prefix in ("search: ", "buscar: "):
        if normalized.startswith(prefix) and value[len(prefix):].strip():
            return "search", value[len(prefix):].strip()
    raise AuditError("unsupported_question_use_listed_commands")


def ask(config: Config, question: str, *, root_index: int = 0,
        scan_id: str | None = None) -> dict[str, object]:
    if type(root_index) is not int or not 0 <= root_index < len(config.roots):
        raise AuditError("invalid_analytics_root")
    intent, term = parse_question(question)
    return _query(config, intent, term, root_index=root_index, scan_id=scan_id)


def _taxonomy_rules(rules: list[str]) -> dict[str, str]:
    if type(rules) is not list or not 1 <= len(rules) <= MAX_TAXONOMY_RULES:
        raise AuditError("invalid_taxonomy_rules")
    mapping: dict[str, str] = {}
    for rule in rules:
        if type(rule) is not str or len(rule) > 46:
            raise AuditError("invalid_taxonomy_rules")
        extension, separator, category = rule.partition("=")
        if (not separator or EXTENSION.fullmatch(extension) is None
                or CATEGORY.fullmatch(category) is None
                or category == "unclassified" or extension in mapping):
            raise AuditError("invalid_taxonomy_rules")
        mapping[extension] = category
    return dict(sorted(mapping.items()))


def taxonomy_preview(config: Config, rules: list[str], *, root_index: int = 0,
                     scan_id: str | None = None) -> dict[str, object]:
    """Evaluate explicit extension-to-category rules, never infer a taxonomy."""
    return _taxonomy_preview(config, _taxonomy_rules(rules),
                             root_index=root_index, scan_id=scan_id)


def _taxonomy_preview(config: Config, mapping: dict[str, str], *,
                      root_index: int, scan_id: str | None,
                      connection: sqlite3.Connection | None = None) -> dict[str, object]:
    result = _query(config, "taxonomy", None, root_index=root_index,
                    scan_id=scan_id, taxonomy=mapping, connection=connection)
    result.update(taxonomy_version=TAXONOMY_VERSION, rules=mapping,
                  taxonomy_inferred=False, taxonomy_persisted=False,
                  report_confirmed=False, placement_authorized=False,
                  context_used=False)
    canonical = json.dumps(result, sort_keys=True, ensure_ascii=True,
                           separators=(",", ":"), allow_nan=False).encode("ascii")
    result["preview_digest"] = hashlib.sha256(canonical).hexdigest()
    return result


def taxonomy_confirm(config: Config, rules: list[str], expected_digest: str, *,
                     root_index: int = 0, scan_id: str | None = None,
                     confirmed: bool = False) -> dict[str, object]:
    """Acknowledge this exact read-only report; no grant or saved approval."""
    if confirmed is not True:
        raise AuditError("explicit_taxonomy_confirmation_required")
    if type(expected_digest) is not str or re.fullmatch(r"[0-9a-f]{64}", expected_digest) is None:
        raise AuditError("stale_taxonomy_preview")
    result = taxonomy_preview(config, rules, root_index=root_index, scan_id=scan_id)
    if result["preview_digest"] != expected_digest:
        raise AuditError("stale_taxonomy_preview")
    result["report_confirmed"] = True
    return result


def _naming_violations(path: str, patterns: list[str]) -> list[str]:
    """Evaluate literal filename features, never construct a replacement."""
    name = PurePosixPath(path)
    filename = name.name
    violations = {
        "lowercase_ascii": not filename.isascii() or filename != filename.lower(),
        "no_whitespace": any(character.isspace() for character in filename),
        "no_leading_dot": filename.startswith("."),
        "underscore_separator": "-" in name.stem,
        "hyphen_separator": "_" in name.stem,
    }
    return [pattern for pattern in patterns if violations[pattern]]


def _reference_suggestion(
    db: sqlite3.Connection, config: Config, root_index: int, scan_id: str,
    source: str, item_id: str, targets: dict[str, tuple[str, str]],
    folder_categories: set[str], *, folder_families: set[str] | None = None,
) -> tuple[str | None, int, str]:
    """Use only the latest bounded historical observation, never source bytes."""
    row = db.execute(
        "SELECT digest,CASE WHEN length(CAST(payload_json AS BLOB))<=65536 "
        "THEN payload_json END AS payload FROM document_evidence "
        "WHERE scan_id=? AND source_id=? AND item_id=? ORDER BY id DESC LIMIT 1",
        (scan_id, source, item_id),
    ).fetchone()
    if row is None:
        return None, 0, "reference_not_observed"
    payload = row["payload"]
    if (not isinstance(payload, str)
            or hashlib.sha256(payload.encode("utf-8")).hexdigest() != row["digest"]):
        return None, 0, "reference_unavailable"
    try:
        data = json.loads(payload)
    except (ValueError, RecursionError):
        return None, 0, "reference_unavailable"
    if (not isinstance(data, dict) or data.get("scope_digest") != config.scope_digest
            or data.get("scan_id") != scan_id or data.get("item_id") != item_id
            or type(data.get("root_index")) is not int or data["root_index"] != root_index
            or data.get("adapter") != "markdown_utf8_v2"
            or data.get("status") != "completed"
            or data.get("reference_coverage") != "limited_inline_markdown"
            or data.get("references_truncated") is not False
            or data.get("derived_evidence_persisted") is not True):
        return None, 0, "reference_unavailable"
    refs = data.get("references")
    if not isinstance(refs, list) or len(refs) > 128:
        return None, 0, "reference_unavailable"
    categories: set[str] = set()
    families: set[str] = set()
    for ref in refs:
        if (not isinstance(ref, dict) or ref.get("status") != "observed_target"
                or ref.get("fragment_unverified") is not False):
            return None, 0, "reference_unavailable"
        target = ref.get("target_item_id")
        if not isinstance(target, str) or target == item_id or target not in targets:
            return None, 0, "reference_unavailable"
        category, family = targets[target]
        categories.add(category)
        families.add(family)
    support = len(families)
    if len(categories) > 1:
        return None, support, "mixed_categories"
    # Evaluation-only corroboration: a valid reference and a unanimous
    # folder may contribute distinct lexical families, never duplicate votes.
    if (folder_families is not None and len(categories) == 1 and support == 1
            and folder_categories == categories):
        combined = families | folder_families
        if len(combined) >= 2:
            return next(iter(categories)), len(combined), "corroborated_folder_reference_heuristic"
    if len(categories) != 1 or support < 2:
        return None, support, "insufficient_support"
    proposed = next(iter(categories))
    if folder_categories - {proposed}:
        return None, support, "reference_folder_conflict"
    return proposed, support, "unanimous_reference_heuristic"


def _query(config: Config, intent: str, term: str | None, *,
           root_index: int, scan_id: str | None,
           taxonomy: dict[str, str] | None = None,
           naming: list[str] | None = None,
           connection: sqlite3.Connection | None = None,
           corroborate_reference: bool = False) -> dict[str, object]:
    if type(root_index) is not int or not 0 <= root_index < len(config.roots):
        raise AuditError("invalid_analytics_root")
    source = source_id(config.roots[root_index])
    # The optional connection is internal: taxonomy approval holds its own
    # write transaction and policy check through preview and insert.
    access = database(config.state, create=False, config=config) if connection is None else nullcontext(connection)
    with access as db:
        # Only the latest finalized inventory under the exact current scope.
        snapshot = select_scan(db, config)
        if scan_id is not None and scan_id != snapshot["id"]:
            raise AuditError("stale_analytics_scan")
        result = {
            "intent": intent, "scan_id": snapshot["id"], "root_index": root_index,
            "scope_digest": config.scope_digest, "inventory_status": snapshot["status"],
            "model_calls": 0, "source_content_read": False, "source_writes": False,
            "egress_authorized": False, "effective_acl_evaluated": False,
            "freshness": "historical_inventory", "answer_language": "structured",
        }
        if intent in {"file_category", "classification_suggestions", "reference_classification_suggestions"}:
            # Local import avoids a module initialization cycle with taxonomy.
            from . import taxonomy as approved_taxonomy

            revision = approved_taxonomy._latest(db, config, source)
            if (approved_taxonomy._revision_status(revision, snapshot["id"]) != "current_historical"
                    or revision["contract_version"] != approved_taxonomy.VERSION):
                raise AuditError("current_approved_taxonomy_required")
            try:
                rules = json.loads(revision["rules_json"])
                if not isinstance(rules, dict):
                    raise ValueError
                taxonomy = _taxonomy_rules([f"{key}={value}" for key, value in rules.items()])
                if taxonomy != rules:
                    raise ValueError
            except (ValueError, TypeError, AuditError) as exc:
                raise AuditError("invalid_taxonomy_state") from exc
            if intent == "file_category" and term != "unclassified" and term not in taxonomy.values():
                raise AuditError("unknown_taxonomy_category")
            result.update(taxonomy_revision_id=str(revision["id"]),
                          grouping="approved_extension_rules", taxonomy_inferred=False)
            if intent == "file_category":
                result["category"] = term
        if intent == "context":
            result.update(status="completed", entries=current_entries(db, config, source),
                          context_only=True, coverage="operator_declared_context")
            return result
        kinds: Counter[str] = Counter()
        extensions: Counter[str] = Counter()
        folder_counts: Counter[str] = Counter()
        folder_bytes: Counter[str] = Counter()
        pattern_counts: Counter[str] = Counter()
        taxonomy_counts: Counter[str] = Counter()
        taxonomy_bytes: Counter[str] = Counter()
        naming_violations: Counter[str] = Counter()
        violating_files = 0
        logical_bytes = 0
        examined = 0
        omitted = 0
        matched = 0
        items: list[dict[str, object]] = []
        folder_categories: dict[str, set[str]] = {}
        folder_families: dict[str, set[str]] = {}
        reference_targets: dict[str, tuple[str, str]] = {}
        order = "size DESC,relative_path" if intent == "largest" else "relative_path"
        # The order is selected solely from a closed internal enum.
        rows = db.execute(
            "SELECT item_id,relative_path,kind,size FROM entries WHERE scan_id=? AND source_id=? "
            "ORDER BY " + order + " LIMIT ?", (snapshot["id"], source, MAX_ROWS + 1),
        )
        truncated = False
        for row in rows:
            if examined >= MAX_ROWS:
                truncated = True
                break
            examined += 1
            path = row["relative_path"]
            directory = row["kind"] == "directory"
            # Model-free chat still honors explicit AI-deny metadata rules.
            # Do not enable the unsupported AI operation in Config.allows.
            denied_ai = any(rule.operation == "ai" and rule.matches(root_index, path, directory=directory,
                                                               size=row["size"])
                            for rule in config.policies)
            if (row["kind"] not in {"file", "directory"}
                    or not config.allows("read", root_index, path, directory=directory, size=row["size"])
                    or denied_ai):
                omitted += 1
                continue
            kinds[row["kind"]] += 1
            logical_bytes += row["size"] or 0
            if row["kind"] == "file":
                ext = PurePosixPath(path).suffix.casefold()
                extensions[ext or "(none)"] += 1
                if taxonomy is not None:
                    category = taxonomy.get(ext or "none", "unclassified")
                    taxonomy_counts[category] += 1
                    taxonomy_bytes[category] += row["size"] or 0
                    if intent in {"classification_suggestions", "reference_classification_suggestions"} and category != "unclassified":
                        parent = str(PurePosixPath(path).parent)
                        folder_categories.setdefault(parent, set()).add(category)
                        family = name_key(path)[0]
                        folder_families.setdefault(parent, set()).add(family)
                        if intent == "reference_classification_suggestions":
                            reference_targets[row["item_id"]] = (category, family)
                if naming is not None:
                    violations = _naming_violations(path, naming)
                    naming_violations.update(violations)
                    violating_files += bool(violations)
                if intent == "folders":
                    top = path.split("/", 1)[0] if "/" in path else "."
                    folder_counts[top] += 1
                    folder_bytes[top] += row["size"] or 0
                if intent == "patterns":
                    filename = PurePosixPath(path).name
                    stem = PurePosixPath(path).stem
                    _, _, marked = name_key(path)
                    pattern_counts["files_observed"] += 1
                    if marked:
                        pattern_counts["explicit_version_marker"] += 1
                    if not ext:
                        pattern_counts["no_extension"] += 1
                    if any(c.isspace() for c in stem):
                        pattern_counts["whitespace"] += 1
                    if "_" in stem:
                        pattern_counts["underscore"] += 1
                    if "-" in stem:
                        pattern_counts["hyphen"] += 1
                    if filename.startswith("."):
                        pattern_counts["leading_dot"] += 1
            if ((intent == "largest" and row["kind"] == "file") or
                    (intent == "search" and term.casefold() in path.casefold()) or
                    (intent == "file_extension" and row["kind"] == "file"
                     and (PurePosixPath(path).suffix.casefold() or "none") == term) or
                    (intent == "file_category" and row["kind"] == "file"
                     and taxonomy.get(PurePosixPath(path).suffix.casefold() or "none", "unclassified") == term) or
                    (intent in {"classification_suggestions", "reference_classification_suggestions"} and row["kind"] == "file"
                     and (PurePosixPath(path).suffix.casefold() or "none") not in taxonomy)):
                matched += 1
                if len(items) < MAX_RESULTS:
                    items.append(dict(row))
        result.update(
            status="partial" if truncated or omitted or snapshot["status"] != "completed" else "completed",
            coverage="permitted_observed_metadata_only", examined=examined,
            omitted=omitted, row_limit_hit=truncated, counts=dict(kinds), logical_bytes=logical_bytes,
        )
        if intent == "taxonomy" and taxonomy is not None:
            result["items"] = [
                {"category": category, "count": taxonomy_counts[category],
                 "bytes": taxonomy_bytes[category]}
                for category in sorted(set(taxonomy.values()))
            ]
            result["unclassified"] = {"count": taxonomy_counts["unclassified"],
                                      "bytes": taxonomy_bytes["unclassified"]}
            result["grouping"] = "explicit_extension_rules"
            result["results_truncated"] = False
        elif intent == "naming_assessment" and naming is not None:
            files_observed = kinds["file"]
            result.update(
                files_assessed=files_observed,
                matching_all=files_observed - violating_files,
                violating_any=violating_files,
                items=[
                    {"pattern": pattern, "matching": files_observed - naming_violations[pattern],
                     "violating": naming_violations[pattern]}
                    for pattern in naming
                ],
                patterns_overlap=True, results_truncated=False,
            )
        elif intent == "extensions":
            ordered = sorted(extensions.items(), key=lambda pair: (-pair[1], pair[0]))
            result["items"] = [{"extension": ext, "count": count} for ext, count in ordered[:MAX_RESULTS]]
            result["results_truncated"] = len(ordered) > MAX_RESULTS
        elif intent == "folders":
            ordered = sorted(folder_counts.items(), key=lambda pair: (-pair[1], pair[0]))
            result["items"] = [{"folder": name, "count": count, "bytes": folder_bytes[name]}
                               for name, count in ordered[:MAX_RESULTS]]
            result["results_truncated"] = len(ordered) > MAX_RESULTS
            result["grouping"] = "top_level_path_component_of_permitted_files"
        elif intent == "patterns":
            codes = ("files_observed", "explicit_version_marker", "no_extension",
                     "whitespace", "underscore", "hyphen", "leading_dot")
            result["items"] = [{"pattern": code, "count": pattern_counts[code]} for code in codes]
            result["patterns_overlap"] = True
            result["taxonomy_inferred"] = False
        elif intent == "reference_classification_suggestions":
            suggestions = []
            for item in items:
                path = item["relative_path"]
                if result["status"] != "completed":
                    proposed, support, reason = None, 0, "partial_coverage"
                else:
                    proposed, support, reason = _reference_suggestion(
                        db, config, root_index, snapshot["id"], source, item["item_id"],
                        reference_targets, folder_categories.get(str(PurePosixPath(path).parent), set()),
                        folder_families=(folder_families.get(str(PurePosixPath(path).parent), set())
                                         if corroborate_reference else None),
                    )
                suggestions.append({"relative_path": path, "suggested_category": proposed,
                                    "supporting_families": support, "reason": reason})
            result.update(items=suggestions, matched=matched, results_truncated=matched > MAX_RESULTS,
                          suggestion_method=("corroborated_reference_families_v1" if corroborate_reference
                                             else "outgoing_reference_families_v1"),
                          suggestions_approved=False, placement_authorized=False)
        elif intent == "classification_suggestions":
            suggestions = []
            for item in items:
                path = item["relative_path"]
                parent = str(PurePosixPath(path).parent)
                categories = folder_categories.get(parent, set())
                # Do not present supporting evidence counts under incomplete coverage.
                support = len(folder_families.get(parent, set())) if result["status"] == "completed" else 0
                proposed = None
                if result["status"] != "completed":
                    reason = "partial_coverage"
                elif len(categories) > 1:
                    reason = "mixed_categories"
                elif len(categories) != 1 or support < 2:
                    reason = "insufficient_support"
                else:
                    proposed = next(iter(categories))
                    reason = "unanimous_folder_heuristic"
                suggestions.append({"relative_path": path, "suggested_category": proposed,
                                    "supporting_families": support, "reason": reason})
            result.update(items=suggestions, matched=matched, results_truncated=matched > MAX_RESULTS,
                          suggestion_method="same_parent_lexical_families_v1",
                          suggestions_approved=False, placement_authorized=False)
        elif intent in {"search", "largest", "file_extension", "file_category"}:
            result.update(items=items, matched=matched, results_truncated=matched > MAX_RESULTS)
        return result
