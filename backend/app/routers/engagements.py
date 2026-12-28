"""Engagements router — create/list/get engagements, run-config persistence,
the audit trail (FR-7.3/SEC-6), findings/exceptions export (FR-5.3), the
reproducibility-bearing PDF report (FR-5.1/5.2/5.4), and engagement purge (SEC-5).
"""

import csv
import io
import json
import os
import shutil

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session, selectinload

from app.db import get_db
from app.deps import get_current_user, require_role
from app.models import (
    AuditEvent,
    Engagement,
    ExceptionModel,
    Extract,
    Finding,
    RemediationAction,
    User,
)
from app.schemas import (
    AuditChainVerifyOut,
    AuditEventOut,
    EngagementCreate,
    EngagementOut,
    PurgeIn,
    RunConfigIn,
)
from app.services.audit import record, verify_chain
from app.services.report import build_report_pdf
from app.services.rule_engine import RULE_PACK_VERSION

router = APIRouter(prefix="/engagements", tags=["engagements"])


# ---- helpers ----


def _get_engagement(db: Session, engagement_id: str) -> Engagement:
    eng = db.get(Engagement, engagement_id)
    if not eng:
        raise HTTPException(status_code=404, detail="Engagement not found")
    return eng


def _findings_query(db: Session, engagement_id: str):
    return (
        db.query(Finding)
        .join(ExceptionModel, Finding.exception_id == ExceptionModel.id)
        .filter(ExceptionModel.engagement_id == engagement_id)
        .order_by(Finding.updated_at.desc())
    )


def _exceptions_query(db: Session, engagement_id: str):
    return (
        db.query(ExceptionModel)
        .filter(ExceptionModel.engagement_id == engagement_id)
        .order_by(ExceptionModel.control_id, ExceptionModel.created_at)
    )


def _csv_response(rows: list[list[str]], filename: str) -> Response:
    buf = io.StringIO()
    writer = csv.writer(buf)
    for r in rows:
        writer.writerow(r)
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---- engagement CRUD ----


@router.post("", response_model=EngagementOut, status_code=201)
def create(
    payload: EngagementCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("auditor", "admin")),
) -> Engagement:
    eng = Engagement(
        client_label=payload.client_label, period=payload.period, auditor=payload.auditor
    )
    db.add(eng)
    db.flush()
    record(
        db,
        engagement_id=eng.id,
        actor=user.email,
        action="engagement.created",
        entity_type="engagement",
        entity_id=eng.id,
        after={"client_label": eng.client_label, "period": eng.period, "auditor": eng.auditor},
    )
    db.commit()
    db.refresh(eng)
    return eng


