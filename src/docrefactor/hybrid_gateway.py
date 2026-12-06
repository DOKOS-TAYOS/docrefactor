"""Closed fictional gateway rehearsal: consent, reservations, and safe caching.

No production data, real provider, endpoint, credentials, network or model.
The SQLite ledger belongs to the isolated rehearsal, not workspace state.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from contextlib import contextmanager, closing
from typing import Iterator

from .core import AuditError
from .local_inference import (
    Scenario, _canonical, _reject_constant, _unique_object, make_request,
    run_mock, validate_result,
)
from .local_projection import (
    Coverage, Decision, FixtureIdentity, FixtureSnapshot, Sensitivity, Signal,
    preview_fixture,
)

VERSION = 1
PROVIDER = "fictional-provider"
MODEL = "fixture-model"
REPRESENTATION = "fixture_attention_v1"
PURPOSE = "fixture_review_attention"
MAX_COST = 8  # Fictional units, not a price or currency.
KNOWN_COST = 2
MAX_BUDGET = 1024
MAX_RESERVATIONS = 128
MAX_RESPONSE = 4096


def capabilities() -> dict:
    return {"default_mode": "model_free", "local_runtime_enabled": False,
            "cloud_enabled": False, "actual_budget": 0, "external_dispatch_enabled": False,
            "automatic_fallback": False, "fixture_gateway_available": True}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fixture(signal: Signal = Signal.OBSERVED) -> FixtureSnapshot:
    return FixtureSnapshot(
        workspace=FixtureIdentity.A, actor=FixtureIdentity.A,
        source=FixtureIdentity.A, runtime=FixtureIdentity.A,
        scope_revision=1, scan_revision=1, evidence_revision=1, review_revision=1,
        policy_revision=1, trust_revision=1, authorization_epoch=1,
        read=Decision.ALLOW, ai=Decision.ALLOW, effective_access=Decision.ALLOW,
        runtime_trust=Decision.ALLOW, rights=Decision.ALLOW,
        coverage=Coverage.COMPLETE, sensitivity=Sensitivity.INTERNAL, signal=signal,
    )


def _proposal(snapshot: FixtureSnapshot, budget: int, epoch: int) -> dict:
    if type(budget) is not int or not 0 <= budget <= MAX_BUDGET:
        raise AuditError("invalid_mock_budget")
    if type(MAX_COST) is not int or not 1 <= MAX_COST <= MAX_BUDGET:
        raise AuditError("mock_price_unknown")
    local = preview_fixture(snapshot)
    # This is a separate, minimal external representation, not the local
    # projection or the identity/revision binding forwarded to the provider.
    payload = {"version": VERSION, "purpose": PURPOSE,
               "representation": REPRESENTATION, "signal": snapshot.signal.value,
               "synthetic_only": True}
    binding = {"version": VERSION, "provider": PROVIDER, "model": MODEL,
               "purpose": PURPOSE, "representation": REPRESENTATION,
               "local_binding_digest": local.digest, "projection_digest": _sha(_canonical(payload)),
               "consent_epoch": epoch, "budget_units": budget, "max_cost_units": MAX_COST}
    return {**binding, "payload": payload, "consent_digest": _sha(_canonical(binding)),
            "synthetic_only": True, "egress_authorized": False}


@contextmanager
def _transaction(db: sqlite3.Connection) -> Iterator[None]:
    if db.in_transaction:
        raise AuditError("mock_transaction_active")
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def initialize(db: sqlite3.Connection) -> None:
    """Create the private mock schema only in a new, empty rehearsal database."""
    with _transaction(db):
        if db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
            raise AuditError("mock_ledger_not_empty")
        db.execute("""CREATE TABLE mock_consent(
            singleton INTEGER PRIMARY KEY CHECK(singleton=1),
            epoch INTEGER NOT NULL, digest TEXT, budget INTEGER NOT NULL CHECK(budget>=0)
        )""")
        db.execute("INSERT INTO mock_consent VALUES(1,0,NULL,0)")
        db.execute("""CREATE TABLE mock_reservations(
            id TEXT PRIMARY KEY, consent_digest TEXT NOT NULL, projection_digest TEXT NOT NULL,
            reserved INTEGER NOT NULL CHECK(reserved>0),
            settled INTEGER CHECK(settled>=0 AND settled<=reserved),
            outcome TEXT, reason TEXT
        )""")


def _state(db: sqlite3.Connection) -> tuple:
    row = db.execute("SELECT epoch,digest,budget FROM mock_consent WHERE singleton=1").fetchone()
    if row is None:
        raise AuditError("invalid_mock_ledger")
    return tuple(row)


def _totals(db: sqlite3.Connection) -> tuple[int, int, int]:
    return tuple(db.execute(
        "SELECT COALESCE(SUM(settled),0), "
        "COALESCE(SUM(CASE WHEN settled IS NULL THEN reserved ELSE 0 END),0), COUNT(*) "
        "FROM mock_reservations"
    ).fetchone())


def status(db: sqlite3.Connection) -> dict:
    row = db.execute(
        "SELECT epoch,digest,budget,COALESCE(SUM(settled),0), "
        "COALESCE(SUM(CASE WHEN settled IS NULL THEN reserved ELSE 0 END),0), COUNT(r.id) "
        "FROM mock_consent c LEFT JOIN mock_reservations r ON 1=1 "
        "WHERE c.singleton=1 GROUP BY c.epoch,c.digest,c.budget"
    ).fetchone()
    if row is None:
        raise AuditError("invalid_mock_ledger")
    epoch, consent, budget, settled, pending, count = row
    return {**capabilities(), "synthetic_only": True, "consent_epoch": epoch,
            "mock_consent_active": consent is not None, "mock_budget_units": budget,
            "mock_settled_units": settled, "mock_pending_units": pending,
            "mock_available_units": budget - settled - pending if consent is not None else 0,
            "mock_reservation_count": count, "actual_cost": 0, "model_calls": 0,
            "external_dispatches": 0, "egress_authorized": False}


def preview(db: sqlite3.Connection, snapshot: FixtureSnapshot, budget: int) -> dict:
    epoch, _, _ = _state(db)
    return _proposal(snapshot, budget, epoch + 1)


def approve(db: sqlite3.Connection, snapshot: FixtureSnapshot, budget: int,
            digest: str, *, confirmed: bool = False) -> dict:
    if confirmed is not True:
        raise AuditError("explicit_mock_consent_required")
    with _transaction(db):
        proposal = preview(db, snapshot, budget)
        if type(digest) is not str or digest != proposal["consent_digest"]:
            raise AuditError("stale_mock_consent_preview")
        settled, pending, _ = _totals(db)
        if budget < settled + pending:
            raise AuditError("mock_budget_below_commitments")
        db.execute("UPDATE mock_consent SET epoch=?,digest=?,budget=? WHERE singleton=1",
                   (proposal["consent_epoch"], digest, budget))
        return {**proposal, "mock_consent_active": True}


def revoke(db: sqlite3.Connection, *, confirmed: bool = False) -> dict:
    if confirmed is not True:
        raise AuditError("explicit_mock_revocation_required")
    with _transaction(db):
        db.execute("UPDATE mock_consent SET epoch=epoch+1,digest=NULL WHERE singleton=1")
        return status(db)


def _admit(db: sqlite3.Connection, snapshot: FixtureSnapshot, digest: str) -> dict:
    epoch, active, budget = _state(db)
    if active is None or type(digest) is not str or active != digest:
        raise AuditError("mock_consent_inactive")
    proposal = _proposal(snapshot, budget, epoch)
    if proposal["consent_digest"] != active:
        raise AuditError("stale_mock_consent")
    return proposal


def _request(payload: dict):
    return make_request(Scenario.CREDENTIAL_SIGNAL if payload["signal"] == "observed" else Scenario.NO_SIGNAL)


def _cached(request, outcome: str, reason: str) -> dict:
    return validate_result(request, _canonical({
        "contract_version": request.contract_version, "request_id": request.request_id,
        "outcome": outcome, "reason": reason,
    })).report()


def _reserve(db: sqlite3.Connection, snapshot: FixtureSnapshot, digest: str) -> tuple[dict, str | None, dict | None]:
    # The reservation is committed BEFORE any mock dispatch. Pending entries
    # are deliberately never replayed, even if a process died before dispatch.
    with _transaction(db):
        proposal = _admit(db, snapshot, digest)
        cache = db.execute(
            "SELECT outcome,reason FROM mock_reservations WHERE consent_digest=? "
            "AND projection_digest=? AND settled IS NOT NULL LIMIT 1",
            (digest, proposal["projection_digest"]),
        ).fetchone()
        if cache is not None:
            return proposal, None, _cached(_request(proposal["payload"]), *cache)
        spent, pending, count = _totals(db)
        if count >= MAX_RESERVATIONS:
            raise AuditError("mock_reservation_limit")
        if proposal["max_cost_units"] > proposal["budget_units"] - spent - pending:
            raise AuditError("mock_budget_exhausted")
        reservation = str(uuid.uuid4())
        db.execute("INSERT INTO mock_reservations VALUES(?,?,?,?,NULL,NULL,NULL)",
                   (reservation, digest, proposal["projection_digest"], proposal["max_cost_units"]))
        return proposal, reservation, None


def _mock_transport(payload: bytes, reservation: str) -> bytes:
    """Fixed in-process receiver of the actual serialized minimal request."""
    value = json.loads(payload)
    request = _request(value)
    suggestion = run_mock(request)
    return _canonical({"version": VERSION, "reservation": reservation,
                       "projection_digest": _sha(payload), "usage_units": KNOWN_COST,
                       "result": {"contract_version": request.contract_version,
                                  "request_id": request.request_id,
                                  "outcome": suggestion.outcome.value,
                                  "reason": suggestion.reason.value}})


def _decode(raw: bytes, proposal: dict, reservation: str) -> tuple[dict, int]:
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_RESPONSE:
        raise AuditError("invalid_mock_response")
    try:
        value = json.loads(raw.decode("utf-8", errors="strict"),
                           object_pairs_hook=_unique_object, parse_constant=_reject_constant)
        if (type(value) is not dict or set(value) != {"version", "reservation", "projection_digest", "usage_units", "result"}
                or type(value["version"]) is not int or value["version"] != VERSION
                or value["reservation"] != reservation
                or value["projection_digest"] != proposal["projection_digest"]):
            raise ValueError
        usage = value["usage_units"]
        if type(usage) is not int or not 0 <= usage <= proposal["max_cost_units"]:
            raise AuditError("mock_usage_unresolved")
        result = validate_result(_request(proposal["payload"]), _canonical(value["result"])).report()
        return result, usage
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise AuditError("invalid_mock_response") from None


def run(db: sqlite3.Connection, snapshot: FixtureSnapshot, digest: str) -> dict:
    proposal, reservation, cached = _reserve(db, snapshot, digest)
    if cached is not None:
        with _transaction(db):
            if _admit(db, snapshot, digest) != proposal:
                raise AuditError("stale_mock_consent")
            return {**status(db), "suggestion": cached, "cache_hit": True, "mock_dispatches": 0}
    # Recheck consent after durable reservation and hold the transaction during
    # the fixed mock call. No external transport or caller adapter is admitted.
    # A failure rolls back only settlement; the committed hold survives.
    with _transaction(db):
        if _admit(db, snapshot, digest) != proposal:
            raise AuditError("stale_mock_consent")
        try:
            raw = _mock_transport(_canonical(proposal["payload"]), reservation)
        except Exception:
            raise AuditError("mock_transport_failed") from None
        result, usage = _decode(raw, proposal, reservation)
        changed = db.execute(
            "UPDATE mock_reservations SET settled=?,outcome=?,reason=? WHERE id=? AND settled IS NULL",
            (usage, result["outcome"], result["reason"], reservation),
        ).rowcount
        if changed != 1:
            raise AuditError("invalid_mock_reservation")
        return {**status(db), "suggestion": result, "cache_hit": False, "mock_dispatches": 1}


def rehearsal(budget: int = 0, digest: str | None = None, *, confirmed: bool = False) -> dict:
    """Fresh in-memory ledger only. No path, source, model or provider argument."""
    with closing(sqlite3.connect(":memory:")) as db:
        initialize(db)
        snapshot = fixture()
        if digest is None and not confirmed:
            return {**status(db), "status": "preview", "proposal": preview(db, snapshot, budget)}
        consent = approve(db, snapshot, budget, digest, confirmed=confirmed)
        first = run(db, snapshot, consent["consent_digest"])
        second = run(db, snapshot, consent["consent_digest"])
        return {**second, "status": "completed", "first_mock_dispatches": first["mock_dispatches"],
                "actual_model_acceptance": False, "ledger_persisted": False}
