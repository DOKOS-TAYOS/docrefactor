"""Synthetic-only C2 admission and structured-output negative tests."""
from __future__ import annotations

import json
import unittest
from dataclasses import replace
from threading import Event

from docrefactor.core import AuditError
from docrefactor.local_inference import (
    CONTRACT_VERSION, MAX_RESPONSE_BYTES, Outcome, Scenario,
    make_request, run_mock, validate_result,
    MAX_TOOL_CALLS, MAX_LOOP_STEPS, MAX_LOOP_SECONDS, FixtureValue,
    StepAdapter, SyntheticLoopResult, SyntheticRequest, SyntheticTool,
    ToolObservation, _mock_step, _run_tool_loop, run_mock_tool_loop,
)


class SyntheticLocalInferenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.request = make_request(Scenario.CREDENTIAL_SIGNAL)
        self.value = {
            "contract_version": CONTRACT_VERSION,
            "request_id": self.request.request_id,
            "outcome": "review_required",
            "reason": "signal_present",
        }

    def encode(self, value: object) -> bytes:
        return json.dumps(value, ensure_ascii=True).encode("ascii")

    def test_closed_request_and_stable_binding(self) -> None:
        self.assertEqual(self.request, make_request(Scenario.CREDENTIAL_SIGNAL))
        self.assertEqual(len({make_request(s).request_id for s in Scenario}), len(Scenario))
        for value in ("credential_signal", "arbitrary prompt", None, True):
            with self.subTest(value=value), self.assertRaisesRegex(AuditError, "invalid_synthetic_scenario"):
                make_request(value)
        for request in (replace(self.request, task="other"),
                        replace(self.request, contract_version=True),
                        replace(self.request, request_id="0" * 64),
                        replace(self.request, scenario=Scenario.NO_SIGNAL)):
            with self.assertRaisesRegex(AuditError, "invalid_synthetic_request"):
                run_mock(request)

    def test_all_mock_outcomes_never_grant_authority(self) -> None:
        expected = (Outcome.REVIEW_REQUIRED, Outcome.ABSTAIN, Outcome.NO_SIGNAL)
        for scenario, outcome in zip(Scenario, expected, strict=True):
            suggestion = run_mock(make_request(scenario))
            self.assertEqual(suggestion.outcome, outcome)
            report = suggestion.report()
            self.assertTrue(report["synthetic_only"])
            self.assertTrue(report["requires_human_review"])
            self.assertEqual(report["model_calls"], 0)
            for key in ("complete_coverage", "clearance_authorized", "egress_authorized",
                        "source_writes_authorized", "eligible_for_removal", "persisted"):
                self.assertIs(report[key], False)

    def test_strict_envelope_and_wrong_binding(self) -> None:
        self.assertEqual(validate_result(self.request, self.encode(self.value)),
                         run_mock(self.request))
        for value in (
            {**self.value, "tool": "shell"},
            {**self.value, "clearance_authorized": True},
            {**self.value, "request_id": make_request(Scenario.AMBIGUOUS).request_id},
            {**self.value, "contract_version": True},
            {**self.value, "outcome": "S0"},
            {**self.value, "reason": "insufficient_evidence"},
            {**self.value, "reason": ["signal_present"]},
            {key: value for key, value in self.value.items() if key != "reason"},
            [],
        ):
            with self.subTest(value=value), self.assertRaisesRegex(AuditError, "^invalid_synthetic_response$"):
                validate_result(self.request, self.encode(value))

    def test_invalid_bytes_and_no_raw_error_echo(self) -> None:
        duplicate = self.encode(self.value)[:-1] + b', "outcome": "no_signal"}'
        for raw in (b"\xff", b"not-json fictional-secret", duplicate,
                    b'{"value":NaN}', b"[" * 1500 + b"]" * 1500,
                    b"\xef\xbb\xbf" + self.encode(self.value)):
            with self.assertRaisesRegex(AuditError, "^invalid_synthetic_response$"):
                validate_result(self.request, raw)
        for raw in (b"", b"x" * (MAX_RESPONSE_BYTES + 1), "not bytes", bytearray(b"{}")):
            with self.assertRaisesRegex(AuditError, "^invalid_synthetic_response_size$"):
                validate_result(self.request, raw)


