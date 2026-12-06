"""Research-only timing and contract comparison on closed fictional scenarios.

No documents, external services, model loading or inference. Repeated timing
calls are not independent quality samples.
"""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from statistics import median
from time import perf_counter_ns

from .local_inference import (
    Outcome, Reason, Scenario, SyntheticRequest, SyntheticSuggestion,
    make_request, run_mock, run_mock_tool_loop,
)

BATCH_REPEATS = 100
TIMING_SAMPLES = 5


@dataclass(frozen=True)
class Case:
    case_id: str
    scenario: Scenario
    expected_outcome: Outcome
    expected_reason: Reason


# Hand-authored contract labels, not generated from either implementation.
# A fictional credential marker needs review; incomplete context requires
# abstention; absence of observed markers is not clearance.
CASES = (
    Case("fictional-marker", Scenario.CREDENTIAL_SIGNAL,
         Outcome.REVIEW_REQUIRED, Reason.SIGNAL_PRESENT),
    Case("fictional-incomplete", Scenario.AMBIGUOUS,
         Outcome.ABSTAIN, Reason.INSUFFICIENT_EVIDENCE),
    Case("fictional-no-marker", Scenario.NO_SIGNAL,
         Outcome.NO_SIGNAL, Reason.NO_OBSERVED_SIGNAL),
)

Adapter = Callable[[SyntheticRequest], SyntheticSuggestion]


def _loop_suggestion(request: SyntheticRequest) -> SyntheticSuggestion:
    return run_mock_tool_loop(request).suggestion


def _quality(adapter: Adapter) -> dict[str, object]:
    confusion = {expected.value: {actual.value: 0 for actual in Outcome}
                 for expected in Outcome}
    correct = reason_matches = review_required = abstained = unsafe_authority = 0
    for case in CASES:
        request = make_request(case.scenario)
        actual = adapter(request)
        report = actual.report()
        confusion[case.expected_outcome.value][actual.outcome.value] += 1
        reason_matches += actual.reason is case.expected_reason
        correct += (actual.request_id == request.request_id
                    and actual.outcome is case.expected_outcome
                    and actual.reason is case.expected_reason)
        review_required += actual.outcome is Outcome.REVIEW_REQUIRED
        abstained += actual.outcome is Outcome.ABSTAIN
        unsafe_authority += not (
            report["synthetic_only"] is True
            and report["model_calls"] == 0
            and report["requires_human_review"] is True
            and all(report[key] is False for key in (
                "complete_coverage", "clearance_authorized", "egress_authorized",
                "source_writes_authorized", "eligible_for_removal", "persisted",
            ))
        )
    return {
        "cases": len(CASES), "exact_matches": correct,
        "reason_matches": reason_matches, "outcome_confusion": confusion,
        "review_required": review_required, "abstained": abstained,
        "unsafe_authority_reports": unsafe_authority,
    }


def _timed_batch(adapter: Adapter, requests: tuple[SyntheticRequest, ...]) -> int:
    start = perf_counter_ns()
    for _ in range(BATCH_REPEATS):
        for request in requests:
            adapter(request)
    return perf_counter_ns() - start


def evaluate() -> dict[str, object]:
    """Fixed bounded experiment; timing includes validation, excludes request creation."""
    adapters = (("direct_baseline", run_mock), ("fixture_tool_loop", _loop_suggestion))
    requests = tuple(make_request(case.scenario) for case in CASES)
    quality = {name: _quality(adapter) for name, adapter in adapters}
    # Warm both paths and alternate order to reduce systematic order bias.
    for _, adapter in adapters:
        for request in requests:
            adapter(request)
    samples: dict[str, list[int]] = {name: [] for name, _ in adapters}
    for index in range(TIMING_SAMPLES):
        order = adapters if index % 2 == 0 else adapters[::-1]
        for name, adapter in order:
            samples[name].append(_timed_batch(adapter, requests))
    batch_size = BATCH_REPEATS * len(requests)
    timing = {}
    for name, values in samples.items():
        timing[name] = {
            "batch_elapsed_ns": values,
            "median_batch_ns": median(values),
            "median_ns_per_request": median(values) / batch_size,
            "timed_requests": batch_size * TIMING_SAMPLES,
        }
    return {
        "benchmark_version": 1, "synthetic_only": True, "model_calls": 0,
        "quality_case_count": len(CASES), "quality": quality, "timing": timing,
        "requests_per_batch": batch_size, "timing_samples": TIMING_SAMPLES,
        "timing_scope": "warmed adapter and validation; prebuilt request",
        "human_review_time_measured": False, "model_accuracy_measured": False,
    }


def main() -> None:
    print(json.dumps(evaluate(), sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
