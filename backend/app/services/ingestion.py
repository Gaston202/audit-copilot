"""Ingestion service — parse uploaded CSV/XLSX, hash, validate, store, preview.

Security (SRS SEC-3):
- allow only .csv / .xlsx
- enforce max size
- sanitize filenames (no path traversal; store under uploads/<extract_id>/<safe_name>)
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from fastapi import HTTPException

from app.config import settings

UPLOAD_ROOT = Path(__file__).resolve().parent.parent.parent / "uploads"

# Canonical schemas per (module, source_system). For Test 1.2 we need:
#  - HR termination extract
#  - AD / system user extract
# Each canonical name maps to a human description shown in the column-mapper UI.
CANONICAL_SCHEMAS: dict[tuple[str, str], dict[str, str]] = {
    ("access_management", "HR"): {
        "employee_id": "Employee ID (join key)",
        "full_name": "Full name",
        "termination_date": "Termination date",
        "employment_status": "Employment status",
    },
    ("access_management", "AD"): {
        "account_name": "Account / login name (e.g. samaccountname)",
        "employee_id": "Employee ID (join key, e.g. AD employeeID attribute)",
        "display_name": "Display name",
        "enabled": "Account enabled (True/False)",
        "last_logon": "Last logon date",
        # Test 1.1 (new accounts without an Access Request form):
        "created_date": "Account creation date (e.g. AD whenCreated)",
        "access_request_ref": "Access Request form reference / ID (optional)",
    },
    # Test 1.3 — Super Users without business justification (privileged-account /
    # group-membership extract).
    ("access_management", "AD_PRIV"): {
        "account_name": "Account / login name (e.g. samaccountname)",
        "employee_id": "Employee ID (optional identity)",
        "display_name": "Display name",
        "privileged_role": "Privileged role / group (e.g. Domain Admins)",
        "justification": "Documented business justification (optional; remediable post-hoc)",
    },
    # Test 1.4 — Passwords not meeting policy (per-user password METADATA only;
    # MUST NOT include any password value column — SRS FR-1.4.4).
    ("access_management", "PWD"): {
        "account_name": "Account / login name (e.g. samaccountname)",
        "employee_id": "Employee ID (optional)",
        "display_name": "Display name",
        "pwd_last_set": "Password last set date (metadata only, NOT the password)",
        "pwd_length": "Current password length (metadata; needed only if min-length check is on)",
        "has_upper": "Password contains uppercase (true/false)",
        "has_lower": "Password contains lowercase (true/false)",
        "has_digit": "Password contains a digit (true/false)",
        "has_special": "Password contains a special char (true/false)",
        "pwd_history_count": "Number of distinct passwords in history (metadata)",
    },
    # Test 1.5 — Access rights without documented legitimacy (user-to-access-rights
    # extract).
    ("access_management", "UAR"): {
        "account_name": "Account / login name (optional)",
        "employee_id": "Employee ID (join key)",
        "display_name": "Display name",
        "access_right": "Access right / permission / role assigned to the user",
        "assignment_date": "Assignment date (optional)",
        "justification": "Documented justification for this assignment (remediable)",
    },
    # Test 1.5 — the auditor's role-matrix reference (which rights are authorized).
    ("access_management", "ROLE_MATRIX"): {
        "role": "Role name",
        "authorized_access_right": "Access right this role is authorized to hold",
    },
    # Module 2 — Change Management.
    # Test 2.1 / 2.2 — change log extract.
    ("change_mgmt", "CHG"): {
        "change_id": "Change request ID (required)",
        "description": "Change description / title",
        "requester": "Requester (user ID) — required for Test 2.2",
        "approver": "Approver (user ID) — empty means no approval (Test 2.1)",
        "approval_date": "Approval signature date / timestamp",
        "test_evidence_ref": "Test-evidence reference / link (Test 2.1)",
        "change_date": "Change implementation date",
        "requester_role": "Requester role (optional — enables SoD matrix check in Test 2.2)",
        "approver_role": "Approver role (optional — enables SoD matrix check in Test 2.2)",
    },
    # Test 2.2 — optional SoD matrix of additional incompatible role pairs.
    ("change_mgmt", "SOD_MATRIX"): {
        "role_a": "First role of an incompatible pair",
        "role_b": "Second role of an incompatible pair",
    },
    # Module 3 — Computer Operations.
    # Test 3.1 — backup log extract.
    ("computer_ops", "BACKUP"): {
        "backup_job_id": "Backup job ID (required)",
        "system": "System / application backed up (required — drives per-system completeness)",
        "scheduled_time": "Scheduled backup start (datetime, optional)",
        "actual_time": "Actual backup completion (datetime, optional)",
        "backup_status": "Backup status: success / fail / partial (required)",
        "restoration_test_ref": "Restoration-test reference (optional; fail-safe if missing)",
        "restoration_test_date": "Restoration-test date (optional; staleness check)",
    },
    # Test 3.2 — incident register extract.
    ("computer_ops", "INCIDENT"): {
        "incident_id": "Incident ID (required)",
        "open_date": "Open date/time (required)",
        "close_date": "Close date/time (optional — still-open incidents skip the breach check)",
        "priority": "Priority / SLA category (e.g. P1/P2/P3)",
        "resolution_status": "Resolution status (optional)",
    },
    # Test 3.2 — optional SLA matrix (priority -> target hours). Overrides config.
    ("computer_ops", "SLA_MATRIX"): {
        "priority": "Priority / SLA category",
        "sla_hours": "Target resolution time in hours",
    },
    # Module 4 — IT Dependencies.
    # Test 4.3 — interface mapping extract.
    ("it_deps", "INTERFACE"): {
        "source_system": "Source system (required)",
        "source_field": "Source field (required)",
        "target_system": "Target system (required)",
        "target_field": "Target field (required)",
        "reconciliation_control": "Reconciliation control present? (Y/N; fail-safe if missing)",
    },
}


@dataclass
class ParsedFile:
    df: pd.DataFrame
    file_hash: str
    filename: str
    stored_path: str


def _safe_name(filename: str) -> str:
    """Strip path components and anything that is not a safe filename char."""
    base = os.path.basename(filename.replace("\\", "/"))
    # keep alnum, dash, underscore, dot
    base = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    if not base or base.startswith(".."):
        base = "upload.csv"
    return base


def validate_extension(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in (".csv", ".xlsx"):
        raise HTTPException(
            status_code=400, detail=f"Unsupported file type: {ext}. Only .csv and .xlsx allowed."
        )
    return ext


def validate_size(content: bytes) -> None:
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File too large: {len(content)} bytes (max {settings.max_upload_bytes}).",
        )


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def parse_bytes(content: bytes, filename: str, ext: str) -> pd.DataFrame:
    """Parse file bytes into a DataFrame."""
    import io

    try:
        if ext == ".csv":
            # utf-8 with BOM fallback; try common encodings
            try:
                return pd.read_csv(io.BytesIO(content), dtype=str).fillna("")
            except UnicodeDecodeError:
                return pd.read_csv(io.BytesIO(content), dtype=str, encoding="latin1").fillna("")
        else:  # xlsx
            return pd.read_excel(io.BytesIO(content), dtype=str).fillna("")
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Could not parse file: {exc}") from exc


def store_file(content: bytes, filename: str, extract_id: str) -> str:
    """Persist the raw file under uploads/<extract_id>/<safe_name>. Returns abs path."""
    safe = _safe_name(filename)
    target_dir = UPLOAD_ROOT / extract_id
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / safe
    # guard: target must remain inside target_dir (path traversal defence-in-depth)
    if not target.resolve().is_relative_to(target_dir.resolve()):
        raise HTTPException(status_code=400, detail="Invalid filename.")
    target.write_bytes(content)
    return str(target)


def ingest(content: bytes, filename: str, extract_id: str) -> ParsedFile:
    ext = validate_extension(filename)
    validate_size(content)
    df = parse_bytes(content, filename, ext)
    file_hash = sha256_bytes(content)
    stored_path = store_file(content, filename, extract_id)
    return ParsedFile(df=df, file_hash=file_hash, filename=filename, stored_path=stored_path)


def preview(df: pd.DataFrame, n: int = 10) -> tuple[list[str], list[dict]]:
    """Return detected column names + first n rows as dicts."""
    columns = [str(c) for c in df.columns.tolist()]
    rows = df.head(n).to_dict(orient="records")
    # jsonify-safe: stringify non-serializable values
    safe_rows = [{k: _json_safe(v) for k, v in row.items()} for row in rows]
    return columns, safe_rows


def _json_safe(v):
    if v is None:
        return None
    try:
        import json

        json.dumps(v)
        return v
    except Exception:
        return str(v)


def canonical_schema_for(module: str, source_system: str) -> dict[str, str]:
    key = (module, source_system)
    if key not in CANONICAL_SCHEMAS:
        raise HTTPException(
            status_code=400,
            detail=f"No canonical schema for module={module}, source_system={source_system}.",
        )
    return CANONICAL_SCHEMAS[key]


def load_dataframe(stored_path: str) -> pd.DataFrame:
    """Re-read a stored extract file back into a DataFrame (for rule execution)."""
    path = Path(stored_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Stored extract file missing: {path.name}")
    ext = path.suffix.lower()
    if ext == ".csv":
        try:
            return pd.read_csv(path, dtype=str).fillna("")
        except UnicodeDecodeError:
            return pd.read_csv(path, dtype=str, encoding="latin1").fillna("")
    return pd.read_excel(path, dtype=str).fillna("")
