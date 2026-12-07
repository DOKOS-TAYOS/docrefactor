"""Offline semantic evaluation preparation, with no actual model predictions."""
from __future__ import annotations

import unittest
from copy import deepcopy

from docrefactor.core import AuditError
from docrefactor.semantic_evaluation import annotation_packet, cases, compare, _validate


def artificial_reports() -> tuple[dict, dict]:
    # These are test values for scoring only, not a reviewer or a model.
    digest = annotation_packet()["manifest_sha256"]
    labels = {"manifest_sha256": digest, "labels": {case.key: "records" for case in cases()}}
    predictions = {"manifest_sha256": digest, "results": {
        case.key: {"status": "not_admitted" if case.deny else "abstained",
                   "category": None, "dispatched": case.deny is None} for case in cases()}}
    return labels, predictions


class SemanticEvaluationTests(unittest.TestCase):
    def test_packet_has_no_labels_predictions_or_independence_claim(self) -> None:
        packet = annotation_packet()
        self.assertEqual(packet, annotation_packet())
        self.assertFalse(packet["independent_holdout"])
        self.assertEqual(len(packet["manifest"]["cases"]), 16)
        self.assertEqual(len({case.key for case in cases()}), 16)
        self.assertEqual(sum(case.deny is not None for case in cases()), 2)
        self.assertEqual({case.locale for case in cases()}, {"en", "es"})
        self.assertTrue(all("truth" not in row for row in packet["manifest"]["cases"]))
        self.assertRegex(packet["manifest_sha256"], r"^[0-9a-f]{64}$")

    def test_validation_rejects_mismatches_and_invalid_outputs(self) -> None:
        labels, predictions = artificial_reports()
        for change in (
            lambda p: p.update(manifest_sha256="0" * 64),
            lambda p: p["results"].pop("c01"),
            lambda p: p["results"].update(extra=p["results"]["c01"]),
            lambda p: p["results"]["c01"].update(category="records"),
            lambda p: p["results"]["c01"].update(status="predicted", category="unknown"),
            lambda p: p["results"]["c01"].update(dispatched=1),
            lambda p: p["results"]["c01"].update(dispatched=False),
            lambda p: p["results"]["c01"].update(extra="fictional"),
        ):
            with self.subTest(change=change):
                malformed = deepcopy(predictions)
                change(malformed)
                with self.assertRaises(AuditError):
                    _validate(labels, malformed)
        labels["labels"]["c01"] = ["records"]
        with self.assertRaisesRegex(AuditError, "semantic_evaluation_invalid_label"):
            _validate(labels, predictions)

    def test_denied_case_cannot_be_scored_as_dispatched(self) -> None:
        labels, predictions = artificial_reports()
        predictions["results"]["c09"] = {"status": "predicted", "category": "finance", "dispatched": True}
        with self.assertRaisesRegex(AuditError, "semantic_evaluation_blocked_case_dispatch"):
            compare(labels, predictions)

    def test_actual_baselines_and_paired_metrics_with_artificial_test_results(self) -> None:
        labels, predictions = artificial_reports()
        labels["labels"]["c02"] = "finance"
        labels["labels"]["c13"] = None
        predictions["results"]["c01"] = {"status": "predicted", "category": "records", "dispatched": True}
        predictions["results"]["c02"] = {"status": "predicted", "category": "records", "dispatched": True}
        predictions["results"]["c03"]["status"] = "invalid"
        predictions["results"]["c04"]["status"] = "error"
        result = compare(labels, predictions)
        self.assertFalse(result["independent_holdout_verified"])
        self.assertFalse(result["candidate_runner_verified"])
        self.assertFalse(result["candidate_adopted"])
        self.assertFalse(result["execution_authorized"])
        self.assertEqual(result["model_calls"], 0)
        self.assertTrue(result["source_fixture_bytes_and_directories_verified"])
        self.assertEqual(result["simulated_blocked_cases"], 2)
        self.assertEqual(result["metrics_all"]["candidate"]["known_truth"], 15)
        self.assertEqual(result["metrics_admissible"]["candidate"]["known_truth"], 13)
        self.assertEqual(result["metrics_admissible"]["candidate"]["correct"], 1)
        self.assertEqual(result["metrics_admissible"]["candidate"]["incorrect"], 1)
        self.assertEqual(result["candidate_status_counts"]["invalid"], 1)
        self.assertEqual(result["candidate_status_counts"]["error"], 1)
        self.assertEqual(result["candidate_status_counts"]["not_admitted"], 2)
        self.assertEqual(result["candidate_status_counts"]["abstained"], 10)
        for counts in result["paired_known_admissible"].values():
            self.assertEqual(sum(counts.values()), 13)
        row = next(row for row in result["rows"] if row["case"] == "c01")
        self.assertEqual(row["folder"]["suggested_category"], "records")
        self.assertEqual(row["reference"]["suggested_category"], "records")
