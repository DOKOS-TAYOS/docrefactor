"""Research-only deterministic PDF fixture admission without new packages."""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path


@unittest.skipUnless(sys.platform == "linux", "research container targets Linux")
class PdfResearchTests(unittest.TestCase):
    def test_deterministic_fixtures_and_annotation_bound(self) -> None:
        location = Path(__file__).resolve().parents[1] / "research/pdf/experiment.py"
        spec = importlib.util.spec_from_file_location("pdf_research", location)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        first = module.deterministic_fixtures()
        self.assertEqual(first, module.deterministic_fixtures())
        self.assertEqual(len(first), 9)
        self.assertTrue(all(raw.startswith(b"%PDF-") for name, raw, _, _ in first
                            if name != "corrupt.pdf"))
        with self.assertRaisesRegex(ValueError, "fixture_limit"):
            module.annotation_fixture(count=130)
        self.assertIn(b"/Annots", module.annotation_fixture())
        self.assertIn(b"/A << /S /URI", module.annotation_fixture(action_only=True))
