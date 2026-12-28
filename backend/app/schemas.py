"""Pydantic request/response schemas."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

# ---- Engagements ----


class EngagementCreate(BaseModel):
    client_label: str
    period: str | None = None
    auditor: str | None = None


class RunConfigIn(BaseModel):
    """A saved per-control run-config body (FR-0.4 persistence). The shape is the
    same as the per-run config bodies — ``{"restoration_lookback_days": 14}``,
    ``{"sla_thresholds": {"P1": 4}}``, ``{"incompatible_roles": [["A","B"]]}``.
    An empty dict clears the saved override."""

    config: dict = Field(default_factory=dict)


class EngagementOut(BaseModel):
    id: str
    client_label: str
    period: str | None = None
    auditor: str | None = None
    run_configs: dict = {}  # control_id -> saved run-config body (FR-0.4 persistence)
    created_at: datetime
    updated_at: datetime
    model_config = {"from_attributes": True}


# ---- Extracts ----


class ExtractOut(BaseModel):
    id: str
    engagement_id: str
    module: str
    source_system: str
    filename: str
    file_hash: str
    row_count: int
    column_mapping: dict | None = None
    is_mapped: bool
    uploaded_at: datetime
    model_config = {"from_attributes": True}


class ExtractPreview(BaseModel):
    extract_id: str
    filename: str
    file_hash: str
    row_count: int
    detected_columns: list[str]
    preview_rows: list[dict[str, Any]]  # first N rows as list of dicts
    canonical_schema: dict[str, str]  # canonical_name -> description (for the mapper UI)


class ColumnMappingIn(BaseModel):
    """canonical_name -> source column name"""

    column_mapping: dict[str, str]


# ---- Exceptions ----


class ExceptionOut(BaseModel):
    id: str
    engagement_id: str
    control_id: str
    rule_id: str
    exception_type: str
    severity: str
    status: str
    evidence_rows: dict
    evidence_refs: list[dict]
    summary: dict
    created_at: datetime
    remediations: list["RemediationActionOut"] = []
    model_config = {"from_attributes": True}


class RunResult(BaseModel):
    engagement_id: str
    control_id: str
    exceptions_created: int
    exceptions: list[ExceptionOut]
    # Optional deterministic metrics surfaced by a control (e.g. Test 3.1
    # per-system backup completeness percentage — FR-3.1.3). Empty for controls
    # that produce no aggregate metric.
    metrics: dict[str, Any] = {}


# ---- Run config (optional per-run overrides) ----
# SRS FR-0.4 / per-test config FRs. Each run endpoint accepts one of these as an
# OPTIONAL JSON body; omitting it (or leaving fields null) keeps the dataclass
# defaults. This is per-run tuning, not persisted config (FR-0.4 persistence is
# future work). Only the tests with genuinely tunable thresholds expose a body.


class Test22RunConfig(BaseModel):
    """Test 2.2 — extra incompatible-role pairs beyond the SOD_MATRIX extract.

    Each pair is ``[role_a, role_b]``; order-insensitive. The SOD_MATRIX extract
    (when uploaded) adds to this set rather than replacing it.
    """

    __test__ = False  # tell pytest this is not a test class (name starts with "Test")
    incompatible_roles: list[list[str]] | None = Field(
        default=None,
        description='Extra incompatible (requester, approver) role pairs, e.g. [["Developer","Release Manager"]]',
    )


class Test31RunConfig(BaseModel):
    """Test 3.1 — restoration-test staleness window in days (FR-3.1.2(b))."""

    __test__ = False
    restoration_lookback_days: int | None = Field(
        default=None,
        ge=1,
        description="A restoration test older than this many days flags as stale (default 30).",
    )


class Test32RunConfig(BaseModel):
    """Test 3.2 — SLA thresholds in hours per priority category (FR-3.2.2).

    Overrides the config defaults; an uploaded SLA_MATRIX extract in turn
    overrides these per-priority values.
    """

    __test__ = False
    sla_thresholds: dict[str, float] | None = Field(
        default=None,
        description='Priority -> SLA hours, e.g. {"P1": 4, "P2": 24, "P3": 72}.',
    )


# ---- Findings ----


class FindingDraft(BaseModel):
    observation: str = ""
    risk: str = ""
    root_cause: str = ""
    recommendation: str = ""
    source: str = "LLM"
    model: str | None = None
    note: str | None = None  # e.g. graceful-degradation message


class FindingOut(BaseModel):
    id: str
    exception_id: str
    observation: str
    risk: str
    root_cause: str
    recommendation: str
    source: str
    model: str | None
    status: str
    auditor: str | None
    created_at: datetime
    updated_at: datetime
    model_config = {"from_attributes": True}


class FindingUpdate(BaseModel):
    observation: str | None = None
    risk: str | None = None
    root_cause: str | None = None
    recommendation: str | None = None
    status: str | None = Field(default=None, description="draft | accepted | rejected")
    auditor: str | None = None


# ---- Health ----


class HealthOut(BaseModel):
    status: str
    database: str
    ollama_base_url: str
    ollama_model: str
    # Model reachability probe (NFR-R3 visibility). `model_reachable` is False
    # when the configured Ollama provider is down — narratives then fall back to
    # blank manual drafts. `model_provider` is "local" (keyless Ollama runtime)
    # or "ollama-cloud" (hosted, OpenAI-compatible).
    model_reachable: bool = False
    model_provider: str = "local"


# ---- Remediation ----


class RemediationIn(BaseModel):
    """Attach an ARF reference (control 1.1) or a written justification
    (controls 1.3 / 1.5) to an exception, closing it with an audit-trail entry."""

    action_type: str = Field(description="access_request_ref | justification")
    ref_value: str = Field(description="ARF reference or justification text")
    reviewer: str
    note: str | None = None


class RemediationActionOut(BaseModel):
    id: str
    exception_id: str
    action_type: str
    ref_value: str
    reviewer: str
    note: str | None = None
    created_at: datetime
    model_config = {"from_attributes": True}


class RemediationOut(BaseModel):
    remediation: RemediationActionOut
    exception_status: str


# ---- Module 4 — IT Dependencies (AI-assisted document review) ----


class DependencyDraft(BaseModel):
    """Inline draft returned by the analyze endpoint (also persisted as AiAnalysis)."""

    observation: str = ""
    risk: str = ""
    root_cause: str = ""
    recommendation: str = ""
    source: str = "LLM"
    model: str | None = None
    note: str | None = None
    ai_analysis_id: str | None = None


class AiAnalysisOut(BaseModel):
    id: str
    engagement_id: str
    kind: str
    document_filename: str
    observation: str
    risk: str
    root_cause: str
    recommendation: str
    source: str
    model: str | None
    status: str
    auditor: str | None
    created_at: datetime
    updated_at: datetime
    model_config = {"from_attributes": True}


class AiAnalysisUpdate(BaseModel):
    observation: str | None = None
    risk: str | None = None
    root_cause: str | None = None
    recommendation: str | None = None
    status: str | None = Field(default=None, description="draft | accepted | rejected")
    auditor: str | None = None


# ---- Purge (SEC-5) ----


class PurgeIn(BaseModel):
    """SEC-5 purge-engagement-data. ``confirm`` must be ``true`` — a guard
    against accidental DELETE (the action is irreversible: cascades remove every
    extract/exception/finding/remediation and the on-disk uploaded files)."""

    confirm: bool = False


# ---- Authentication (P1 #5) ----


class LoginIn(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    model_config = {"from_attributes": True}


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---- Audit trail (FR-7.3 / SEC-6) ----


class AuditEventOut(BaseModel):
    id: str
    engagement_id: str | None = None
    actor: str
    action: str
    entity_type: str
    entity_id: str | None = None
    before: dict | None = None
    after: dict | None = None
    created_at: datetime
    prev_hash: str | None = None
    hash: str
    model_config = {"from_attributes": True}


class AuditChainVerifyOut(BaseModel):
    valid: bool
    broken_at: str | None = None
    events_checked: int = 0


# Resolve the forward reference (ExceptionOut -> RemediationActionOut).
ExceptionOut.model_rebuild()
