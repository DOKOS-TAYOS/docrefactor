"""C2c synthetic admission/projection prototype, not workspace authorization.

Only fictional identities, revisions and closed values are accepted. There is
no source, database, runtime transport, model, persistence or policy grant.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, fields
from enum import Enum

from .core import AuditError
from .local_inference import _canonical

VERSION = 1
MAX_REVISION = 2**63 - 1
PURPOSE = "fixture_review_attention"
REPRESENTATION = "fixture_signal_v1"
MAX_PROJECTION_BYTES = 256


class FixtureIdentity(str, Enum):
    A = "fictional_a"
    B = "fictional_b"


class Decision(str, Enum):
    ALLOW = "allow"
    DENY = "deny"
    UNKNOWN = "unknown"


class Coverage(str, Enum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    UNKNOWN = "unknown"


class Sensitivity(str, Enum):
    INTERNAL = "fictional_internal"
    RESTRICTED = "fictional_restricted"
    UNKNOWN = "unknown"


class Signal(str, Enum):
    OBSERVED = "observed"
    NOT_OBSERVED = "not_observed"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class FixtureSnapshot:
    workspace: FixtureIdentity
    actor: FixtureIdentity
    source: FixtureIdentity
    runtime: FixtureIdentity
    scope_revision: int
    scan_revision: int
    evidence_revision: int
    review_revision: int
    policy_revision: int
    trust_revision: int
    authorization_epoch: int
    read: Decision
    ai: Decision
    effective_access: Decision
    runtime_trust: Decision
    rights: Decision
    coverage: Coverage
    sensitivity: Sensitivity
    signal: Signal


@dataclass(frozen=True)
class FixturePreview:
    digest: str
    projection: bytes


@dataclass(frozen=True)
class FixtureApproval:
    """A synthetic confirmation record; not an authority credential."""
    digest: str


def _check(snapshot: FixtureSnapshot) -> None:
    if type(snapshot) is not FixtureSnapshot:
        raise AuditError("invalid_fixture_snapshot")
    for field in fields(FixtureSnapshot):
        value = getattr(snapshot, field.name)
        if field.name.endswith(("_revision", "_epoch")):
            if type(value) is not int or not 1 <= value <= MAX_REVISION:
                raise AuditError("invalid_fixture_snapshot")
        else:
            expected = {
                "workspace": FixtureIdentity, "actor": FixtureIdentity,
                "source": FixtureIdentity, "runtime": FixtureIdentity,
                "read": Decision, "ai": Decision, "effective_access": Decision,
                "runtime_trust": Decision, "rights": Decision,
                "coverage": Coverage, "sensitivity": Sensitivity, "signal": Signal,
            }[field.name]
            if type(value) is not expected:
                raise AuditError("invalid_fixture_snapshot")
    if any(value is not Decision.ALLOW for value in (
        snapshot.read, snapshot.ai, snapshot.effective_access,
        snapshot.runtime_trust, snapshot.rights,
    )):
        raise AuditError("fixture_projection_denied")
    # Conservative first representation: unknown/partial/restricted abstains.
    if (snapshot.coverage is not Coverage.COMPLETE
            or snapshot.sensitivity is not Sensitivity.INTERNAL
            or snapshot.signal is Signal.UNKNOWN):
        raise AuditError("fixture_projection_denied")


def preview_fixture(snapshot: FixtureSnapshot) -> FixturePreview:
    """Compute an in-memory fictional projection and exact binding, never dispatch."""
    _check(snapshot)
    projection = _canonical({
        "version": VERSION,
        "purpose": PURPOSE,
        "representation": REPRESENTATION,
        "signal": snapshot.signal.value,
        "synthetic_only": True,
        "clearance_authorized": False,
    })
    if len(projection) > MAX_PROJECTION_BYTES:
        raise AuditError("fixture_projection_limit")
    # Identity/revision details bind approval but are excluded from projection.
    binding = {field.name: getattr(snapshot, field.name)
               for field in fields(FixtureSnapshot)}
    digest = hashlib.sha256(_canonical({
        "version": VERSION, "purpose": PURPOSE,
        "representation": REPRESENTATION, "binding": binding,
        "projection_sha256": hashlib.sha256(projection).hexdigest(),
    })).hexdigest()
    return FixturePreview(digest, projection)


def confirm_fixture(snapshot: FixtureSnapshot, expected_digest: str, *,
                    confirm: bool = False) -> FixtureApproval:
    """Explicit synthetic confirmation of the exact current preview."""
    current = preview_fixture(snapshot)
    if (confirm is not True or type(expected_digest) is not str
            or expected_digest != current.digest):
        raise AuditError("fixture_confirmation_required")
    return FixtureApproval(current.digest)


def project_fixture(current: FixtureSnapshot, approval: FixtureApproval) -> bytes:
    """Revalidate against supplied trusted fictional current state before returning.

    Callers are internal trusted test code. This does not establish that a state
    is current, authenticate an actor, or implement an atomic dispatch boundary.
    """
    preview = preview_fixture(current)
    if (type(approval) is not FixtureApproval
            or type(approval.digest) is not str
            or approval.digest != preview.digest):
        raise AuditError("stale_fixture_approval")
    return preview.projection
