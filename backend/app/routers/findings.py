"""Findings router — generate an LLM draft for an exception (Ollama),
list/find/update findings, and accept/reject them.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.deps import get_current_user
from app.models import ExceptionModel, Finding, LlmCallLog, User
from app.schemas import FindingDraft as FindingDraftSchema
from app.schemas import FindingOut, FindingUpdate
from app.services.audit import record
from app.services.narrative import get_narrative_generator
from app.services.redaction import Redactor

router = APIRouter(tags=["findings"])


@router.post("/exceptions/{exception_id}/narrative", response_model=FindingDraftSchema)
def generate_narrative(
    exception_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """Call Ollama to draft a four-part finding for an exception.

    Persists the draft as a Finding row (status=draft) and an LlmCallLog row.
    If an existing draft exists it is overwritten.
    """
    exc = db.get(ExceptionModel, exception_id)
    if not exc:
        raise HTTPException(status_code=404, detail="Exception not found")

    redactor = Redactor(enabled=settings.redact_pii)

    # Build the payload the LLM sees: exception type + summary (evidence is separate).
    exception_payload = {
        "control_id": exc.control_id,
        "rule_id": exc.rule_id,
        "exception_type": exc.exception_type,
        "severity": exc.severity,
        "summary": redactor.redact_dict(exc.summary or {}),
    }

    gen = get_narrative_generator()
    draft, llm_record = gen.generate(exception_payload, exc.evidence_rows or {}, redactor)

    # persist LLM call log (FR-6.6)
    db.add(
        LlmCallLog(
            exception_id=exception_id,
            model=f"{gen.model} ({llm_record.provider})",  # type: ignore[attr-defined]
            duration_ms=llm_record.duration_ms,
            prompt_summary=exception_payload,
            raw_response=llm_record.raw_response,
            success=llm_record.success,
            error=llm_record.error,
        )
    )

    # upsert the finding draft
    existing = db.query(Finding).filter(Finding.exception_id == exception_id).first()
    if existing:
        existing.observation = draft.observation
        existing.risk = draft.risk
        existing.root_cause = draft.root_cause
        existing.recommendation = draft.recommendation
        existing.source = draft.source
        existing.model = draft.model
        finding = existing
    else:
        finding = Finding(
            exception_id=exception_id,
            observation=draft.observation,
            risk=draft.risk,
            root_cause=draft.root_cause,
            recommendation=draft.recommendation,
            source=draft.source,
            model=draft.model,
            status="draft",
        )
        db.add(finding)
    db.flush()
    record(
        db,
        engagement_id=exc.engagement_id,
        actor=user.email,
        action="finding.drafted",
        entity_type="finding",
        entity_id=finding.id,
        after={"exception_id": exception_id, "source": draft.source, "model": draft.model},
    )
    db.commit()
    db.refresh(finding)

    return FindingDraftSchema(
        observation=draft.observation,
        risk=draft.risk,
        root_cause=draft.root_cause,
        recommendation=draft.recommendation,
        source=draft.source,
        model=draft.model,
        note=draft.note,
    ).model_dump()


@router.get("/engagements/{engagement_id}/findings", response_model=list[FindingOut])
def list_findings(
    engagement_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Finding]:
    return (
        db.query(Finding)
        .join(ExceptionModel, Finding.exception_id == ExceptionModel.id)
        .filter(ExceptionModel.engagement_id == engagement_id)
        .order_by(Finding.updated_at.desc())
        .all()
    )


@router.get("/findings/{finding_id}", response_model=FindingOut)
def get_finding(
    finding_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> Finding:
    f = db.get(Finding, finding_id)
    if not f:
        raise HTTPException(status_code=404, detail="Finding not found")
    return f


@router.put("/findings/{finding_id}", response_model=FindingOut)
def update_finding(
    finding_id: str,
    payload: FindingUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Finding:
    f = db.get(Finding, finding_id)
    if not f:
        raise HTTPException(status_code=404, detail="Finding not found")
    valid_statuses = {"draft", "accepted", "rejected"}
    before: dict = {
        "observation": f.observation,
        "risk": f.risk,
        "root_cause": f.root_cause,
        "recommendation": f.recommendation,
        "status": f.status,
        "auditor": f.auditor,
    }
    # Real identity replaces free-text: if the client omits `auditor`, record the
    # authenticated user's name (P1 #5).
    effective_auditor = payload.auditor if payload.auditor is not None else user.full_name
    for field_name in ("observation", "risk", "root_cause", "recommendation", "auditor"):
        val = getattr(payload, field_name)
        if val is not None:
            setattr(f, field_name, val)
    # Ensure auditor is never blank on a save — default to the signed-in user.
    if not f.auditor:
        f.auditor = user.full_name
    action = "finding.updated"
    if payload.status is not None:
        if payload.status not in valid_statuses:
            raise HTTPException(status_code=400, detail=f"Invalid status: {payload.status}")
        f.status = payload.status
        if payload.status == "accepted":
            action = "finding.accepted"
        elif payload.status == "rejected":
            action = "finding.rejected"
    after: dict = {
        "observation": f.observation,
        "risk": f.risk,
        "root_cause": f.root_cause,
        "recommendation": f.recommendation,
        "status": f.status,
        "auditor": effective_auditor,
    }
    record(
        db,
        engagement_id=f.exception.engagement_id if f.exception else None,
        actor=user.email,
        action=action,
        entity_type="finding",
        entity_id=f.id,
        before=before,
        after=after,
    )
    db.commit()
    db.refresh(f)
    return f
