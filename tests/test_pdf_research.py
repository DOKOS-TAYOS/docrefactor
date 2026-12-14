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

    def test_frozen_a3b_holdout_is_separate_and_bounded(self) -> None:
        import hashlib
        from collections import Counter

        location = Path(__file__).resolve().parents[1] / "research/pdf/holdout.py"
        spec = importlib.util.spec_from_file_location("pdf_holdout", location)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        rows = module.cases()
        self.assertEqual(rows, module.cases())
        self.assertEqual(len(rows), 24)
        self.assertEqual(len({name for name, _, _, _ in rows}), 24)
        self.assertEqual(len({hashlib.sha256(raw).hexdigest() for _, raw, _, _ in rows}), 24)
        self.assertTrue(all(0 < len(raw) <= 1024**2 for _, raw, _, _ in rows))
        self.assertEqual(Counter(status for _, _, _, status in rows), {
            "limited_observation": 19, "not_evaluated": 4, "baseline_rejected": 1})
        self.assertTrue(all(raw.startswith(b"%PDF-") for _, raw, _, status in rows
                            if status != "baseline_rejected"))
        self.assertEqual(len(module.literal("a" * 4096)), 4 * 4096 + 6)
        self.assertEqual(next(labels for name, _, labels, _ in rows if name == "discussion-negative"), [])
