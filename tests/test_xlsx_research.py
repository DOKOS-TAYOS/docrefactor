"""Validate independent generated research fixtures without candidate install."""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

from docrefactor.format_worker import analyze_format


@unittest.skipUnless(sys.platform == "linux", "research harness targets Linux")
class XlsxResearchTests(unittest.TestCase):
    def test_synthetic_fixtures_and_baseline(self) -> None:
        location = Path(__file__).resolve().parents[1] / "research/xlsx/experiment.py"
        spec = importlib.util.spec_from_file_location("xlsx_research", location)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        first = module.fixtures()
        self.assertEqual(first, module.fixtures())
        self.assertEqual(len(first), 10)
        for name, raw, labels, kind in first:
            result = analyze_format(raw, "xlsx")
            if kind in {"valid", "orphan"}:
                self.assertNotIn("error", result, name)
            if kind == "corrupt":
                self.assertIn("error", result)
