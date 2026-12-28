"""Runs router — execute Module 1–4 controls against an engagement's mapped
extracts, persist exceptions, and list them.

Controls implemented:
  - 1.1 new accounts without Access Request form   (AD)
  - 1.2 terminated employees with active accounts    (AD + HR)
  - 1.3 super users without business justification    (AD_PRIV)
  - 1.4 passwords not meeting policy                   (PWD)
  - 1.5 access rights outside the role matrix          (UAR + ROLE_MATRIX)
  - 2.1 changes missing test evidence / approval      (CHG)
  - 2.2 SoD violation in change approval               (CHG + optional SOD_MATRIX)
  - 3.1 backup completeness + restoration evidence    (BACKUP)
  - 3.2 incidents with no SLA / SLA breach             (INCIDENT + optional SLA_MATRIX)
  - 4.3 interfaces with no reconciliation control      (INTERFACE)

All endpoints use the same delete-then-insert "latest run wins" semantics:
re-running a control replaces that engagement's prior exceptions for that
control_id.
"""

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session, selectinload

from app.db import get_db
from app.deps import get_current_user
from app.models import Engagement, ExceptionModel, Extract, User
from app.schemas import (
    ExceptionOut,
    RunResult,
    Test22RunConfig,
    Test31RunConfig,
    Test32RunConfig,
)
from app.services.audit import record
from app.services.ingestion import load_dataframe
from app.services.rule_engine import (
    RULE_PACK_VERSION,
    Test11Config,
    Test12Config,
    Test13Config,
    Test14Config,
    Test15Config,
    Test21Config,
    Test22Config,
    Test31Config,
    Test32Config,
    Test43Config,
    run_test_1_1,
    run_test_1_2,
    run_test_1_3,
    run_test_1_4,
    run_test_1_5,
    run_test_2_1,
    run_test_2_2,
    run_test_3_1,
    run_test_3_2,
    run_test_4_3,
)

router = APIRouter(tags=["runs"])


# ---- Optional per-run config overrides (FR-0.4 / per-test config FRs) ----
# Pure body -> dataclass translators, kept here so they are unit-testable without
# a DB. ``None`` body or field => keep the dataclass default.


def _test22_config_from_body(body: Test22RunConfig | None) -> Test22Config:
    config = Test22Config()
    if body and body.incompatible_roles is not None:
        pairs = tuple((str(p[0]), str(p[1])) for p in body.incompatible_roles if len(p) >= 2)
        config = Test22Config(incompatible_roles=pairs)
    return config


def _test31_config_from_body(body: Test31RunConfig | None) -> Test31Config:
    if body and body.restoration_lookback_days is not None:
        return Test31Config(restoration_lookback_days=body.restoration_lookback_days)
    return Test31Config()


def _test32_config_from_body(body: Test32RunConfig | None) -> Test32Config:
    if body and body.sla_thresholds is not None:
        return Test32Config(sla_thresholds=dict(body.sla_thresholds))
    return Test32Config()


def _saved_config_body(db: Session, engagement_id: str, control_id: str) -> dict | None:
    """Return the engagement's saved run-config body for a control, or None
    (FR-0.4). Used as the default body when a run endpoint is called with no
    explicit body, so a control re-run with the auditor's saved thresholds."""
    eng = db.get(Engagement, engagement_id)
    if not eng or not eng.run_configs:
        return None
    saved = eng.run_configs.get(control_id)
    return saved if saved else None


def _coerce_saved(body_cls, raw: dict | None):
    """Coerce a raw saved-config dict back into the typed run-config schema so
    the existing ``_testXX_config_from_body`` translators can consume it. A
    None / non-dict saved value yields None (keep dataclass defaults)."""
    if not raw or not isinstance(raw, dict):
        return None
    try:
        return body_cls(**raw)
    except Exception:
        return None


def _find_mapped(
    db: Session, engagement_id: str, module: str, source_system: str
) -> Extract | None:
    return (
        db.query(Extract)
        .filter(
            Extract.engagement_id == engagement_id,
            Extract.module == module,
            Extract.source_system == source_system,
            Extract.is_mapped.is_(True),
        )
        .order_by(Extract.uploaded_at.desc())
        .first()
    )


