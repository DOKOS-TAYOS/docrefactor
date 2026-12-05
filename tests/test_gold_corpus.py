"""Independent synthetic labels, reproducibility and baseline scoring."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from docrefactor.corpus_benchmark import run, score
from docrefactor.gold_corpus import cases, create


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
            result = run(path)
            self.assertTrue(result["contract_matches"], result["cases"])
            self.assertTrue(result["source_bytes_verified_after_analysis"])
            self.assertFalse(result["clearance_authorized"])
            self.assertEqual(result["model_calls"], 0)
            self.assertGreaterEqual(result["metrics"]["credential_assignment"]["fp"], 2)
            self.assertGreaterEqual(result["metrics"]["credential_assignment"]["fn"], 2)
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
