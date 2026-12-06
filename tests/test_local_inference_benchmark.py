"""Acceptance for the closed synthetic benchmark; no wall-clock threshold."""
from __future__ import annotations

import json
import unittest

from docrefactor.local_inference import (
    Outcome, Reason, Scenario, SyntheticRequest, SyntheticSuggestion,
)
from docrefactor.local_inference_benchmark import (
    BATCH_REPEATS, CASES, TIMING_SAMPLES, _quality, evaluate,
)


class SyntheticInferenceBenchmarkTests(unittest.TestCase):
    def test_labels_cover_closed_scenarios_once(self) -> None:
        self.assertEqual(len(CASES), len(Scenario))
        self.assertEqual({case.scenario for case in CASES}, set(Scenario))
        self.assertEqual(len({case.case_id for case in CASES}), len(CASES))
        self.assertEqual({case.expected_outcome for case in CASES}, set(Outcome))

    def test_metrics_distinguish_incorrect_suggestion_and_abstention(self) -> None:
        def always_abstain(request: SyntheticRequest) -> SyntheticSuggestion:
            return SyntheticSuggestion(request.request_id, Outcome.ABSTAIN,
                                       Reason.INSUFFICIENT_EVIDENCE)

        quality = _quality(always_abstain)
        self.assertEqual(quality["exact_matches"], 1)
        self.assertEqual(quality["reason_matches"], 1)
        self.assertEqual(quality["abstained"], 3)
        self.assertEqual(quality["review_required"], 0)
        self.assertEqual(quality["unsafe_authority_reports"], 0)
        self.assertEqual(quality["outcome_confusion"]["review_required"]["abstain"], 1)

    def test_fixed_comparison_and_measured_timing(self) -> None:
        report = evaluate()
        self.assertTrue(report["synthetic_only"])
        self.assertEqual(report["model_calls"], 0)
        self.assertFalse(report["model_accuracy_measured"])
        self.assertFalse(report["human_review_time_measured"])
        self.assertEqual(report["quality_case_count"], 3)
        expected = report["quality"]["direct_baseline"]
        self.assertEqual(expected, report["quality"]["fixture_tool_loop"])
        self.assertEqual(expected["exact_matches"], 3)
        self.assertEqual(expected["reason_matches"], 3)
        self.assertEqual(expected["review_required"], 1)
        self.assertEqual(expected["abstained"], 1)
        self.assertEqual(expected["unsafe_authority_reports"], 0)
        for label in Outcome:
            self.assertEqual(expected["outcome_confusion"][label.value][label.value], 1)
        for timing in report["timing"].values():
            self.assertEqual(len(timing["batch_elapsed_ns"]), TIMING_SAMPLES)
            self.assertEqual(timing["timed_requests"],
                             len(CASES) * BATCH_REPEATS * TIMING_SAMPLES)
            self.assertTrue(all(value >= 0 for value in timing["batch_elapsed_ns"]))
            self.assertGreaterEqual(timing["median_ns_per_request"], 0)
        print("C2_SYNTHETIC_BENCHMARK " + json.dumps(report, sort_keys=True, allow_nan=False))
