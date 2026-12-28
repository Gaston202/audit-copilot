"""Remediation router — attach a corrective reference to an existing exception,
closing it and recording an audit-trail entry.

The remediation action type is keyed by **exception_type** (not control_id):
this distinguishes exception types that share a control but have different
remediation natures (e.g. control 3.1's ``backup_no_restoration_test`` → attach
the missing restoration evidence, vs ``backup_failed_or_incomplete`` → written
justification).

Action types:
- ``access_request_ref`` — the Access Request form reference (Module 1, control 1.1).
- ``justification`` — a written business justification (Module 1 1.3/1.5, Module 2
  SoD exceptions, Module 3 backup/incident exceptions).
- ``evidence_ref`` — attach the missing control evidence/approval/restoration
  reference after the fact (Module 2 2.1, Module 3 3.1 restoration, Module 4 4.3).

Some exception types are NOT remediable via this flow — they require a
corrective action in the source system (re-running with fresh data), not an
after-the-fact reference. These are simply absent from the map below.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import ExceptionModel, RemediationAction, User
from app.schemas import RemediationActionOut, RemediationIn, RemediationOut
from app.services.audit import record

router = APIRouter(tags=["remediations"])


# Which action_type is valid per exception_type. Absent ⇒ not remediable (409).
_REMEDIABLE = {
    # Module 1 — Access Management
    "no_access_request": "access_request_ref",
    "super_user_no_justification": "justification",
    "access_outside_role_matrix": "justification",
    "access_without_justification": "justification",
    # Module 2 — Change Management
    "change_no_test_evidence": "evidence_ref",
    "change_no_approval": "evidence_ref",
    "change_sod_requester_approver": "justification",
    "change_incompatible_roles": "justification",
    # Module 3 — Computer Operations
    "backup_no_restoration_test": "evidence_ref",
    "backup_failed_or_incomplete": "justification",
    "incident_no_sla_category": "justification",
    "incident_sla_breach": "justification",
    # Module 4 — IT Dependencies
    "interface_no_reconciliation": "evidence_ref",
}


def expected_action_for(exception_type: str) -> str | None:
    """Pure lookup: the remediation action_type required for an exception_type,
    or None if the exception type is not remediable via this flow. Kept as a
    standalone function so it is unit-testable without a database.
    """
    return _REMEDIABLE.get(exception_type)


def _get_exception(db: Session, exception_id: str) -> ExceptionModel:
    exc = db.get(ExceptionModel, exception_id)
    if exc is None:
        raise HTTPException(status_code=404, detail="Exception not found.")
    return exc


@router.post("/exceptions/{exception_id}/remediate", response_model=RemediationOut)
def remediate(
    exception_id: str,
    body: RemediationIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """Close an exception by attaching an ARF ref, justification, or evidence ref.

    Returns 404 if the exception does not exist; 409 if its exception_type is not
    remediable via this flow or the supplied action_type does not match it.
    """
    exc = _get_exception(db, exception_id)

    expected_action = expected_action_for(exc.exception_type)
    if expected_action is None:
        raise HTTPException(
            status_code=409,
            detail=(f"Exceptions of type '{exc.exception_type}' are not remediable via this flow."),
        )
    if body.action_type != expected_action:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Exception type '{exc.exception_type}' remediation requires "
                f"action_type '{expected_action}', got '{body.action_type}'."
            ),
        )

    # Real identity replaces free-text: default `reviewer` to the signed-in user.
    reviewer = body.reviewer or user.full_name
    action = RemediationAction(
        exception_id=exc.id,
        action_type=body.action_type,
        ref_value=body.ref_value,
        reviewer=reviewer,
        note=body.note,
    )
    db.add(action)
    exc.status = "closed"
    db.flush()
    record(
        db,
        engagement_id=exc.engagement_id,
        actor=user.email,
        action="remediation.added",
        entity_type="remediation",
        entity_id=action.id,
        after={
            "exception_id": exc.id,
            "exception_status": exc.status,
            "action_type": body.action_type,
            "reviewer": reviewer,
        },
    )
    db.commit()
    db.refresh(action)
    db.refresh(exc)

    return RemediationOut(
        remediation=RemediationActionOut.model_validate(action),
        exception_status=exc.status,
    ).model_dump()


@router.get(
    "/exceptions/{exception_id}/remediations",
    response_model=list[RemediationActionOut],
)
def list_remediations(
    exception_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[RemediationAction]:
    """Return the audit-trail of remediation actions for an exception (oldest first)."""
    _get_exception(db, exception_id)  # 404 if missing
    return (
        db.query(RemediationAction)
        .filter(RemediationAction.exception_id == exception_id)
        .order_by(RemediationAction.created_at)
        .all()
    )
