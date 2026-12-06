"""C2: closed synthetic local-inference contracts, not an inference provider.

Only fixed fictional scenarios enter this module. No source/workspace access,
prompts, model loading, network, persistent state or model-defined tools.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import Enum
from collections.abc import Callable
from threading import Event
from time import monotonic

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

# C2b: the tool protocol is internal, synthetic-only and separate from C2a.
MAX_TOOL_CALLS = 2
MAX_LOOP_STEPS = MAX_TOOL_CALLS + 1
MAX_LOOP_SECONDS = 5.0


class SyntheticTool(str, Enum):
    SIGNAL = "fixture_signal"
    CONTEXT = "fixture_context"


class FixtureValue(str, Enum):
    PRESENT = "present"
    ABSENT = "absent"
    UNKNOWN = "unknown"
    CONSISTENT = "consistent"
    AMBIGUOUS = "ambiguous"


@dataclass(frozen=True)
class ToolObservation:
    request_id: str
    round_number: int
    tool: SyntheticTool
    value: FixtureValue


@dataclass(frozen=True)
class SyntheticLoopResult:
    suggestion: SyntheticSuggestion
    tool_calls: int
    steps: int


StepAdapter = Callable[[SyntheticRequest, int, tuple[ToolObservation, ...]], bytes]


def _fixture_value(scenario: Scenario, tool: SyntheticTool) -> FixtureValue:
    if tool is SyntheticTool.SIGNAL:
        return {
            Scenario.CREDENTIAL_SIGNAL: FixtureValue.PRESENT,
            Scenario.AMBIGUOUS: FixtureValue.UNKNOWN,
            Scenario.NO_SIGNAL: FixtureValue.ABSENT,
        }[scenario]
    if tool is SyntheticTool.CONTEXT:
        return (FixtureValue.AMBIGUOUS if scenario is Scenario.AMBIGUOUS
                else FixtureValue.CONSISTENT)
    raise AuditError("invalid_synthetic_step")


def _mock_step(request: SyntheticRequest, round_number: int,
               observations: tuple[ToolObservation, ...]) -> bytes:
    envelope: dict[str, object] = {
        "contract_version": CONTRACT_VERSION,
        "request_id": request.request_id,
        "round": round_number,
    }
    observed = {item.tool: item.value for item in observations}
    for tool in SyntheticTool:
        if tool not in observed:
            return _canonical({**envelope, "kind": "tool", "tool": tool.value})
    if observed[SyntheticTool.CONTEXT] is FixtureValue.AMBIGUOUS:
        outcome, reason = Outcome.ABSTAIN, Reason.INSUFFICIENT_EVIDENCE
    elif observed[SyntheticTool.SIGNAL] is FixtureValue.PRESENT:
        outcome, reason = Outcome.REVIEW_REQUIRED, Reason.SIGNAL_PRESENT
    elif observed[SyntheticTool.SIGNAL] is FixtureValue.ABSENT:
        outcome, reason = Outcome.NO_SIGNAL, Reason.NO_OBSERVED_SIGNAL
    else:
        outcome, reason = Outcome.ABSTAIN, Reason.INSUFFICIENT_EVIDENCE
    return _canonical({**envelope, "kind": "result",
                       "outcome": outcome.value, "reason": reason.value})


def _decode_step(request: SyntheticRequest, round_number: int,
                 raw: bytes) -> dict[str, object]:
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_RESPONSE_BYTES:
        raise AuditError("invalid_synthetic_step_size")
    try:
        value = json.loads(raw.decode("utf-8", errors="strict"),
                           object_pairs_hook=_unique_object,
                           parse_constant=_reject_constant)
        if (type(value) is not dict
                or type(value.get("contract_version")) is not int
                or value["contract_version"] != CONTRACT_VERSION
                or type(value.get("request_id")) is not str
                or value["request_id"] != request.request_id
                or type(value.get("round")) is not int
                or value["round"] != round_number
                or type(value.get("kind")) is not str):
            raise ValueError("invalid_step")
        common = {"contract_version", "request_id", "round", "kind"}
        if value["kind"] == "tool":
            if set(value) != common | {"tool"} or type(value["tool"]) is not str:
                raise ValueError("invalid_step")
            SyntheticTool(value["tool"])
        elif value["kind"] == "result":
            if (set(value) != common | {"outcome", "reason"}
                    or type(value["outcome"]) is not str
                    or type(value["reason"]) is not str):
                raise ValueError("invalid_step")
        else:
            raise ValueError("invalid_step")
    except (ValueError, UnicodeError, RecursionError):
        raise AuditError("invalid_synthetic_step") from None
    return value


def _run_tool_loop(request: SyntheticRequest, *, adapter: StepAdapter,
                   cancelled: Callable[[], bool],
                   clock: Callable[[], float]) -> SyntheticLoopResult:
    """Trusted test-double injection only; not a sandbox or transport."""
    _check_request(request)
    deadline = clock() + MAX_LOOP_SECONDS
    observations: tuple[ToolObservation, ...] = ()

    def guard() -> None:
        if cancelled():
            raise AuditError("synthetic_loop_cancelled")
        if clock() >= deadline:
            raise AuditError("synthetic_loop_deadline")

    for round_number in range(1, MAX_LOOP_STEPS + 1):
        guard()
        try:
            raw = adapter(request, round_number, observations)
        except Exception:
            # Do not expose exception messages or arbitrary response data.
            raise AuditError("synthetic_adapter_failed") from None
        guard()
        step = _decode_step(request, round_number, raw)
        guard()
        if step["kind"] == "tool":
            tool = SyntheticTool(step["tool"])
            if (len(observations) >= MAX_TOOL_CALLS
                    or any(item.tool is tool for item in observations)):
                raise AuditError("synthetic_tool_limit")
            observation = ToolObservation(request.request_id, round_number, tool,
                                          _fixture_value(request.scenario, tool))
            guard()
            observations += (observation,)
            continue
        if len(observations) != MAX_TOOL_CALLS:
            raise AuditError("synthetic_evidence_incomplete")
        suggestion = validate_result(request, _canonical({
            key: step[key] for key in ("contract_version", "request_id", "outcome", "reason")
        }))
        guard()
        return SyntheticLoopResult(suggestion, len(observations), round_number)
    raise AuditError("synthetic_loop_limit")


def run_mock_tool_loop(request: SyntheticRequest, *,
                       cancellation: Event | None = None) -> SyntheticLoopResult:
    """Execute the fixed fixture-only mock, never a real model or workspace."""
    return _run_tool_loop(request, adapter=_mock_step,
                          cancelled=cancellation.is_set if cancellation is not None else lambda: False,
                          clock=monotonic)
