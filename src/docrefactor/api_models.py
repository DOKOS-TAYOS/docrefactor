"""Strict typed request contracts for the local HTTP API."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .jobs import MAX_BATCH
from .extraction_batch import MAX_ITEMS
from .analytics import MAX_TAXONOMY_RULES
from .taxonomy import NAMING_PATTERNS

class Login(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    token: str = Field(min_length=1, max_length=256)


class StepRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    batch_size: int = Field(default=100, ge=1, le=MAX_BATCH)


class PolicyPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: str = Field(max_length=16)
    kind: str = Field(max_length=16)
    pattern: str = Field(min_length=1, max_length=256)
    root_index: int | None = None


class PolicyApprovalRequest(PolicyPreviewRequest):
    approval_digest: str = Field(min_length=64, max_length=64)
    confirmed: bool


class ExtractionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirmed: bool
    item_id: str = Field(min_length=36, max_length=36)
    root: int = Field(default=0, ge=0)
    scan_id: str | None = Field(default=None, max_length=36)
    max_file_bytes: int = Field(default=1024**2, ge=0, le=1024**2)


class MaterializeDeltaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    base_id: str = Field(min_length=36, max_length=36)
    target_id: str = Field(min_length=36, max_length=36)
    root: int = Field(default=0, ge=0)
    confirmed: bool


class ContextRevisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    root: int = Field(default=0, ge=0)
    key: str = Field(min_length=1, max_length=64)
    category: str = Field(max_length=20)
    statement: str = Field(max_length=1000)
    provenance: str = Field(min_length=1, max_length=300)
    expected_scope: str = Field(min_length=64, max_length=64)
    previous_id: int | None = Field(default=None, ge=1, le=2**53 - 1)
    withdrawn: bool = False
    confirmed: bool


class ContextReentryPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    root: int = Field(default=0, ge=0)
    key: str = Field(min_length=1, max_length=64)
    category: str = Field(max_length=20)
    statement: str = Field(min_length=1, max_length=1000)
    provenance: str = Field(min_length=1, max_length=300)
    expected_scope: str = Field(pattern=r"^[0-9a-f]{64}$")


class ContextReentryApprovalRequest(ContextReentryPreviewRequest):
    approval_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    session_binding: str = Field(pattern=r"^[0-9a-f]{64}$")
    confirmed: bool


class TaxonomyPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    root: int = Field(default=0, ge=0)
    rules: list[Annotated[str, Field(min_length=1, max_length=46)]] = Field(default_factory=list, max_length=MAX_TAXONOMY_RULES)
    naming: list[Annotated[str, Field(min_length=1, max_length=32)]] = Field(default_factory=list, max_length=len(NAMING_PATTERNS))
    withdrawn: bool = False


class TaxonomyApprovalRequest(TaxonomyPreviewRequest):
    approval_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    session_binding: str = Field(pattern=r"^[0-9a-f]{64}$")
    confirmed: bool


class VersionRetirementBinding(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    keep_item_id: str = Field(pattern=r"^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$")
    designation_id: int = Field(ge=1, le=2**53 - 1)
    family_digest: str = Field(pattern=r"^[0-9a-f]{64}$")


class PlanPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    root: int = Field(default=0, ge=0)
    expected_scope: str = Field(pattern=r"^[0-9a-f]{64}$")
    scan_id: str = Field(min_length=36, max_length=36)
    revision_id: int | None = Field(ge=1, le=2**53 - 1)
    previous_id: int | None = Field(default=None, ge=1, le=2**53 - 1)
    targets: list[Annotated[str, Field(min_length=3, max_length=545)]] = Field(max_length=16)
    excluded_item_ids: list[Annotated[str, Field(min_length=36, max_length=36)]] = Field(default_factory=list, max_length=128)
    renames: list[Annotated[str, Field(min_length=38, max_length=157)]] = Field(default_factory=list, max_length=128)
    destinations: list[Annotated[str, Field(min_length=38, max_length=549)]] = Field(default_factory=list, max_length=128)
    manual_moves: list[Annotated[str, Field(min_length=38, max_length=549)]] | None = Field(
        default=None, min_length=1, max_length=128)
    version_retirement: VersionRetirementBinding | None = None
    duplicate_keep_item_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$")
    confirm_duplicate_read: bool = False

    @model_validator(mode="after")
    def check_planning_mode(self) -> PlanPreviewRequest:
        if self.manual_moves is None:
            if self.revision_id is None or not self.targets:
                raise ValueError("taxonomy_plan_requires_revision_and_targets")
        elif self.revision_id is not None or self.targets or self.renames or self.destinations:
            raise ValueError("mixed_placement_modes")
        if self.version_retirement is not None and (self.manual_moves is None or self.excluded_item_ids):
            raise ValueError("invalid_version_retirement_binding")
        if self.duplicate_keep_item_id is not None:
            if (self.manual_moves is None or self.excluded_item_ids or self.version_retirement is not None
                    or not self.confirm_duplicate_read):
                raise ValueError("invalid_duplicate_retirement_binding")
        elif self.confirm_duplicate_read:
            raise ValueError("invalid_duplicate_retirement_binding")
        return self


class PlanSaveRequest(PlanPreviewRequest):
    revision_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    session_binding: str = Field(pattern=r"^[0-9a-f]{64}$")
    confirmed: bool


class PlanInspectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    root: int = Field(default=0, ge=0)
    revision_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    confirmed: bool


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    root: int = Field(default=0, ge=0)
    question: str = Field(min_length=1, max_length=300)
    scan_id: str | None = Field(default=None, max_length=36)
    format: Literal["table", "chart", "graph", "markdown"] | None = None


class EvidenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirmed: bool
    item_id: str = Field(min_length=36, max_length=36)
    root: int = Field(default=0, ge=0)
    scan_id: str | None = Field(default=None, max_length=36)


class SensitivityReviewRequest(EvidenceRequest):
    evidence_digest: str = Field(min_length=64, max_length=64)
    label: str = Field(min_length=2, max_length=2)
    tags: dict[str, str] | None = Field(default=None, max_length=11)
    previous_review_id: int | None = Field(default=None, ge=1, le=2**53 - 1)


class VersionComparisonRequest(EvidenceRequest):
    other_item_id: str = Field(min_length=36, max_length=36)
    family_digest: str = Field(min_length=64, max_length=64)


class VersionDesignationRequest(EvidenceRequest):
    selected_item_id: str = Field(min_length=36, max_length=36)
    approval_digest: str = Field(min_length=64, max_length=64)


class PermissionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirmed: bool
    root: int = Field(default=0, ge=0)
    after: str = Field(default="", max_length=2048)
    limit: int = Field(default=20, ge=1, le=50)
    scan_id: str | None = Field(default=None, max_length=36)


class DuplicateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirmed: bool


HTTP_BATCH_MAX_ITEMS = 96  # Keep the existing 4096-byte request boundary.


class BatchPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    scan_id: str = Field(min_length=36, max_length=36)
    root: int = Field(default=0, ge=0)
    items: list[Annotated[str, Field(min_length=36, max_length=36)]] = Field(min_length=1, max_length=HTTP_BATCH_MAX_ITEMS)


class BatchStartRequest(BatchPreviewRequest):
    approval_digest: str = Field(min_length=64, max_length=64)
    confirmed: bool


class BatchCancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirmed: bool


class BatchStepRequest(BatchCancelRequest):
    expected_ordinal: int = Field(ge=0, lt=MAX_ITEMS)
