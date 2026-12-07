import unittest

from docrefactor.recovery_admission import (
    BindingField,
    EvidenceState,
    RecoveryRequirement,
    assess_recovery_requirements,
)


class RecoveryAdmissionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.evidence = {
            field: EvidenceState.CONFIRMED for field in RecoveryRequirement
        }
        self.binding = {field: "fictional-" + field.value for field in BindingField}

    def test_complete_hypothetical_requirements_never_authorize_execution(self) -> None:
        result = assess_recovery_requirements(
            self.evidence, self.binding, self.binding
        )
        self.assertTrue(result.requirements_complete)
        self.assertFalse(result.executable)
        self.assertEqual(result.blockers, ())

    def test_each_missing_or_nonconfirmed_requirement_blocks(self) -> None:
        for field in RecoveryRequirement:
            for state in EvidenceState:
                if state is EvidenceState.CONFIRMED:
                    continue
                with self.subTest(field=field, state=state):
                    evidence = dict(self.evidence)
                    evidence[field] = state
                    result = assess_recovery_requirements(
                        evidence, self.binding, self.binding
                    )
                    self.assertFalse(result.requirements_complete)
                    self.assertFalse(result.executable)
                    self.assertEqual(result.blockers, (f"{field.value}:{state.value}",))
            with self.subTest(missing=field):
                evidence = dict(self.evidence)
                del evidence[field]
                result = assess_recovery_requirements(
                    evidence, self.binding, self.binding
                )
                self.assertEqual(result.blockers, (f"{field.value}:unknown",))
                self.assertFalse(result.executable)

    def test_each_binding_change_or_omission_blocks(self) -> None:
        for field in BindingField:
            for value in ("fictional-changed", "", " ", "x" * 257):
                with self.subTest(field=field, value=value[:20]):
                    current = dict(self.binding)
                    current[field] = value
                    result = assess_recovery_requirements(
                        self.evidence, self.binding, current
                    )
                    self.assertFalse(result.requirements_complete)
                    self.assertFalse(result.executable)
                    reason = "stale" if value == "fictional-changed" else "missing_or_invalid"
                    self.assertEqual(result.blockers, (f"binding_{field.value}:{reason}",))
            for side in ("reviewed", "current"):
                with self.subTest(field=field, missing=side):
                    incomplete = dict(self.binding)
                    del incomplete[field]
                    result = assess_recovery_requirements(
                        self.evidence,
                        incomplete if side == "reviewed" else self.binding,
                        incomplete if side == "current" else self.binding,
                    )
                    self.assertFalse(result.requirements_complete)
                    self.assertFalse(result.executable)
                    self.assertEqual(
                        result.blockers, (f"binding_{field.value}:missing_or_invalid",)
                    )

    def test_invalid_evidence_does_not_coerce_truthy_values(self) -> None:
        for value in (True, "confirmed", 1, None):
            with self.subTest(value=value):
                evidence = dict(self.evidence)
                evidence[RecoveryRequirement.PERSISTENCE_AUTHORITY] = value
                result = assess_recovery_requirements(
                    evidence, self.binding, self.binding
                )
                self.assertEqual(result.blockers, ("persistence_authority:invalid",))
                self.assertFalse(result.executable)

    def test_unexpected_fields_and_reason_codes_do_not_echo_input(self) -> None:
        evidence = dict(self.evidence)
        evidence["fictional-private-evidence"] = EvidenceState.CONFIRMED
        current = dict(self.binding)
        current["fictional-private-binding"] = "fictional-private-value"
        current[BindingField.POLICY] = "fictional-private-policy"
        result = assess_recovery_requirements(evidence, self.binding, current)
        self.assertEqual(
            result.blockers,
            ("unexpected_evidence_field", "unexpected_binding_field", "binding_policy:stale"),
        )
        self.assertNotIn("fictional-private", repr(result))
        self.assertFalse(result.executable)

    def test_empty_input_is_blocked_and_order_is_deterministic(self) -> None:
        result = assess_recovery_requirements({}, {}, {})
        self.assertEqual(
            len(result.blockers), len(RecoveryRequirement) + len(BindingField)
        )
        self.assertFalse(result.executable)
        reversed_evidence = dict(reversed(list(self.evidence.items())))
        reversed_binding = dict(reversed(list(self.binding.items())))
        self.assertEqual(
            assess_recovery_requirements(
                reversed_evidence, reversed_binding, self.binding
            ),
            assess_recovery_requirements(self.evidence, self.binding, self.binding),
        )