@router.get("", response_model=list[EngagementOut])
def list_engagements(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> list[Engagement]:
    return db.query(Engagement).order_by(Engagement.created_at.desc()).all()


@router.get("/{engagement_id}", response_model=EngagementOut)
def get_engagement(
    engagement_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Engagement:
    return _get_engagement(db, engagement_id)


@router.put("/{engagement_id}/run-config/{control_id}", response_model=EngagementOut)
def save_run_config(
    engagement_id: str,
    control_id: str,
    payload: RunConfigIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("auditor", "admin")),
) -> Engagement:
    """Persist a per-control run-config override on the engagement (FR-0.4).

    The body is the same shape the run endpoint accepts (e.g.
    ``{"restoration_lookback_days": 14}``). Stored under
    ``engagement.run_configs[control_id]`` and reused as the default body the
    next time the control is run without an explicit body.
    """
    eng = _get_engagement(db, engagement_id)
    before = dict(eng.run_configs or {})
    configs = dict(eng.run_configs or {})
    if payload.config:
        configs[control_id] = payload.config
    else:
        configs.pop(control_id, None)
    eng.run_configs = configs
    db.flush()
    record(
        db,
        engagement_id=eng.id,
        actor=user.email,
        action="engagement.run_config_saved",
        entity_type="engagement",
        entity_id=eng.id,
        before={"run_configs": before},
        after={"run_configs": configs, "control_id": control_id},
    )
    db.commit()
    db.refresh(eng)
    return eng


# ---- audit trail (FR-7.3 / SEC-6) ----


@router.get("/{engagement_id}/audit-trail", response_model=list[AuditEventOut])
def audit_trail(
    engagement_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[AuditEvent]:
    _get_engagement(db, engagement_id)
    return (
        db.query(AuditEvent)
        .filter(AuditEvent.engagement_id == engagement_id)
        .order_by(AuditEvent.created_at.asc(), AuditEvent.id.asc())
        .all()
    )


@router.get("/{engagement_id}/audit-trail/verify", response_model=AuditChainVerifyOut)
def audit_trail_verify(
    engagement_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """Recompute the engagement's audit-event hash chain and report integrity
    (FR-7.3 / SEC-6 tamper-evidence proof)."""
    _get_engagement(db, engagement_id)
    return verify_chain(db, engagement_id=engagement_id)


# ---- export (FR-5.3) ----


@router.get("/{engagement_id}/findings.json")
def export_findings_json(
    engagement_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> JSONResponse:
    _get_engagement(db, engagement_id)
    findings = [
        {
            "id": f.id,
            "exception_id": f.exception_id,
            "observation": f.observation,
            "risk": f.risk,
            "root_cause": f.root_cause,
            "recommendation": f.recommendation,
            "source": f.source,
            "model": f.model,
            "status": f.status,
            "auditor": f.auditor,
            "created_at": f.created_at.isoformat() if f.created_at else None,
            "updated_at": f.updated_at.isoformat() if f.updated_at else None,
        }
        for f in _findings_query(db, engagement_id).all()
    ]
    return JSONResponse(
        content={
            "engagement_id": engagement_id,
            "rule_pack_version": RULE_PACK_VERSION,
            "findings": findings,
        },
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="ITGC-findings-{engagement_id}.json"',
        },
    )


@router.get("/{engagement_id}/findings.csv")
def export_findings_csv(
    engagement_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    _get_engagement(db, engagement_id)
    header = [
        "finding_id",
        "exception_id",
        "status",
        "source",
        "model",
        "auditor",
        "observation",
        "risk",
        "root_cause",
        "recommendation",
        "updated_at",
    ]
    rows = [header]
    for f in _findings_query(db, engagement_id).all():
        rows.append(
            [
                f.id,
                f.exception_id,
                f.status,
                f.source,
                f.model or "",
                f.auditor or "",
                f.observation,
                f.risk,
                f.root_cause,
                f.recommendation,
                f.updated_at.isoformat() if f.updated_at else "",
            ]
        )
    return _csv_response(rows, f"ITGC-findings-{engagement_id}.csv")


@router.get("/{engagement_id}/exceptions.csv")
def export_exceptions_csv(
    engagement_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    _get_engagement(db, engagement_id)
    header = [
        "exception_id",
        "control_id",
        "rule_id",
        "exception_type",
        "severity",
        "status",
        "summary",
        "evidence_refs",
        "created_at",
    ]
    rows = [header]
    for e in _exceptions_query(db, engagement_id).all():
        rows.append(
            [
                e.id,
                e.control_id,
                e.rule_id,
                e.exception_type,
                e.severity,
                e.status,
                json.dumps(e.summary or {}, default=str),
                json.dumps(e.evidence_refs or [], default=str),
                e.created_at.isoformat() if e.created_at else "",
            ]
        )
    return _csv_response(rows, f"ITGC-exceptions-{engagement_id}.csv")


# ---- PDF report (FR-5.1/5.2/5.4) ----


@router.get("/{engagement_id}/report.pdf")
def export_report(
    engagement_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    """Render the engagement audit report as a PDF (SRS FR-5.x — export).

    Includes every exception (open, accepted, rejected, remediated), the
    LLM/manual finding for each, the remediation audit trail, and a
    reproducibility appendix (FR-5.4) listing input file SHA-256 hashes, the
    tests run, the saved per-control configs, and the rule-pack version.
    """
    eng = _get_engagement(db, engagement_id)

    exceptions = (
        db.query(ExceptionModel)
        .options(
            selectinload(ExceptionModel.remediations),
            selectinload(ExceptionModel.finding),
        )
        .filter(ExceptionModel.engagement_id == engagement_id)
        .order_by(ExceptionModel.control_id, ExceptionModel.created_at)
        .all()
    )

    findings = _findings_query(db, engagement_id).all()
    findings_by_exception = {f.exception_id: f for f in findings}

    remediations = (
        db.query(RemediationAction)
        .join(ExceptionModel, RemediationAction.exception_id == ExceptionModel.id)
        .filter(ExceptionModel.engagement_id == engagement_id)
        .all()
    )
    rems_by_exception: dict[str, list[RemediationAction]] = {}
    for r in remediations:
        rems_by_exception.setdefault(r.exception_id, []).append(r)

    extracts = (
        db.query(Extract)
        .filter(Extract.engagement_id == engagement_id)
        .order_by(Extract.uploaded_at)
        .all()
    )

    pdf = build_report_pdf(
        eng,
        exceptions,
        findings_by_exception,
        rems_by_exception,
        extracts,
        RULE_PACK_VERSION,
    )
    safe_label = "".join(c for c in eng.client_label if c.isalnum() or c in "-_") or "engagement"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="ITGC-report-{safe_label}.pdf"',
        },
    )


# ---- purge (SEC-5) ----


@router.delete("/{engagement_id}", status_code=204)
def purge_engagement(
    engagement_id: str,
    payload: PurgeIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin")),
) -> Response:
    """Irreversibly delete an engagement and ALL of its evidence (SEC-5).

    Cascades remove every extract/exception/finding/remediation/AiAnalysis row,
    and the on-disk uploaded files under ``uploads/<extract_id>/`` are removed
    too. A tamper-evident ``engagement.purged`` audit event is recorded FIRST —
    with ``engagement_id=None`` so it survives the cascade — proving that a
    purge happened and by whom. Requires the ``admin`` role and ``confirm=true``
    in the body to guard against accidental deletion.
    """
    if not payload.confirm:
        raise HTTPException(
            status_code=400,
            detail='Purge requires {"confirm": true} in the request body.',
        )
    eng = _get_engagement(db, engagement_id)

    # Snapshot what's being destroyed for the audit record.
    extracts = db.query(Extract).filter(Extract.engagement_id == engagement_id).all()
    n_exceptions = (
        db.query(ExceptionModel).filter(ExceptionModel.engagement_id == engagement_id).count()
    )
    snapshot = {
        "client_label": eng.client_label,
        "period": eng.period,
        "auditor": eng.auditor,
        "extracts": len(extracts),
        "exceptions": n_exceptions,
    }
    # Record the purge event with engagement_id=None so the cascade that deletes
    # the engagement's rows does NOT remove this evidence-of-purge.
    record(
        db,
        engagement_id=None,
        actor=user.email,
        action="engagement.purged",
        entity_type="engagement",
        entity_id=engagement_id,
        before=snapshot,
    )
    db.flush()

    # Remove on-disk uploaded files for each extract (best-effort).
    for ext in extracts:
        extract_dir = os.path.dirname(ext.stored_path)
        if extract_dir and os.path.isdir(extract_dir):
            try:
                shutil.rmtree(extract_dir)
            except OSError:
                pass  # audit already recorded the purge; disk cleanup is best-effort

    db.delete(eng)  # ORM cascade handles all related rows
    db.commit()
    return Response(status_code=204)
