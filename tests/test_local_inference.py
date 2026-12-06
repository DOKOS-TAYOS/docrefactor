"""Synthetic-only C2a admission and structured-output negative tests."""
from __future__ import annotations

import json
import unittest
from dataclasses import replace

from docrefactor.core import AuditError
from docrefactor.local_inference import (
    CONTRACT_VERSION, MAX_RESPONSE_BYTES, Outcome, Scenario,
    make_request, run_mock, validate_result,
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
