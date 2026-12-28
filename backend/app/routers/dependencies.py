"""Module 4 — IT Dependencies AI-assisted document review (FR-4.1/4.2/4.4/6.8).

An auditor uploads a Key Report configuration document or a Calcul auto formula
sheet (text/markdown/PDF). The LLM layer flags undocumented logic, missing
controls, or unvalidated inputs. The output is explicitly AI-assisted — NOT a
deterministic test result — and requires explicit auditor sign-off (status ->
accepted/rejected) before it appears in the final report.

Document text extraction:
  - .txt / .md : read as UTF-8 (latin-1 fallback).
  - .pdf       : via pypdf if importable; otherwise 415 with a clear message.
"""

from __future__ import annotations

import io
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.deps import get_current_user
from app.models import AiAnalysis, Engagement, LlmCallLog, User
from app.schemas import AiAnalysisOut, AiAnalysisUpdate, DependencyDraft
from app.services.audit import record as audit_record
from app.services.narrative import get_narrative_generator
from app.services.redaction import Redactor

router = APIRouter(tags=["dependencies"])

_MAX_DOC_BYTES = 5 * 1024 * 1024  # 5 MB cap on uploaded dependency docs
_VALID_KINDS = {"key_report", "calcul_auto"}


def _extract_text(content: bytes, filename: str) -> str:
    name = (filename or "").lower()
    if name.endswith(".pdf"):
        try:
            from pypdf import PdfReader  # type: ignore
        except ImportError as exc:
            raise HTTPException(
                status_code=415,
                detail="PDF dependency review requires the `pypdf` package; install it or upload .txt/.md.",
            ) from exc
        try:
            reader = PdfReader(io.BytesIO(content))
            pages = [page.extract_text() or "" for page in reader.pages]
            return "\n".join(pages).strip()
        except Exception as exc:
            raise HTTPException(
                status_code=422, detail=f"Could not extract PDF text: {exc}"
            ) from exc
    # plain text / markdown
    try:
        return content.decode("utf-8").strip()
    except UnicodeDecodeError:
        return content.decode("latin-1").strip()


@router.post(
    "/engagements/{engagement_id}/dependencies/analyze",
    response_model=DependencyDraft,
    status_code=201,
)
async def analyze_dependency(
    engagement_id: str,
    kind: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """Upload a dependency document and draft an AI-assisted four-part review.

    Persists the draft as an ``AiAnalysis`` row (status=draft) and an
    ``LlmCallLog`` row. FR-4.2 / FR-6.8.
    """
    if not db.get(Engagement, engagement_id):
        raise HTTPException(status_code=404, detail="Engagement not found")
    if kind not in _VALID_KINDS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid kind '{kind}'. Must be one of: {sorted(_VALID_KINDS)}.",
        )

    content = await file.read()
    if len(content) > _MAX_DOC_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Document too large: {len(content)} bytes (max {_MAX_DOC_BYTES}).",
        )
    if not content.strip():
        raise HTTPException(status_code=400, detail="Uploaded document is empty.")

    document_text = _extract_text(content, file.filename or "document.txt")
    if not document_text:
        raise HTTPException(status_code=422, detail="No extractable text in the document.")

    redactor = Redactor(enabled=settings.redact_pii)
    gen = get_narrative_generator()
    draft, record = gen.generate_dependency_analysis(document_text, kind, redactor)

    analysis_id = str(uuid.uuid4())
    analysis = AiAnalysis(
        id=analysis_id,
        engagement_id=engagement_id,
        kind=kind,
        document_filename=file.filename or "document.txt",
        document_text=document_text,
        observation=draft.observation,
        risk=draft.risk,
        root_cause=draft.root_cause,
        recommendation=draft.recommendation,
        source=draft.source,
        model=draft.model,
        status="draft",
    )
    db.add(analysis)
    db.add(
        LlmCallLog(
            exception_id=None,
            model=f"{getattr(gen, 'model', settings.ollama_model)} ({record.provider})",
            duration_ms=record.duration_ms,
            prompt_summary={
                "scope": "dependency_review",
                "kind": kind,
                "filename": analysis.document_filename,
            },
            raw_response=record.raw_response,
            success=record.success,
            error=record.error,
        )
    )
    db.flush()
    audit_record(
        db,
        engagement_id=engagement_id,
        actor=user.email,
        action="dependency.updated",
        entity_type="dependency",
        entity_id=analysis.id,
        after={"kind": kind, "status": "draft", "source": draft.source, "model": draft.model},
    )
    db.commit()
    db.refresh(analysis)

    return DependencyDraft(
        observation=draft.observation,
        risk=draft.risk,
        root_cause=draft.root_cause,
        recommendation=draft.recommendation,
        source=draft.source,
        model=draft.model,
        note=draft.note,
        ai_analysis_id=analysis.id,
    ).model_dump()


@router.get(
    "/engagements/{engagement_id}/dependencies",
    response_model=list[AiAnalysisOut],
)
def list_dependencies(
    engagement_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[AiAnalysis]:
    return (
        db.query(AiAnalysis)
        .filter(AiAnalysis.engagement_id == engagement_id)
        .order_by(AiAnalysis.updated_at.desc())
        .all()
    )


@router.get("/dependencies/{analysis_id}", response_model=AiAnalysisOut)
def get_dependency(
    analysis_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> AiAnalysis:
    a = db.get(AiAnalysis, analysis_id)
    if not a:
        raise HTTPException(status_code=404, detail="Dependency analysis not found")
    return a


@router.put("/dependencies/{analysis_id}", response_model=AiAnalysisOut)
def update_dependency(
    analysis_id: str,
    payload: AiAnalysisUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> AiAnalysis:
    """Edit and/or sign off (accept/reject) an AI-assisted dependency review (FR-4.4)."""
    a = db.get(AiAnalysis, analysis_id)
    if not a:
        raise HTTPException(status_code=404, detail="Dependency analysis not found")
    valid_statuses = {"draft", "accepted", "rejected"}
    before = {
        "observation": a.observation,
        "risk": a.risk,
        "root_cause": a.root_cause,
        "recommendation": a.recommendation,
        "status": a.status,
        "auditor": a.auditor,
    }
    effective_auditor = payload.auditor if payload.auditor is not None else user.full_name
    for field_name in ("observation", "risk", "root_cause", "recommendation", "auditor"):
        val = getattr(payload, field_name)
        if val is not None:
            setattr(a, field_name, val)
    if not a.auditor:
        a.auditor = user.full_name
    if payload.status is not None:
        if payload.status not in valid_statuses:
            raise HTTPException(status_code=400, detail=f"Invalid status: {payload.status}")
        a.status = payload.status
    audit_record(
        db,
        engagement_id=a.engagement_id,
        actor=user.email,
        action="dependency.updated",
        entity_type="dependency",
        entity_id=a.id,
        before=before,
        after={
            "status": a.status,
            "auditor": effective_auditor,
        },
    )
    db.commit()
    db.refresh(a)
    return a
