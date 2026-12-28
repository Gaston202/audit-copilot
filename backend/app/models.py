"""ORM models — map to SRS §7 canonical entities.

All identifiers are UUIDs (stable, no sequential leak). JSON columns hold
structured evidence/mapping data. Tables are created on startup (demo scope).
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy import (
    Enum as SAEnum,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


# ---- Enumerations (string-backed for readability in the DB) ----

EXCEPTION_TYPES = (
    "active_account",
    "login_after_termination",
    "unmatched",
    "no_access_request",
    # Module 1 — controls 1.3 / 1.4 / 1.5
    "super_user_no_justification",
    "password_policy_noncompliance",
    "access_outside_role_matrix",
    "access_without_justification",
    # Module 2 — Change Management (controls 2.1 / 2.2)
    "change_no_test_evidence",
    "change_no_approval",
    "change_sod_requester_approver",
    "change_incompatible_roles",
    # Module 3 — Computer Operations (controls 3.1 / 3.2)
    "backup_failed_or_incomplete",
    "backup_no_restoration_test",
    "incident_no_sla_category",
    "incident_sla_breach",
    # Module 4 — IT Dependencies (control 4.3)
    "interface_no_reconciliation",
)
SEVERITIES = ("Low", "Medium", "High")
EXCEPTION_STATUS = ("open", "accepted", "rejected", "closed")
FINDING_STATUS = ("draft", "accepted", "rejected")
FINDING_SOURCE = ("LLM", "manual")
REMEDIATION_ACTION_TYPES = ("access_request_ref", "justification", "evidence_ref")
# Module 4 — IT Dependencies (AI-assisted document review, FR-4.1/4.2/4.4)
DEPENDENCY_KINDS = ("key_report", "calcul_auto")
AI_ANALYSIS_STATUS = ("draft", "accepted", "rejected")

# ---- Authentication (P1 #5) ----
# Local JWT auth — single-tenant demo scope. Roles gate who may write vs. purge.
ROLES = ("auditor", "reviewer", "admin")

# ---- Audit trail actions (FR-7.3 / SEC-6) ----
# Known state-change actions recorded as append-only, hash-chained AuditEvent rows.
# `entity_type` is the domain object kind; `action` is the verb.
AUDIT_ACTIONS = (
    "engagement.created",
    "engagement.run_config_saved",
    "engagement.purged",
    "extract.uploaded",
    "extract.mapped",
    "run.test_executed",
    "finding.drafted",
    "finding.updated",
    "finding.accepted",
    "finding.rejected",
    "remediation.added",
    "dependency.updated",
)


class Engagement(Base):
    __tablename__ = "engagements"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    client_label: Mapped[str] = mapped_column(String, nullable=False)
    period: Mapped[str | None] = mapped_column(String, nullable=True)
    auditor: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )
    # Per-control saved run-config overrides (FR-0.4 persistence). A JSON map of
    # control_id -> config body (the same shape each run endpoint accepts).
    # An empty/missing key means "use the dataclass defaults". Loaded as the
    # default body when a run endpoint is called without an explicit body.
    run_configs: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    extracts: Mapped[list["Extract"]] = relationship(
        back_populates="engagement", cascade="all, delete-orphan"
    )
    exceptions: Mapped[list["ExceptionModel"]] = relationship(
        back_populates="engagement", cascade="all, delete-orphan"
    )


class Extract(Base):
    __tablename__ = "extracts"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(
        ForeignKey("engagements.id", ondelete="CASCADE"), nullable=False
    )
    module: Mapped[str] = mapped_column(String, nullable=False)  # e.g. "access_management"
    source_system: Mapped[str] = mapped_column(String, nullable=False)  # e.g. "AD", "HR"
    filename: Mapped[str] = mapped_column(String, nullable=False)
    file_hash: Mapped[str] = mapped_column(String, nullable=False)  # SHA-256
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # canonical_name -> source column name
    column_mapping: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # absolute path under backend/uploads/<extract_id>/<safe_name>
    stored_path: Mapped[str] = mapped_column(String, nullable=False)
    is_mapped: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    engagement: Mapped["Engagement"] = relationship(back_populates="extracts")


class ExceptionModel(Base):
    __tablename__ = "exceptions"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(
        ForeignKey("engagements.id", ondelete="CASCADE"), nullable=False
    )
    control_id: Mapped[str] = mapped_column(String, nullable=False, default="1.2")
    rule_id: Mapped[str] = mapped_column(String, nullable=False)  # e.g. "test_1_2.active_account"
    exception_type: Mapped[str] = mapped_column(
        SAEnum(*EXCEPTION_TYPES, name="exception_type"), nullable=False
    )
    severity: Mapped[str] = mapped_column(SAEnum(*SEVERITIES, name="severity"), nullable=False)
    status: Mapped[str] = mapped_column(
        SAEnum(*EXCEPTION_STATUS, name="exception_status"), nullable=False, default="open"
    )
    # snapshot of the offending row(s) for display + LLM context
    evidence_rows: Mapped[dict] = mapped_column(JSON, nullable=False)
    # [{extract_id, source_system, row_index}]
    evidence_refs: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    # human-readable identity fields for quick scanning in the UI
    summary: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    engagement: Mapped["Engagement"] = relationship(back_populates="exceptions")
    finding: Mapped["Finding | None"] = relationship(
        back_populates="exception", uselist=False, cascade="all, delete-orphan"
    )
    remediations: Mapped[list["RemediationAction"]] = relationship(
        back_populates="exception",
        cascade="all, delete-orphan",
        order_by="RemediationAction.created_at",
    )


class Finding(Base):
    __tablename__ = "findings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    exception_id: Mapped[str] = mapped_column(
        ForeignKey("exceptions.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    observation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    risk: Mapped[str] = mapped_column(Text, nullable=False, default="")
    root_cause: Mapped[str] = mapped_column(Text, nullable=False, default="")
    recommendation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source: Mapped[str] = mapped_column(
        SAEnum(*FINDING_SOURCE, name="finding_source"), nullable=False, default="LLM"
    )
    model: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(
        SAEnum(*FINDING_STATUS, name="finding_status"), nullable=False, default="draft"
    )
    auditor: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    exception: Mapped["ExceptionModel"] = relationship(back_populates="finding")


class LlmCallLog(Base):
    __tablename__ = "llm_call_log"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    exception_id: Mapped[str | None] = mapped_column(
        ForeignKey("exceptions.id", ondelete="SET NULL"), nullable=True
    )
    model: Mapped[str] = mapped_column(String, nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prompt_summary: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    raw_response: Mapped[str] = mapped_column(Text, nullable=False, default="")
    success: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )


class RemediationAction(Base):
    """Audit-trail entry for an after-the-fact remediation of an exception
    (SRS FR-1.1.3 / 1.3.3 / 1.5.4).

    A remediation attaches either an Access Request form reference (control 1.1)
    or a documented justification (controls 1.3 / 1.5) to an existing exception,
    moves it out of the active exception list (status -> "closed"), and records
    who did it and when. The original evidence is left intact.
    """

    __tablename__ = "remediation_actions"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    exception_id: Mapped[str] = mapped_column(
        ForeignKey("exceptions.id", ondelete="CASCADE"), nullable=False
    )
    action_type: Mapped[str] = mapped_column(
        SAEnum(*REMEDIATION_ACTION_TYPES, name="remediation_action_type"), nullable=False
    )
    # The Access Request form ref (action_type=access_request_ref) OR the
    # free-text business justification (action_type=justification).
    ref_value: Mapped[str] = mapped_column(Text, nullable=False)
    reviewer: Mapped[str] = mapped_column(String, nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    exception: Mapped["ExceptionModel"] = relationship(back_populates="remediations")


class AiAnalysis(Base):
    """Module 4 — IT Dependencies AI-assisted document review (FR-4.1/4.2/4.4).

    An auditor uploads a Key Report configuration document or a Calcul auto
    formula sheet (text/markdown/PDF); the LLM flags undocumented logic, missing
    controls, or unvalidated inputs. The output is explicitly AI-assisted
    (NOT a deterministic test result) and requires explicit auditor sign-off
    (status -> accepted/rejected) before it appears in the final report.
    """

    __tablename__ = "ai_analyses"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(
        ForeignKey("engagements.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(
        SAEnum(*DEPENDENCY_KINDS, name="dependency_kind"), nullable=False
    )
    document_filename: Mapped[str] = mapped_column(String, nullable=False)
    document_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    observation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    risk: Mapped[str] = mapped_column(Text, nullable=False, default="")
    root_cause: Mapped[str] = mapped_column(Text, nullable=False, default="")
    recommendation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source: Mapped[str] = mapped_column(
        SAEnum(*FINDING_SOURCE, name="ai_analysis_source"), nullable=False, default="LLM"
    )
    model: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(
        SAEnum(*AI_ANALYSIS_STATUS, name="ai_analysis_status"), nullable=False, default="draft"
    )
    auditor: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )


class User(Base):
    """Authenticated auditor/reviewer (P1 #5 — local JWT auth).

    Replaces the free-text ``auditor``/``reviewer`` strings: ``Finding.auditor``
    and ``RemediationAction.reviewer`` are now derived from the authenticated
    user's ``full_name`` when the client omits them. ``role`` gates writes
    (auditor/admin) and the purge action (admin only).
    """

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String, unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String, nullable=False)
    role: Mapped[str] = mapped_column(SAEnum(*ROLES, name="user_role"), nullable=False)
    # bcrypt hash — never the plaintext password.
    password_hash: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )


class AuditEvent(Base):
    """Append-only, hash-chained audit-trail row (SRS FR-7.3 / SEC-6).

    Every state change (engagement lifecycle, extract upload/mapping, rule run,
    finding draft/edit/accept/reject, remediation, dependency sign-off) appends
    one row here with a SHA-256 ``hash`` over the canonical payload + the previous
    row's hash — a tamper-evident ledger. Raising inside ``record()`` aborts the
    caller's transaction, so a failed audit entry rolls back the state change it
    describes.

    ``engagement_id`` is **nullable** and the FK is ``ondelete=SET NULL``: the
    ledger is immutable, so when an engagement is purged (SEC-5) its data rows
    cascade away but its audit events STAY (with ``engagement_id`` nulled). The
    ``engagement.purged`` event is recorded first (with ``engagement_id=None``)
    and appends after them, keeping the global chain contiguous — SEC-5 evidence
    of the purge that survives the purge itself.
    """

    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    # SET NULL (NOT CASCADE): the audit ledger is append-only and immutable. When
    # an engagement is purged (SEC-5), its data rows (extracts/exceptions/findings)
    # cascade away, but its audit events MUST remain — otherwise the global hash
    # chain develops a hole (the purge event's prev_hash would dangle at a deleted
    # predecessor) and verify_chain would report every post-purge ledger broken.
    # SET NULL keeps the chain contiguous: the engagement's old events stay in the
    # global ledger with engagement_id nulled, and the engagement.purged event
    # appends after them. ``nullable`` so the purge event itself (recorded before
    # the delete, with no engagement to point to) and these nulled survivors fit.
    engagement_id: Mapped[str | None] = mapped_column(
        ForeignKey("engagements.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor: Mapped[str] = mapped_column(String, nullable=False)  # user email or "system"
    action: Mapped[str] = mapped_column(String, nullable=False)  # see AUDIT_ACTIONS
    entity_type: Mapped[str] = mapped_column(String, nullable=False)  # e.g. "finding"
    entity_id: Mapped[str | None] = mapped_column(String, nullable=True)
    before: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Python-side microsecond default (NOT server_default=func.now()) so the
    # (created_at, id) ordering used by the hash chain matches insertion order.
    # SQLite's CURRENT_TIMESTAMP is seconds-precision and Postgres can share a
    # microsecond across fast inserts; with server clocks the random-UUID id
    # tiebreaker would then order events non-deterministically and break the
    # chain. created_at is NOT part of the hash payload, so this is purely for
    # ordering — the tamper-evidence comes from the hash chain, not the timestamp.
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False, index=True
    )
    # Hash chain: prev_hash is the previous AuditEvent's hash (None for the first),
    # hash is sha256(canonical_payload_including_prev_hash). Tamper-evident: editing
    # any row breaks the chain at that point — verify_chain() detects it.
    prev_hash: Mapped[str | None] = mapped_column(String, nullable=True)
    hash: Mapped[str] = mapped_column(String, nullable=False)