def _replace_exceptions(
    db: Session,
    engagement_id: str,
    results: list,
    control_id: str,
    *,
    user: User,
    config_snapshot: dict | None = None,
) -> list[ExceptionModel]:
    """Delete prior exceptions for this engagement+control and insert the new
    batch (latest-run semantics), then append a tamper-evident audit event for
    the run and commit both atomically — a failed audit entry rolls back the
    exception replacement (FR-7.3 / SEC-6)."""
    db.query(ExceptionModel).filter(
        ExceptionModel.engagement_id == engagement_id,
        ExceptionModel.control_id == control_id,
    ).delete(synchronize_session=False)

    created: list[ExceptionModel] = []
    for r in results:
        exc = ExceptionModel(
            engagement_id=engagement_id,
            control_id=r.control_id,
            rule_id=r.rule_id,
            exception_type=r.exception_type,
            severity=r.severity,
            status="open",
            evidence_rows=r.evidence_rows,
            evidence_refs=r.evidence_refs,
            summary=r.summary,
        )
        db.add(exc)
        created.append(exc)
    db.flush()  # populate ids/created_at so the audit record can reference them
    for e in created:
        db.refresh(e)

    record(
        db,
        engagement_id=engagement_id,
        actor=user.email,
        action="run.test_executed",
        entity_type="run",
        entity_id=control_id,
        after={
            "control_id": control_id,
            "exceptions_created": len(created),
            "rule_pack_version": RULE_PACK_VERSION,
            "config": config_snapshot or "defaults",
        },
    )
    db.commit()
    return created


def _require(
    db: Session, engagement_id: str, module: str, source_system: str, *, label: str
) -> Extract:
    ext = _find_mapped(db, engagement_id, module, source_system)
    if not ext:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Missing a mapped {label} extract "
                f"(module={module}, source_system={source_system})."
            ),
        )
    return ext


