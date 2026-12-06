"""C2a: closed synthetic local-inference contract, not an inference provider.

Only fixed fictional scenarios enter this module. No source/workspace access,
prompts, model loading, network, persistent state or model-defined tools.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import Enum

from .core import AuditError

CONTRACT_VERSION = 1
TASK = "review_attention"
MAX_RESPONSE_BYTES = 4096


class Scenario(str, Enum):
    CREDENTIAL_SIGNAL = "credential_signal"
    AMBIGUOUS = "ambiguous"
    NO_SIGNAL = "no_signal"


class Outcome(str, Enum):
    REVIEW_REQUIRED = "review_required"
    ABSTAIN = "abstain"
    NO_SIGNAL = "no_signal"


class Reason(str, Enum):
    SIGNAL_PRESENT = "signal_present"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    NO_OBSERVED_SIGNAL = "no_observed_signal"


@dataclass(frozen=True)
class SyntheticRequest:
    contract_version: int
    task: str
    scenario: Scenario
    request_id: str


@dataclass(frozen=True)
class SyntheticSuggestion:
    request_id: str
    outcome: Outcome
    reason: Reason

    def report(self) -> dict[str, object]:
        return {
            "contract_version": CONTRACT_VERSION,
            "request_id": self.request_id,
            "outcome": self.outcome.value,
            "reason": self.reason.value,
            "synthetic_only": True,
            "model_calls": 0,
            "requires_human_review": True,
            "complete_coverage": False,
            "clearance_authorized": False,
            "egress_authorized": False,
            "source_writes_authorized": False,
            "eligible_for_removal": False,
            "persisted": False,
        }


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=True,
                      separators=(",", ":"), allow_nan=False).encode("ascii")


def make_request(scenario: Scenario) -> SyntheticRequest:
    # Do not accept arbitrary strings that merely resemble a fixture ID.
    if type(scenario) is not Scenario:
        raise AuditError("invalid_synthetic_scenario")
    payload = {"contract_version": CONTRACT_VERSION, "task": TASK,
               "scenario": scenario.value}
    return SyntheticRequest(CONTRACT_VERSION, TASK, scenario,
                            hashlib.sha256(_canonical(payload)).hexdigest())


def _check_request(request: SyntheticRequest) -> None:
    if (type(request) is not SyntheticRequest
            or type(request.contract_version) is not int
            or type(request.task) is not str
            or type(request.request_id) is not str
            or type(request.scenario) is not Scenario
            or request != make_request(request.scenario)):
        raise AuditError("invalid_synthetic_request")


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_response_key")
        result[key] = value
    return result


def _reject_constant(_: str) -> object:
    raise ValueError("invalid_response_constant")


def validate_result(request: SyntheticRequest, raw: bytes) -> SyntheticSuggestion:
    """Validate a strict, request-bound synthetic response without echoing it."""
    _check_request(request)
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_RESPONSE_BYTES:
        raise AuditError("invalid_synthetic_response_size")
    try:
        value = json.loads(raw.decode("utf-8", errors="strict"),
                           object_pairs_hook=_unique_object,
                           parse_constant=_reject_constant)
        if (type(value) is not dict
                or set(value) != {"contract_version", "request_id", "outcome", "reason"}
                or type(value["contract_version"]) is not int
                or value["contract_version"] != CONTRACT_VERSION
                or type(value["request_id"]) is not str
                or value["request_id"] != request.request_id
                or type(value["outcome"]) is not str
                or type(value["reason"]) is not str):
            raise ValueError("invalid_response_envelope")
        outcome = Outcome(value["outcome"])
        reason = Reason(value["reason"])
        if (outcome, reason) not in {
            (Outcome.REVIEW_REQUIRED, Reason.SIGNAL_PRESENT),
            (Outcome.ABSTAIN, Reason.INSUFFICIENT_EVIDENCE),
            (Outcome.NO_SIGNAL, Reason.NO_OBSERVED_SIGNAL),
        }:
            raise ValueError("inconsistent_response")
    except (ValueError, UnicodeError, RecursionError):
        # Even a decoder exception may contain supplied response data.
        raise AuditError("invalid_synthetic_response") from None
    return SyntheticSuggestion(request.request_id, outcome, reason)


def run_mock(request: SyntheticRequest) -> SyntheticSuggestion:
    """Deterministic trusted in-process test double, with no external action."""
    _check_request(request)
    outcome, reason = {
        Scenario.CREDENTIAL_SIGNAL: (Outcome.REVIEW_REQUIRED, Reason.SIGNAL_PRESENT),
        Scenario.AMBIGUOUS: (Outcome.ABSTAIN, Reason.INSUFFICIENT_EVIDENCE),
        Scenario.NO_SIGNAL: (Outcome.NO_SIGNAL, Reason.NO_OBSERVED_SIGNAL),
    }[request.scenario]
    return validate_result(request, _canonical({
        "contract_version": CONTRACT_VERSION,
        "request_id": request.request_id,
        "outcome": outcome.value,
        "reason": reason.value,
    }))