class SyntheticToolLoopTests(unittest.TestCase):
    def setUp(self) -> None:
        self.request = make_request(Scenario.CREDENTIAL_SIGNAL)
        self.calls: list[int] = []

    def step(self, round_number: int, **fields: object) -> bytes:
        return json.dumps({"contract_version": CONTRACT_VERSION,
                           "request_id": self.request.request_id,
                           "round": round_number, **fields}).encode("ascii")

    def execute(self, adapter: StepAdapter) -> SyntheticLoopResult:
        return _run_tool_loop(self.request, adapter=adapter,
                              cancelled=lambda: False, clock=lambda: 0.0)

    def test_fixed_mock_matches_baseline_and_has_no_authority(self) -> None:
        for scenario in Scenario:
            request = make_request(scenario)
            result = run_mock_tool_loop(request)
            self.assertEqual(result.suggestion, run_mock(request))
            self.assertEqual(result.tool_calls, MAX_TOOL_CALLS)
            self.assertEqual(result.steps, MAX_LOOP_STEPS)
            self.assertFalse(result.suggestion.report()["clearance_authorized"])
            self.assertEqual(result.suggestion.report()["model_calls"], 0)

    def test_observations_are_closed_and_bound_to_request_and_round(self) -> None:
        def adapter(request: SyntheticRequest, round_number: int,
                    observations: tuple[ToolObservation, ...]) -> bytes:
            self.calls.append(round_number)
            self.assertEqual(request, self.request)
            self.assertEqual(len(observations), round_number - 1)
            for index, item in enumerate(observations, 1):
                self.assertEqual(item.request_id, request.request_id)
                self.assertEqual(item.round_number, index)
            if observations:
                self.assertEqual(observations[0].tool, SyntheticTool.SIGNAL)
                self.assertEqual(observations[0].value, FixtureValue.PRESENT)
            return _mock_step(request, round_number, observations)

        self.assertEqual(self.execute(adapter).suggestion, run_mock(self.request))
        self.assertEqual(self.calls, [1, 2, 3])

    def test_rejects_unknown_extra_wrong_round_or_cross_request(self) -> None:
        for raw in (
            self.step(1, kind="tool", tool="shell"),
            self.step(1, kind="tool", tool="fixture_signal", path="fictional"),
            self.step(2, kind="tool", tool="fixture_signal"),
            self.step(True, kind="tool", tool="fixture_signal"),
            self.step(1, kind="tool", tool="fixture_signal", request_id="other"),
            self.step(1, kind="tool", tool="fixture_signal", contract_version=True),
            self.step(1, kind="execute", tool="fixture_signal"),
            b'{"round":1,"round":2}',
            b'{"kind":NaN}',
            b"fictional-secret",
            b"\xff",
        ):
            with self.subTest(raw=raw), self.assertRaisesRegex(AuditError, "^invalid_synthetic_step$"):
                self.execute(lambda request, round_number, observations: raw)

    def test_size_limits_apply_on_each_step(self) -> None:
        for raw in (b"", b"x" * (MAX_RESPONSE_BYTES + 1), bytearray(b"{}")):
            with self.assertRaisesRegex(AuditError, "^invalid_synthetic_step_size$"):
                self.execute(lambda request, round_number, observations: raw)

        def adapter(request: SyntheticRequest, round_number: int,
                    observations: tuple[ToolObservation, ...]) -> bytes:
            if round_number == 2:
                return b"x" * (MAX_RESPONSE_BYTES + 1)
            return _mock_step(request, round_number, observations)

        with self.assertRaisesRegex(AuditError, "^invalid_synthetic_step_size$"):
            self.execute(adapter)

    def test_duplicate_tool_and_premature_result_are_rejected(self) -> None:
        def repeated(request: SyntheticRequest, round_number: int,
                     observations: tuple[ToolObservation, ...]) -> bytes:
            self.calls.append(round_number)
            return self.step(round_number, kind="tool", tool="fixture_signal")

        with self.assertRaisesRegex(AuditError, "^synthetic_tool_limit$"):
            self.execute(repeated)
        self.assertEqual(self.calls, [1, 2])
        with self.assertRaisesRegex(AuditError, "^synthetic_evidence_incomplete$"):
            self.execute(lambda request, round_number, observations: self.step(
                round_number, kind="result", outcome="no_signal", reason="no_observed_signal"))

    def test_terminal_step_rejects_extra_tool_and_malformed_result(self) -> None:
        for fields, error in (
            ({"kind": "tool", "tool": "fixture_signal"}, "synthetic_tool_limit"),
            ({"kind": "result", "outcome": ["no_signal"], "reason": "no_observed_signal"},
             "invalid_synthetic_step"),
            ({"kind": "result", "outcome": "no_signal", "reason": {"secret": "fictional"}},
             "invalid_synthetic_step"),
            ({"kind": "result", "outcome": "no_signal", "reason": "signal_present"},
             "invalid_synthetic_response"),
            ({"kind": "result", "outcome": "no_signal", "reason": "no_observed_signal",
              "clearance_authorized": True}, "invalid_synthetic_step"),
        ):
            self.calls.clear()

            def adapter(request: SyntheticRequest, round_number: int,
                        observations: tuple[ToolObservation, ...]) -> bytes:
                self.calls.append(round_number)
                if round_number == MAX_LOOP_STEPS:
                    return self.step(round_number, **fields)
                return _mock_step(request, round_number, observations)

            with self.assertRaisesRegex(AuditError, "^" + error + "$"):
                self.execute(adapter)
            self.assertEqual(self.calls, [1, 2, 3])

    def test_cancellation_before_and_after_adapter(self) -> None:
        cancellation = Event()
        cancellation.set()
        with self.assertRaisesRegex(AuditError, "^synthetic_loop_cancelled$"):
            run_mock_tool_loop(self.request, cancellation=cancellation)
        cancellation.clear()

        def adapter(request: SyntheticRequest, round_number: int,
                    observations: tuple[ToolObservation, ...]) -> bytes:
            self.calls.append(round_number)
            cancellation.set()
            return _mock_step(request, round_number, observations)

        with self.assertRaisesRegex(AuditError, "^synthetic_loop_cancelled$"):
            _run_tool_loop(self.request, adapter=adapter, cancelled=cancellation.is_set,
                           clock=lambda: 0.0)
        self.assertEqual(self.calls, [1])

    def test_elapsed_deadline_before_dispatch_and_after_return(self) -> None:
        ticks = iter((0.0, MAX_LOOP_SECONDS))
        with self.assertRaisesRegex(AuditError, "^synthetic_loop_deadline$"):
            _run_tool_loop(self.request, adapter=_mock_step, cancelled=lambda: False,
                           clock=lambda: next(ticks))
        now = 0.0

        def adapter(request: SyntheticRequest, round_number: int,
                    observations: tuple[ToolObservation, ...]) -> bytes:
            nonlocal now
            self.calls.append(round_number)
            now = MAX_LOOP_SECONDS
            return _mock_step(request, round_number, observations)

        with self.assertRaisesRegex(AuditError, "^synthetic_loop_deadline$"):
            _run_tool_loop(self.request, adapter=adapter, cancelled=lambda: False,
                           clock=lambda: now)
        self.assertEqual(self.calls, [1])

    def test_adapter_exception_is_sanitized_and_not_retried(self) -> None:
        def adapter(request: SyntheticRequest, round_number: int,
                    observations: tuple[ToolObservation, ...]) -> bytes:
            self.calls.append(round_number)
            raise RuntimeError("fictional-secret")

        with self.assertRaisesRegex(AuditError, "^synthetic_adapter_failed$"):
            self.execute(adapter)
        self.assertEqual(self.calls, [1])
