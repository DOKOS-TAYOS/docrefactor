"""Dependency-free checks of fictional phone research labels and scope."""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

from docrefactor.pii_benchmark import truth


@unittest.skipUnless(sys.platform == "linux", "research container targets Linux")
class PhoneResearchTests(unittest.TestCase):
    def test_exact_extension_labels_and_report(self) -> None:
        location = Path(__file__).resolve().parents[1] / "research/phone/experiment.py"
        spec = importlib.util.spec_from_file_location("phone_research", location)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(len(module.extension()), 8)
        self.assertEqual(sum(len(truth(row)) for row in module.extension()), 5)
        report = module.compare(lambda value: module.baseline(value, contextual=False))
        self.assertEqual(len(report["span_rows"]), 28)
        self.assertEqual(report["by_group"]["historical"]["positive_spans"], 7)
        self.assertEqual(report["by_group"]["extension"]["positive_spans"], 5)
        self.assertEqual(len(report["gold_rows"]), 55)
        self.assertNotIn("+12025550144", str(report))
        with self.assertRaisesRegex(ValueError, "research_text_limit"):
            module.candidate("x" * (module.MAX_TEXT + 1), valid=True)