@router.post("/engagements/{engagement_id}/runs/test-1.1", response_model=RunResult)
def run_test_11(
    engagement_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    """Run the new-accounts-without-access-request test (single AD extract)."""
    ad = _require(db, engagement_id, "access_management", "AD", label="AD/system user")
    ad_df = load_dataframe(ad.stored_path)
    try:
        results = run_test_1_1(
            access_df=ad_df,
            access_mapping=ad.column_mapping or {},
            config=Test11Config(),
            access_source_system=ad.source_system,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    created = _replace_exceptions(db, engagement_id, results, "1.1", user=user)
    return RunResult(
        engagement_id=engagement_id,
        control_id="1.1",
        exceptions_created=len(created),
        exceptions=created,
    ).model_dump()


@router.post("/engagements/{engagement_id}/runs/test-1.2", response_model=RunResult)
def run_test_12(
    engagement_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    ad = _require(db, engagement_id, "access_management", "AD", label="AD/system user")
    hr = _require(db, engagement_id, "access_management", "HR", label="HR termination")
    ad_df = load_dataframe(ad.stored_path)
    hr_df = load_dataframe(hr.stored_path)
    try:
        results = run_test_1_2(
            access_df=ad_df,
            hr_df=hr_df,
            access_mapping=ad.column_mapping or {},
            hr_mapping=hr.column_mapping or {},
            config=Test12Config(),
            access_source_system=ad.source_system,
            hr_source_system=hr.source_system,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    created = _replace_exceptions(db, engagement_id, results, "1.2", user=user)
    return RunResult(
        engagement_id=engagement_id,
        control_id="1.2",
        exceptions_created=len(created),
        exceptions=created,
    ).model_dump()


@router.post("/engagements/{engagement_id}/runs/test-1.3", response_model=RunResult)
def run_test_13(
    engagement_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    """Run the super-users-without-justification test (single AD_PRIV extract)."""
    priv = _require(db, engagement_id, "access_management", "AD_PRIV", label="AD privileged groups")
    priv_df = load_dataframe(priv.stored_path)
    try:
        results = run_test_1_3(
            privileged_df=priv_df,
            privileged_mapping=priv.column_mapping or {},
            config=Test13Config(),
            privileged_source_system=priv.source_system,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    created = _replace_exceptions(db, engagement_id, results, "1.3", user=user)
    return RunResult(
        engagement_id=engagement_id,
        control_id="1.3",
        exceptions_created=len(created),
        exceptions=created,
    ).model_dump()


@router.post("/engagements/{engagement_id}/runs/test-1.4", response_model=RunResult)
def run_test_14(
    engagement_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    """Run the password-policy test (single PWD extract)."""
    pwd = _require(db, engagement_id, "access_management", "PWD", label="password policy metadata")
    pwd_df = load_dataframe(pwd.stored_path)
    try:
        results = run_test_1_4(
            pwd_df=pwd_df,
            pwd_mapping=pwd.column_mapping or {},
            config=Test14Config(),
            pwd_source_system=pwd.source_system,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    created = _replace_exceptions(db, engagement_id, results, "1.4", user=user)
    return RunResult(
        engagement_id=engagement_id,
        control_id="1.4",
        exceptions_created=len(created),
        exceptions=created,
    ).model_dump()


@router.post("/engagements/{engagement_id}/runs/test-1.5", response_model=RunResult)
def run_test_15(
    engagement_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    """Run the role-matrix legitimacy test (UAR + ROLE_MATRIX extracts)."""
    uar = _require(db, engagement_id, "access_management", "UAR", label="user access rights")
    rm = _require(db, engagement_id, "access_management", "ROLE_MATRIX", label="role matrix")
    uar_df = load_dataframe(uar.stored_path)
    rm_df = load_dataframe(rm.stored_path)
    try:
        results = run_test_1_5(
            rights_df=uar_df,
            role_matrix_df=rm_df,
            rights_mapping=uar.column_mapping or {},
            role_matrix_mapping=rm.column_mapping or {},
            config=Test15Config(),
            rights_source_system=uar.source_system,
            role_matrix_source_system=rm.source_system,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    created = _replace_exceptions(db, engagement_id, results, "1.5", user=user)
    return RunResult(
        engagement_id=engagement_id,
        control_id="1.5",
        exceptions_created=len(created),
        exceptions=created,
    ).model_dump()


@router.post("/engagements/{engagement_id}/runs/test-2.1", response_model=RunResult)
def run_test_21(
    engagement_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    """Run the change-missing-test-evidence/approval test (single CHG extract)."""
    chg = _require(db, engagement_id, "change_mgmt", "CHG", label="change log")
    chg_df = load_dataframe(chg.stored_path)
    try:
        results = run_test_2_1(
            chg_df=chg_df,
            chg_mapping=chg.column_mapping or {},
            config=Test21Config(),
            source_system=chg.source_system,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    created = _replace_exceptions(db, engagement_id, results, "2.1", user=user)
    return RunResult(
        engagement_id=engagement_id,
        control_id="2.1",
        exceptions_created=len(created),
        exceptions=created,
    ).model_dump()


@router.post("/engagements/{engagement_id}/runs/test-2.2", response_model=RunResult)
def run_test_22(
    engagement_id: str,
    body: Test22RunConfig | None = Body(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """Run the SoD-in-change-approval test (CHG + optional SOD_MATRIX).

    When no body is sent, the engagement's saved run-config for this control is
    used as the default (FR-0.4).
    """
    chg = _require(db, engagement_id, "change_mgmt", "CHG", label="change log")
    chg_df = load_dataframe(chg.stored_path)
    sod = _find_mapped(db, engagement_id, "change_mgmt", "SOD_MATRIX")
    sod_df = load_dataframe(sod.stored_path) if sod else None
    if body is None:
        body = _coerce_saved(Test22RunConfig, _saved_config_body(db, engagement_id, "2.2"))
    config = _test22_config_from_body(body)
    try:
        results = run_test_2_2(
            chg_df=chg_df,
            chg_mapping=chg.column_mapping or {},
            config=config,
            sod_df=sod_df,
            sod_mapping=(sod.column_mapping or {}) if sod else None,
            chg_source_system=chg.source_system,
            sod_source_system=sod.source_system if sod else "SOD_MATRIX",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    created = _replace_exceptions(
        db,
        engagement_id,
        results,
        "2.2",
        user=user,
        config_snapshot=body.model_dump(exclude_none=True) if body else None,
    )
    return RunResult(
        engagement_id=engagement_id,
        control_id="2.2",
        exceptions_created=len(created),
        exceptions=created,
    ).model_dump()


@router.post("/engagements/{engagement_id}/runs/test-3.1", response_model=RunResult)
def run_test_31(
    engagement_id: str,
    body: Test31RunConfig | None = Body(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """Run the backup-completeness + restoration-evidence test (BACKUP extract).

    Surfaces per-system backup completeness as a percentage in ``metrics``
    (FR-3.1.3). Accepts an optional ``restoration_lookback_days`` override
    (FR-3.1.2(b)). When no body is sent, the engagement's saved run-config for
    this control is used as the default (FR-0.4).
    """
    backup = _require(db, engagement_id, "computer_ops", "BACKUP", label="backup log")
    backup_df = load_dataframe(backup.stored_path)
    if body is None:
        body = _coerce_saved(Test31RunConfig, _saved_config_body(db, engagement_id, "3.1"))
    config = _test31_config_from_body(body)
    try:
        results, metrics = run_test_3_1(
            backup_df=backup_df,
            backup_mapping=backup.column_mapping or {},
            config=config,
            source_system=backup.source_system,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    created = _replace_exceptions(
        db,
        engagement_id,
        results,
        "3.1",
        user=user,
        config_snapshot=body.model_dump(exclude_none=True) if body else None,
    )
    return RunResult(
        engagement_id=engagement_id,
        control_id="3.1",
        exceptions_created=len(created),
        exceptions=created,
        metrics=metrics,
    ).model_dump()


@router.post("/engagements/{engagement_id}/runs/test-3.2", response_model=RunResult)
def run_test_32(
    engagement_id: str,
    body: Test32RunConfig | None = Body(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """Run the incident-SLA test (INCIDENT + optional SLA_MATRIX).

    Accepts optional ``sla_thresholds`` overrides (FR-3.2.2); an uploaded
    SLA_MATRIX extract in turn overrides these per-priority values. When no
    body is sent, the engagement's saved run-config for this control is used
    as the default (FR-0.4).
    """
    inc = _require(db, engagement_id, "computer_ops", "INCIDENT", label="incident register")
    inc_df = load_dataframe(inc.stored_path)
    sla = _find_mapped(db, engagement_id, "computer_ops", "SLA_MATRIX")
    sla_df = load_dataframe(sla.stored_path) if sla else None
    if body is None:
        body = _coerce_saved(Test32RunConfig, _saved_config_body(db, engagement_id, "3.2"))
    config = _test32_config_from_body(body)
    try:
        results = run_test_3_2(
            incident_df=inc_df,
            incident_mapping=inc.column_mapping or {},
            config=config,
            sla_df=sla_df,
            sla_mapping=(sla.column_mapping or {}) if sla else None,
            inc_source_system=inc.source_system,
            sla_source_system=sla.source_system if sla else "SLA_MATRIX",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    created = _replace_exceptions(
        db,
        engagement_id,
        results,
        "3.2",
        user=user,
        config_snapshot=body.model_dump(exclude_none=True) if body else None,
    )
    return RunResult(
        engagement_id=engagement_id,
        control_id="3.2",
        exceptions_created=len(created),
        exceptions=created,
    ).model_dump()


@router.post("/engagements/{engagement_id}/runs/test-4.3", response_model=RunResult)
def run_test_43(
    engagement_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    """Run the interface-reconciliation test (single INTERFACE extract, Module 4)."""
    iface = _require(db, engagement_id, "it_deps", "INTERFACE", label="interface mapping")
    iface_df = load_dataframe(iface.stored_path)
    try:
        results = run_test_4_3(
            iface_df=iface_df,
            iface_mapping=iface.column_mapping or {},
            config=Test43Config(),
            source_system=iface.source_system,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    created = _replace_exceptions(db, engagement_id, results, "4.3", user=user)
    return RunResult(
        engagement_id=engagement_id,
        control_id="4.3",
        exceptions_created=len(created),
        exceptions=created,
    ).model_dump()


@router.get("/engagements/{engagement_id}/exceptions", response_model=list[ExceptionOut])
def list_exceptions(
    engagement_id: str,
    include_closed: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ExceptionModel]:
    """List exceptions for an engagement. By default excludes remediated
    (status='closed') exceptions — pass ``?include_closed=true`` to include them."""
    q = (
        db.query(ExceptionModel)
        .options(selectinload(ExceptionModel.remediations))
        .filter(ExceptionModel.engagement_id == engagement_id)
    )
    if not include_closed:
        q = q.filter(ExceptionModel.status != "closed")
    return q.order_by(ExceptionModel.created_at).all()
