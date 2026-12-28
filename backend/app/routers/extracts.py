"""Extracts router — upload one file (module + source_system), preview columns,
save column mapping, list engagement extracts.
"""

import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import Engagement, Extract, User
from app.schemas import ColumnMappingIn, ExtractOut, ExtractPreview
from app.services.audit import record
from app.services.ingestion import (
    canonical_schema_for,
    ingest,
    load_dataframe,
    preview,
)

router = APIRouter(tags=["extracts"])


@router.post(
    "/engagements/{engagement_id}/extracts", response_model=ExtractPreview, status_code=201
)
async def upload_extract(
    engagement_id: str,
    module: str = Form(...),
    source_system: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    eng = db.get(Engagement, engagement_id)
    if not eng:
        raise HTTPException(status_code=404, detail="Engagement not found")

    content = await file.read()
    extract_id = str(uuid.uuid4())
    parsed = ingest(content, file.filename or "upload.csv", extract_id)

    rec = Extract(
        id=extract_id,
        engagement_id=engagement_id,
        module=module,
        source_system=source_system,
        filename=parsed.filename,
        file_hash=parsed.file_hash,
        row_count=len(parsed.df),
        column_mapping=None,
        stored_path=parsed.stored_path,
        is_mapped=False,
    )
    db.add(rec)
    db.flush()
    record(
        db,
        engagement_id=engagement_id,
        actor=user.email,
        action="extract.uploaded",
        entity_type="extract",
        entity_id=extract_id,
        after={
            "module": module,
            "source_system": source_system,
            "filename": parsed.filename,
            "file_hash": parsed.file_hash,
            "row_count": len(parsed.df),
        },
    )
    db.commit()

    detected_columns, preview_rows = preview(parsed.df, n=10)
    return ExtractPreview(
        extract_id=extract_id,
        filename=parsed.filename,
        file_hash=parsed.file_hash,
        row_count=len(parsed.df),
        detected_columns=detected_columns,
        preview_rows=preview_rows,
        canonical_schema=canonical_schema_for(module, source_system),
    ).model_dump()


@router.put("/extracts/{extract_id}/mapping", response_model=ExtractOut)
def save_mapping(
    extract_id: str,
    payload: ColumnMappingIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Extract:
    rec = db.get(Extract, extract_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Extract not found")
    # validate that mapped source columns actually exist in the file
    df = load_dataframe(rec.stored_path)
    unknown = [c for c in payload.column_mapping.values() if c and c not in df.columns]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Mapped columns not found in file: {unknown}")
    rec.column_mapping = payload.column_mapping
    rec.is_mapped = True
    db.flush()
    record(
        db,
        engagement_id=rec.engagement_id,
        actor=user.email,
        action="extract.mapped",
        entity_type="extract",
        entity_id=extract_id,
        after={"is_mapped": True, "columns": sorted(payload.column_mapping.keys())},
    )
    db.commit()
    db.refresh(rec)
    return rec


@router.get("/engagements/{engagement_id}/extracts", response_model=list[ExtractOut])
def list_extracts(
    engagement_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Extract]:
    return (
        db.query(Extract)
        .filter(Extract.engagement_id == engagement_id)
        .order_by(Extract.uploaded_at)
        .all()
    )
