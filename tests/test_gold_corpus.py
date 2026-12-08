"""Independent synthetic labels, reproducibility and baseline scoring."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor.core import AuditError
from docrefactor.corpus_benchmark import coverage_score, run, score
from docrefactor.gold_corpus import cases, create
from docrefactor.detector_comparison import evaluate


class GoldCorpusTests(unittest.TestCase):
    def test_reproducible_manifest_and_new_workspace_only(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            parent = Path(temp).resolve()
            first = create(parent / "first")
            second = create(parent / "second")
            self.assertEqual(first, second)
            self.assertEqual(len(first["cases"]), len(cases()))
            for case in first["cases"]:
                self.assertEqual((parent / "first/copy" / case["name"]).read_bytes(),
                                 (parent / "second/copy" / case["name"]).read_bytes())
            with self.assertRaises(FileExistsError):
                create(parent / "first")

    def test_baseline_contract_and_known_semantic_errors(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp).resolve() / "corpus"
            result = run(path, version=1)
            self.assertTrue(result["contract_matches"], result["cases"])
            self.assertTrue(result["source_bytes_verified_after_analysis"])
            self.assertFalse(result["clearance_authorized"])
            self.assertEqual(result["model_calls"], 0)
            self.assertGreaterEqual(result["metrics"]["credential_assignment"]["fp"], 2)
            rows = {row["name"]: row for row in result["cases"]}
            self.assertIn("credential_assignment", rows["es-separated.txt"]["detected"])
            self.assertIn("credential_assignment", rows["en-placeholder.txt"]["detected"])
            self.assertGreaterEqual(result["metrics"]["credential_assignment"]["abstained_positive"], 1)
            self.assertGreater(result["status_counts"]["partial"], 0)
            self.assertGreater(result["status_counts"]["rejected"], 0)
            self.assertIn("es", result["by_locale"])
            self.assertEqual(json.loads((path / "corpus-result.json").read_text()), result)
            serialized = json.dumps(result)
            for raw in ("valor-ficticio", "alice@example.invalid", "fictional-header"):
                self.assertNotIn(raw, serialized)

    def test_undefined_metrics_and_abstention(self) -> None:
        self.assertIsNone(score([])["email_pattern"]["precision"])
        rows = [{"actual_status": "rejected", "positive": ["email_pattern"], "detected": []}]
        self.assertEqual(score(rows)["email_pattern"]["abstained_positive"], 1)
        self.assertIsNone(score(rows)["email_pattern"]["recall_observed"])
        self.assertEqual(score(rows)["email_pattern"]["recall_all_positives"], 0)

    def test_coverage_scoring_preserves_unknown_absence(self) -> None:
        label = "email_pattern"
        rows = [
            {"actual_status": "completed", "positive": [label], "detected": [label]},
            {"actual_status": "completed", "positive": [label], "detected": []},
            {"actual_status": "completed", "positive": [], "detected": []},
            {"actual_status": "partial", "positive": [label], "detected": [label]},
            {"actual_status": "partial", "positive": [], "detected": [label]},
            {"actual_status": "partial", "positive": [label], "detected": []},
            {"actual_status": "partial", "positive": [], "detected": []},
            {"actual_status": "rejected", "positive": [label], "detected": []},
            {"actual_status": "rejected", "positive": [], "detected": []},
        ]
        self.assertEqual(coverage_score(rows)[label], {
            "tp": 2, "fp": 1, "fn": 1, "tn": 1,
            "unknown_positive": 2, "unknown_negative": 2,
            "decision_coverage": 5 / 9, "precision": 2 / 3,
            "recall_decided": 2 / 3, "recall_all_positives": 2 / 5,
        })
        self.assertEqual(score(rows)[label]["tn"], 2)  # legacy metric unchanged
        self.assertIsNone(coverage_score([])[label]["decision_coverage"])
        with self.assertRaisesRegex(AuditError, "corpus_scoring_rejected_prediction"):
            coverage_score([{"actual_status": "rejected", "positive": [], "detected": [label]}])

    def test_final_source_tree_check_detects_late_change(self) -> None:
        from docrefactor.extraction import extract

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp).resolve() / "corpus"
            first = cases(1)[0].name
            calls = 0

            def mutate_later(*args, **kwargs):
                nonlocal calls
                calls += 1
                if calls == len(cases(1)):
                    (path / "copy" / first).write_bytes(b"Fictional late drift.")
                return extract(*args, **kwargs)

            with patch("docrefactor.corpus_benchmark.extract", side_effect=mutate_later):
                with self.assertRaisesRegex(AuditError, "corpus_source_tree_modified"):
                    run(path, version=1)
            self.assertFalse((path / "corpus-result.json").exists())

    def test_v2_contract_and_truncated_references(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp).resolve() / "corpus-v2"
            result = run(path, version=2)
            self.assertTrue(result["contract_matches"], result["cases"])
            self.assertEqual(len(result["cases"]), 39)
            row = next(row for row in result["cases"] if row["name"] == "en-v2-truncated.md")
            self.assertTrue(row["references_truncated"])
            self.assertEqual(len(row["reference_statuses"]), 128)
            self.assertEqual(len(cases(1)), 23)
            self.assertFalse(result["clearance_authorized"])

    def test_research_candidate_additive_without_adoption(self) -> None:
        result = evaluate()
        self.assertFalse(result["candidate_adopted"])
        self.assertFalse(result["third_party_evaluated"])
        self.assertFalse(result["clearance_authorized"])
        for baseline, candidate in zip(result["baseline_rows"], result["candidate_rows"], strict=True):
            self.assertEqual(baseline["name"], candidate["name"])
            self.assertEqual(baseline["actual_status"], candidate["actual_status"])
            self.assertLessEqual(set(baseline["detected"]), set(candidate["detected"]))
        label = "credential_assignment"
        self.assertGreater(result["candidate_by_split"]["holdout"][label]["tp"],
                           result["baseline_by_split"]["holdout"][label]["tp"])
        self.assertEqual(result["candidate_by_split"]["holdout"][label]["fp"],
                         result["baseline_by_split"]["holdout"][label]["fp"])

    def test_expanded_text_detector_matches_researched_candidate(self) -> None:
        from docrefactor.text_worker import analyze_bytes
        from docrefactor.detector_comparison import ADDITIONAL

        for case in cases(3):
            if Path(case.name).suffix not in {".txt", ".md"} or case.expected_status != "completed":
                continue
            with self.subTest(case=case.name):
                old = analyze_bytes(case.raw, case.name.endswith(".md"), legacy=True)
                new = analyze_bytes(case.raw, case.name.endswith(".md"))
                self.assertNotIn("error", old)
                expected_positive = bool(old["signals"]["credential_assignment"] or
                                         ADDITIONAL.search(case.raw.decode("utf-8-sig")))
                self.assertEqual(bool(new["signals"]["credential_assignment"]), expected_positive)
                self.assertGreaterEqual(new["signals"]["credential_assignment"],
                                        old["signals"]["credential_assignment"])
                new["signals"]["credential_assignment"] = old["signals"]["credential_assignment"]
                self.assertEqual(new, old)

    def test_v3_extended_coverage_and_unsupported_pii(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp).resolve() / "corpus-v3"
            result = run(path, version=3)
            self.assertTrue(result["contract_matches"], result["cases"])
            self.assertEqual(len(result["cases"]), 55)
            self.assertFalse(result["independent_holdout_verified"])
            self.assertTrue(result["source_tree_verified_after_analysis"])
            self.assertRegex(result["manifest_sha256"], r"^[0-9a-f]{64}$")
            for metrics in result["coverage_metrics"].values():
                self.assertEqual(sum(metrics[key] for key in
                                     ("tp", "fp", "fn", "tn", "unknown_positive", "unknown_negative")), 55)
            for metrics in result["coverage_by_status"]["partial"].values():
                self.assertEqual(metrics["tn"] + metrics["fn"], 0)
            for metrics in result["coverage_by_status"]["rejected"].values():
                self.assertEqual(metrics["tp"] + metrics["fp"] + metrics["tn"] + metrics["fn"], 0)
            self.assertEqual(len(cases(2)), 39)
            self.assertEqual(cases(3)[:39], cases(2))
            self.assertEqual(result["pii_coverage"]["person_name"]["positive_documents"], 2)
            self.assertEqual(result["pii_coverage"]["telephone_number"]["positive_documents"], 2)
            for coverage in result["pii_coverage"].values():
                self.assertFalse(coverage["supported"])
                self.assertIsNone(coverage["recall"])
                self.assertIsNone(coverage["precision"])
            self.assertFalse(result["clearance_authorized"])
            self.assertEqual(json.loads((path / "corpus-result.json").read_text()), result)
            from docrefactor.extraction import pdf_availability
            if pdf_availability() == "available":
                rows = {row["name"]: row for row in result["cases"]}
                for name in ("en-v3-annotation.pdf", "en-v3-metadata.pdf"):
                    self.assertEqual(rows[name]["actual_status"], "partial")
                    self.assertNotIn("credential_assignment", rows[name]["detected"])
                self.assertEqual(rows["v3-page-limit.pdf"]["actual_error"], "pdf_page_limit")
