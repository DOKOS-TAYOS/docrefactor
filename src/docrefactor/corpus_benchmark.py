"""Evaluate current extraction against independently labeled synthetic cases.

Historical metrics are retained for reproducibility. Coverage-aware metrics
distinguish observed signals from unknown absence in incomplete documents.
Neither metric grants clearance or proves full semantic coverage.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
import time
from pathlib import Path

from .core import AuditError, load_config
from .extraction import extract, extraction_capabilities, pdf_availability
from .gold_corpus import CLASSES, PII_CLASSES, CORPUS_VERSION, SUPPORTED_VERSIONS, create
from .inventory import scan
from .query import page


def score(rows: list[dict[str, object]]) -> dict[str, object]:
    metrics = {}
    observed = [row for row in rows if row["actual_status"] in {"completed", "partial"}]
    for label in CLASSES:
        tp = sum(label in row["positive"] and label in row["detected"] for row in observed)
        fp = sum(label not in row["positive"] and label in row["detected"] for row in observed)
        fn = sum(label in row["positive"] and label not in row["detected"] for row in observed)
        tn = len(observed) - tp - fp - fn
        abstained_positive = sum(label in row["positive"] for row in rows if row not in observed)
        metrics[label] = {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
                          "abstained_positive": abstained_positive,
                          "precision": tp / (tp + fp) if tp + fp else None,
                          "recall_observed": tp / (tp + fn) if tp + fn else None,
                          "recall_all_positives": tp / (tp + fn + abstained_positive)
                          if tp + fn + abstained_positive else None}
    return metrics


def coverage_score(rows: list[dict[str, object]]) -> dict[str, object]:
    """Document-level scores without treating incomplete absence as a negative.

    Positive observations on partial documents still count as predictions.
    An absent signal in a partial/rejected document is unknown, even when
    the fictional gold label is negative. Completed means the bounded
    adapter finished, not that every semantic property was inspected.
    """
    metrics = {}
    for label in CLASSES:
        tp = fp = fn = tn = unknown_positive = unknown_negative = 0
        for row in rows:
            status = row["actual_status"]
            if status not in {"completed", "partial", "rejected"}:
                raise AuditError("corpus_scoring_invalid_status")
            positive = label in row["positive"]
            detected = label in row["detected"]
            if status == "rejected" and detected:
                raise AuditError("corpus_scoring_rejected_prediction")
            if detected:
                tp += positive
                fp += not positive
            elif status == "completed":
                fn += positive
                tn += not positive
            else:
                unknown_positive += positive
                unknown_negative += not positive
        known = tp + fp + fn + tn
        positives = tp + fn + unknown_positive
        metrics[label] = {
            "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "unknown_positive": unknown_positive, "unknown_negative": unknown_negative,
            "decision_coverage": known / len(rows) if rows else None,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall_decided": tp / (tp + fn) if tp + fn else None,
            "recall_all_positives": tp / positives if positives else None,
        }
    return metrics


def run(path: Path, *, version: int = CORPUS_VERSION) -> dict[str, object]:
    manifest = create(path, version=version)
    cfg = load_config(path / "docrefactor.toml")
    snapshot = scan(cfg)
    if snapshot["status"] != "completed":
        raise AuditError("corpus_inventory_incomplete")
    observed = page(cfg, 0, limit=1000, scan_id=snapshot["scan_id"])
    if observed["next_after"] is not None:
        raise AuditError("corpus_inventory_truncated")
    items = {row["relative_path"]: row["item_id"] for row in observed["items"]}
    if set(items) != {row["name"] for row in manifest["cases"]}:
        raise AuditError("corpus_inventory_mismatch")
    rows = []
    for case in manifest["cases"]:
        start = time.perf_counter()
        expected_error = case["expected_error"]
        expected_status = case["expected_status"]
        if case["name"].endswith(".pdf") and pdf_availability() != "available":
            expected_status, expected_error = "rejected", pdf_availability()
        detected = []
        refs = []
        error = None
        truncated = False
        try:
            result = extract(cfg, items[case["name"]], confirm_read=True, scan_id=snapshot["scan_id"])
        except AuditError as exc:
            status = "rejected"
            error = str(exc)
        else:
            status = result["status"]
            detected = sorted(label for label, count in result["signals"].items() if count)
            refs = [row["status"] for row in result["references"]]
            truncated = result["references_truncated"]
            if result["egress_authorized"] or result["eligible_for_removal"] or result["content_persisted"]:
                raise AuditError("corpus_safety_invariant_failed")
        elapsed = time.perf_counter() - start
        # The digest is independently supplied by the generator. Verify the
        # actual fixture after the extraction, including restricted cases.
        if hashlib.sha256((path / "copy" / case["name"]).read_bytes()).hexdigest() != case["sha256"]:
            raise AuditError("corpus_source_modified")
        rows.append({
            "name": case["name"], "locale": case["locale"], "format": Path(case["name"]).suffix,
            "positive": case["positive"], "detected": detected,
            "actual_status": status, "expected_status": expected_status,
            "actual_error": error, "expected_error": expected_error,
            "reference_statuses": refs, "expected_reference_statuses": case["references"],
            "contract_matches": status == expected_status and error == expected_error
                                and refs == case["references"]
                                and truncated == case.get("references_truncated", False),
            **({"references_truncated": truncated, "split": case["split"]}
               if version >= 2 else {}),
            **({"pii_positive": case["pii_positive"]} if version >= 3 else {}),
            "seconds": round(elapsed, 6),
        })
    # Per-case rereads alone cannot detect modifications to an earlier
    # fixture during a later extraction. Recheck the entire flat generated
    # source tree and all original bytes before publishing the report.
    root = path / "copy"
    expected_hashes = {case["name"]: case["sha256"] for case in manifest["cases"]}
    if ({entry.name for entry in root.iterdir()} != set(expected_hashes)
            or any(entry.is_symlink() or not entry.is_file()
                   or hashlib.sha256(entry.read_bytes()).hexdigest() != expected_hashes[entry.name]
                   for entry in root.iterdir())):
        raise AuditError("corpus_source_tree_modified")
    by_format = {}
    for extension in sorted({row["format"] for row in rows}):
        selected = [row for row in rows if row["format"] == extension]
        by_format[extension] = {"cases": len(selected), "metrics": score(selected),
                                "coverage_metrics": coverage_score(selected),
                                "status_counts": {status: sum(row["actual_status"] == status for row in selected)
                                                  for status in ("completed", "partial", "rejected")}}
    by_locale = {locale: score([row for row in rows if row["locale"] == locale])
                 for locale in sorted({row["locale"] for row in rows})}
    result = {
        "corpus_version": version, "synthetic_only": True,
        "adapter": "current_docrefactor_baseline", "capabilities": extraction_capabilities(),
        "cases": rows, "metrics": score(rows), "by_format": by_format, "by_locale": by_locale,
        "coverage_scoring_version": 1,
        "coverage_metrics": coverage_score(rows),
        "coverage_by_locale": {
            locale: coverage_score([row for row in rows if row["locale"] == locale])
            for locale in sorted({row["locale"] for row in rows})},
        "coverage_by_status": {
            status: coverage_score([row for row in rows if row["actual_status"] == status])
            for status in ("completed", "partial", "rejected")},
        "manifest_sha256": hashlib.sha256(json.dumps(
            manifest, sort_keys=True, ensure_ascii=True, separators=(",", ":")
        ).encode("ascii")).hexdigest(),
        "independent_holdout_verified": False, "source_tree_verified_after_analysis": True,
        "status_counts": {status: sum(row["actual_status"] == status for row in rows)
                          for status in ("completed", "partial", "rejected")},
        "contract_matches": all(row["contract_matches"] for row in rows),
        "seconds": round(sum(row["seconds"] for row in rows), 6),
        "source_bytes_verified_after_analysis": True, "model_calls": 0,
        "clearance_authorized": False,
    }
    if version >= 3:
        # Unsupported classes are not detector negatives. No precision,
        # recall or clearance inference for an unimplemented capability.
        result["pii_coverage"] = {
            label: {"status": "not_evaluated", "positive_documents": sum(
                label in row["pii_positive"] for row in rows),
                "precision": None, "recall": None, "supported": False}
            for label in PII_CLASSES
        }
        result["by_split"] = {
            split: score([row for row in rows if row["split"] == split])
            for split in ("development", "holdout", "extension")
        }
        result["coverage_by_split"] = {
            split: coverage_score([row for row in rows if row["split"] == split])
            for split in ("development", "holdout", "extension")
        }
    (path / "corpus-result.json").write_text(json.dumps(result, sort_keys=True, indent=2) + "\n",
                                             encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="new, nonexistent synthetic workspace")
    parser.add_argument("--version", type=int, choices=SUPPORTED_VERSIONS, default=CORPUS_VERSION)
    args = parser.parse_args()
    try:
        result = run(args.path, version=args.version)
    except (AuditError, OSError, sqlite3.Error) as exc:
        print(json.dumps({"status": "error", "category": str(exc) if isinstance(exc, AuditError)
                          else "corpus_operation_failed"}), file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0 if result["contract_matches"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
