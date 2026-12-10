"""Fixed development challenge set: actual product queries, not a holdout."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from docrefactor.classification_benchmark import Case, _run_case, evaluate, fixtures, score


class ClassificationBenchmarkTests(unittest.TestCase):
    def test_product_comparison_and_known_counterexamples(self) -> None:
        result = evaluate()
        self.assertEqual(len(result["cases"]), 10)
        self.assertRegex(result["manifest_sha256"], r"^[0-9a-f]{64}$")
        self.assertFalse(result["independent_holdout"])
        self.assertFalse(result["candidate_adopted"])
        self.assertFalse(result["execution_authorized"])
        self.assertTrue(result["source_fixture_bytes_and_directories_verified"])
        rows = {row["case"]: row for row in result["cases"]}
        self.assertEqual(rows["unanimous"]["folder"]["suggested_category"], "records")
        self.assertEqual(rows["unanimous"]["reference"]["suggested_category"], "records")
        self.assertIsNone(rows["remote_support"]["folder"]["suggested_category"])
        self.assertEqual(rows["remote_support"]["reference"]["suggested_category"], "finance")
        self.assertEqual(rows["misplaced"]["folder"]["suggested_category"], "records")
        self.assertEqual(rows["misplaced"]["reference"]["suggested_category"], "records")
        self.assertEqual(rows["heterogeneous"]["reference"]["reason"], "reference_folder_conflict")
        self.assertEqual(rows["one_family"]["reference"]["reason"], "insufficient_support")
        self.assertEqual(rows["no_observation"]["reference"]["reason"], "reference_not_observed")
        self.assertEqual(rows["unresolved"]["reference"]["reason"], "reference_unavailable")
        self.assertEqual(rows["mixed_references"]["reference"]["reason"], "mixed_categories")
        for method in ("folder", "reference"):
            self.assertEqual(rows["restricted"][method]["reason"], "partial_coverage")
            metrics = result["metrics"][method]
            self.assertEqual(metrics["known_truth"], 9)
            self.assertEqual(metrics["unknown_truth"], 1)
            self.assertGreater(metrics["incorrect"], 0)
            self.assertEqual(metrics["correct"] + metrics["incorrect"] + metrics["abstained"], 9)
        self.assertEqual(result["metrics"]["folder"]["correct"], 4)
        self.assertEqual(result["metrics"]["folder"]["incorrect"], 1)
        self.assertEqual(result["metrics"]["reference"]["correct"], 2)
        self.assertEqual(result["metrics"]["reference"]["incorrect"], 1)

    def test_corroboration_requires_distinct_agreeing_families_and_valid_references(self) -> None:
        # New author-visible witnesses; same evidence can support the wrong
        # purpose, so a gain here is not evidence of independent precision.
        additional = (
            Case("cross_channel", "en", "records", "Fictional meeting resolution.",
                 ("work/agenda.txt", "archive/protocol.txt"), ("../archive/protocol.txt",)),
            Case("cross_channel_wrong", "es", "finance", "Prevision ficticia de gastos.",
                 ("work/agenda.txt", "archive/protocol.txt"), ("../archive/protocol.txt",)),
            Case("overlap", "en", "records", "Fictional meeting note.",
                 ("work/agenda.txt", "archive/agenda.txt"), ("../archive/agenda.txt",)),
            Case("conflict", "es", "records", "Acta ficticia de acuerdos.",
                 ("work/agenda.txt", "ledger/cost.csv"), ("../ledger/cost.csv",)),
            Case("fragment", "en", "records", "Fictional minutes.",
                 ("work/agenda.txt", "work/protocol.txt"), ("agenda.txt#section",)),
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            rows = {case.key: _run_case(root / case.key, case, include_candidate=True)
                    for case in (*fixtures(), *additional)}
        for key in ("cross_channel", "cross_channel_wrong"):
            self.assertIsNone(rows[key]["folder"]["suggested_category"])
            self.assertIsNone(rows[key]["reference"]["suggested_category"])
            self.assertEqual(rows[key]["corroborated"]["suggested_category"], "records")
            self.assertEqual(rows[key]["corroborated"]["reason"], "corroborated_folder_reference_heuristic")
        for key in ("overlap", "conflict", "fragment", "one_family", "heterogeneous",
                    "no_observation", "unresolved", "restricted", "mixed_references"):
            self.assertIsNone(rows[key]["corroborated"]["suggested_category"], key)
        self.assertEqual(rows["restricted"]["corroborated"]["reason"], "partial_coverage")
        self.assertEqual(rows["fragment"]["corroborated"]["reason"], "reference_unavailable")
        for key in ("unanimous", "remote_support", "misplaced", "ambiguous_truth"):
            self.assertEqual(rows[key]["reference"], rows[key]["corroborated"])

    def test_score_distinguishes_abstention_unknown_and_wrong(self) -> None:
        rows = [{"truth": truth, "method": {"suggested_category": prediction}}
                for truth, prediction in (("records", "records"), ("finance", "records"),
                                          ("finance", None), (None, "records"), (None, None))]
        result = score(rows, "method")
        self.assertEqual(result["correct"], 1)
        self.assertEqual(result["incorrect"], 1)
        self.assertEqual(result["abstained"], 1)
        self.assertEqual(result["unknown_truth"], 2)
        self.assertEqual(result["unknown_truth_suggested"], 1)
        self.assertEqual(result["precision"], 0.5)
        self.assertAlmostEqual(result["coverage"], 2/3)
        self.assertAlmostEqual(result["correct_all_known"], 1/3)
        self.assertIsNone(score([], "method")["precision"])
        self.assertIsNone(score([], "method")["coverage"])
