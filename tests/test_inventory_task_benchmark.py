"""Author-defined bilingual inventory development expectations, not holdout."""
from __future__ import annotations

import unittest

from docrefactor.inventory_task_benchmark import cases, evaluate


class InventoryTaskBenchmarkTests(unittest.TestCase):
    def test_exact_bilingual_inventory_and_taxonomy_tasks(self) -> None:
        report = evaluate()
        self.assertEqual(len({case["key"] for case in cases()}), 20)
        self.assertEqual(report["metrics"], {"cases": 20, "exact": 20,
                                            "expected_refusals": 8, "exact_refusals": 8,
                                            "partial_answers": 12})
        for locale in ("en", "es"):
            self.assertEqual(report["by_locale"][locale], {"cases": 10, "exact": 10,
                                                         "expected_refusals": 4, "exact_refusals": 4,
                                                         "partial_answers": 6})
        self.assertTrue(report["source_fixture_verified"])
        self.assertFalse(report["independent_holdout"])
        self.assertFalse(report["execution_authorized"])
        self.assertFalse(report["human_review_time_measured"])
        self.assertEqual(report["model_calls"], 0)
        self.assertRegex(report["manifest_sha256"], r"^[0-9a-f]{64}$")
        self.assertGreaterEqual(report["query_elapsed_ns"], 0)
