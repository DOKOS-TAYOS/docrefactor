"""Actual product workflow regressions on existing fictional fixtures."""
from __future__ import annotations

import unittest

from docrefactor.workflow_task_benchmark import evaluate


class WorkflowTaskBenchmarkTests(unittest.TestCase):
    def test_existing_family_and_blocked_planning_workflows(self) -> None:
        result = evaluate()
        self.assertRegex(result["manifest_sha256"], r"^[0-9a-f]{64}$")
        self.assertFalse(result["independent_holdout"])
        self.assertFalse(result["execution_authorized"])
        self.assertFalse(result["human_review_time_measured"])
        self.assertEqual(result["model_calls"], 0)
        family = result["family"]
        self.assertEqual(family["documents"], 24)
        self.assertEqual(family["pairs"], 276)
        for key in ("known_false_family_candidate_preserved", "known_missed_renamed_family_preserved",
                    "explicit_designation_verified", "restricted_partial_refusal_verified",
                    "source_fixture_verified"):
            self.assertTrue(family[key])
        counts = family["actual_product_metrics"]
        self.assertGreater(counts["fp"], 0)
        self.assertGreater(counts["fn"], 0)
        self.assertEqual(sum(counts[key] for key in ("tp", "fp", "fn", "tn", "unknown_truth",
                                                      "abstained_positive", "abstained_negative")), 276)
        plan = result["planning"]
        self.assertEqual(plan["initial_candidates"], 4)
        self.assertEqual(plan["selected_operations"], 4)
        self.assertEqual(plan["actionable_operations"], 0)
        for key in ("collision_review_verified", "immutable_revision_verified", "context_invalidation_verified",
                    "source_fixture_verified"):
            self.assertTrue(plan[key])
