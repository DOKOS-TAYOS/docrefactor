"""Synthetic projection admission, exact binding and fail-closed regressions."""
from __future__ import annotations

import json
import unittest
from dataclasses import replace

from docrefactor.core import AuditError, SUPPORTED_OPERATIONS
from docrefactor.local_projection import (
    Coverage, Decision, FixtureApproval, FixtureIdentity, FixtureSnapshot,
    MAX_PROJECTION_BYTES, MAX_REVISION, PURPOSE, REPRESENTATION, Sensitivity,
    Signal, confirm_fixture, preview_fixture, project_fixture,
)


class SyntheticProjectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.snapshot = FixtureSnapshot(
            workspace=FixtureIdentity.A, actor=FixtureIdentity.A,
            source=FixtureIdentity.A, runtime=FixtureIdentity.A,
            scope_revision=1, scan_revision=1, evidence_revision=1,
            review_revision=1, policy_revision=1, trust_revision=1,
            authorization_epoch=1, read=Decision.ALLOW, ai=Decision.ALLOW,
            effective_access=Decision.ALLOW, runtime_trust=Decision.ALLOW,
            rights=Decision.ALLOW, coverage=Coverage.COMPLETE,
            sensitivity=Sensitivity.INTERNAL, signal=Signal.OBSERVED,
        )
        self.preview = preview_fixture(self.snapshot)
        self.approval = confirm_fixture(self.snapshot, self.preview.digest, confirm=True)

    def test_exact_projection_contains_only_fixed_fields(self) -> None:
        self.assertEqual(preview_fixture(self.snapshot), self.preview)
        raw = project_fixture(self.snapshot, self.approval)
        self.assertEqual(raw, self.preview.projection)
        self.assertLessEqual(len(raw), MAX_PROJECTION_BYTES)
        self.assertEqual(json.loads(raw), {
            "version": 1, "purpose": PURPOSE, "representation": REPRESENTATION,
            "signal": "observed", "synthetic_only": True,
            "clearance_authorized": False,
        })
        self.assertNotIn(b"fictional_a", raw)
        self.assertNotIn(b"revision", raw)
        self.assertNotIn(b"epoch", raw)
        self.assertNotIn(b"runtime", raw)
        self.assertNotIn("ai", SUPPORTED_OPERATIONS)

    def test_confirmation_is_explicit_and_digest_bound(self) -> None:
        for confirmation, digest in (
            (False, self.preview.digest), (1, self.preview.digest),
            (True, "0" * 64), (True, None),
        ):
            with self.assertRaisesRegex(AuditError, "^fixture_confirmation_required$"):
                confirm_fixture(self.snapshot, digest, confirm=confirmation)
        for approval in (None, self.preview, FixtureApproval("0" * 64),
                         FixtureApproval(1)):
            with self.assertRaisesRegex(AuditError, "^stale_fixture_approval$"):
                project_fixture(self.snapshot, approval)

    def test_every_identity_and_revision_change_invalidates_approval(self) -> None:
        changes = {name: FixtureIdentity.B for name in (
            "workspace", "actor", "source", "runtime",
        )}
        changes.update({name: 2 for name in (
            "scope_revision", "scan_revision", "evidence_revision", "review_revision",
            "policy_revision", "trust_revision", "authorization_epoch",
        )})
        changes["signal"] = Signal.NOT_OBSERVED
        for field, value in changes.items():
            current = replace(self.snapshot, **{field: value})
            with self.subTest(field=field):
                self.assertNotEqual(preview_fixture(current).digest, self.preview.digest)
                with self.assertRaisesRegex(AuditError, "^stale_fixture_approval$"):
                    project_fixture(current, self.approval)

    def test_denial_unknown_and_revocation_are_rechecked(self) -> None:
        for name in ("read", "ai", "effective_access", "runtime_trust", "rights"):
            for decision in (Decision.DENY, Decision.UNKNOWN):
                current = replace(self.snapshot, **{name: decision})
                with self.subTest(name=name, decision=decision):
                    for action in (lambda: preview_fixture(current),
                                   lambda: project_fixture(current, self.approval)):
                        with self.assertRaisesRegex(AuditError, "^fixture_projection_denied$"):
                            action()

    def test_partial_unknown_and_restricted_evidence_abstains(self) -> None:
        for current in (
            replace(self.snapshot, coverage=Coverage.PARTIAL),
            replace(self.snapshot, coverage=Coverage.UNKNOWN),
            replace(self.snapshot, sensitivity=Sensitivity.RESTRICTED),
            replace(self.snapshot, sensitivity=Sensitivity.UNKNOWN),
            replace(self.snapshot, signal=Signal.UNKNOWN),
        ):
            with self.assertRaisesRegex(AuditError, "^fixture_projection_denied$"):
                project_fixture(current, self.approval)

    def test_invalid_types_and_unbounded_revisions_rejected(self) -> None:
        for current in (
            None, {"workspace": "fictional_a"},
            replace(self.snapshot, workspace="fictional_a"),
            replace(self.snapshot, runtime="http://example.invalid"),
            replace(self.snapshot, read="allow"),
            replace(self.snapshot, signal="observed"),
            replace(self.snapshot, scan_revision=True),
            replace(self.snapshot, scan_revision=0),
            replace(self.snapshot, scan_revision=MAX_REVISION + 1),
            replace(self.snapshot, authorization_epoch=1.0),
        ):
            with self.assertRaisesRegex(AuditError, "^invalid_fixture_snapshot$"):
                preview_fixture(current)

    def test_no_observed_signal_never_grants_clearance(self) -> None:
        current = replace(self.snapshot, signal=Signal.NOT_OBSERVED)
        preview = preview_fixture(current)
        approval = confirm_fixture(current, preview.digest, confirm=True)
        result = json.loads(project_fixture(current, approval))
        self.assertEqual(result["signal"], "not_observed")
        self.assertIs(result["clearance_authorized"], False)
        # Regrant with a new epoch cannot reuse a previous approval even if
        # all permissions return to their prior values.
        with self.assertRaisesRegex(AuditError, "^stale_fixture_approval$"):
            project_fixture(replace(current, authorization_epoch=2), approval)
