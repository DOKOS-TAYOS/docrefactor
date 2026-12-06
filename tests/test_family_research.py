"""Research admission and scoring tests without a candidate install."""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

from docrefactor.family_benchmark import fixtures, lexical_name


@unittest.skipUnless(sys.platform == "linux", "research container targets Linux")
class FamilyResearchTests(unittest.TestCase):
    def test_candidate_uses_same_admission(self) -> None:
        location = Path(__file__).resolve().parents[1] / "research/family/experiment.py"
        spec = importlib.util.spec_from_file_location("family_research", location)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        import itertools
        for a, b in itertools.combinations(fixtures(), 2):
            expected = lexical_name(a, b)
            score = module.candidate_score(a, b, lambda x, y: 50.0)
            self.assertEqual(score, None if expected is None else 0.5)
