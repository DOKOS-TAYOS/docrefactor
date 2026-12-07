"""Pure recovery prerequisite assessment.

This internal contract accepts hypothetical evidence only. It does not collect
evidence, grant authority, open files, persist data, or implement recovery.
"""
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum


class EvidenceState(Enum):
    CONFIRMED = "confirmed"
    DENIED = "denied"
    UNKNOWN = "unknown"
    UNSUPPORTED = "unsupported"
    CONTRADICTORY = "contradictory"


class RecoveryRequirement(Enum):
    PURPOSE = "purpose"
    SOURCE_READ_AUTHORITY = "source_read_authority"
    PERSISTENCE_AUTHORITY = "persistence_authority"
    RETENTION_AUTHORITY = "retention_authority"
    ACTUAL_PRINCIPAL = "actual_principal"
    SOURCE_IDENTITY = "source_identity"
    SOURCE_REVISION = "source_revision"
    STATIC_LOCAL_SCOPE = "static_local_scope"
    SINGLE_LINK_REGULAR_FILES = "single_link_regular_files"
    READ_ONLY_SOURCE = "read_only_source"
    PRIVATE_BACKUP_DESTINATION = "private_backup_destination"
    ISOLATED_RESTORE_DESTINATION = "isolated_restore_destination"
    DESTINATIONS_ABSENT = "destinations_absent"
    DESTINATIONS_DISJOINT = "destinations_disjoint"
    NATIVE_EFFECTIVE_RIGHTS = "native_effective_rights"
    METADATA_PRESERVATION = "metadata_preservation"
    DURABILITY_PROFILE = "durability_profile"
    CAPACITY_AND_LIMITS = "capacity_and_limits"
    TRUSTED_APPROVAL_BINDING = "trusted_approval_binding"


class BindingField(Enum):
    SCOPE = "scope"
    SCAN = "scan"
    POLICY = "policy"
    SELECTION = "selection"
    PRINCIPAL = "principal"
    PURPOSE = "purpose"
    BACKUP_DESTINATION = "backup_destination"
    RESTORE_DESTINATION = "restore_destination"
    METADATA_PROFILE = "metadata_profile"
    LIMITS = "limits"
    RETENTION = "retention"
    PREDECESSOR = "predecessor"


@dataclass(frozen=True)
class RecoveryAssessment:
    """Sanitized reason codes, never an admission or approval token."""

    blockers: tuple[str, ...]

    @property
    def requirements_complete(self) -> bool:
        return not self.blockers

    @property
    def executable(self) -> bool:
        # Even a complete hypothetical set cannot authorize recovery.
        return False


def assess_recovery_requirements(
    evidence: Mapping[RecoveryRequirement, EvidenceState],
    reviewed: Mapping[BindingField, str],
    current: Mapping[BindingField, str],
) -> RecoveryAssessment:
    """Compare exact opaque hypothetical bindings and reject unknown evidence.

    The caller must not interpret confirmed entries as independently verified
    rights. Only fixed field names and reason codes are returned.
    """
    blockers: list[str] = []
    if any(not isinstance(key, RecoveryRequirement) for key in evidence):
        blockers.append("unexpected_evidence_field")
    for requirement in RecoveryRequirement:
        state = evidence.get(requirement, EvidenceState.UNKNOWN)
        if not isinstance(state, EvidenceState):
            blockers.append(f"{requirement.value}:invalid")
        elif state is not EvidenceState.CONFIRMED:
            blockers.append(f"{requirement.value}:{state.value}")

    if any(not isinstance(key, BindingField) for key in reviewed) or any(
        not isinstance(key, BindingField) for key in current
    ):
        blockers.append("unexpected_binding_field")
    for field in BindingField:
        old = reviewed.get(field)
        new = current.get(field)
        if (
            not isinstance(old, str)
            or not isinstance(new, str)
            or not old.strip()
            or not new.strip()
            or len(old) > 256
            or len(new) > 256
        ):
            blockers.append(f"binding_{field.value}:missing_or_invalid")
        elif old != new:
            blockers.append(f"binding_{field.value}:stale")
    return RecoveryAssessment(tuple(blockers))
