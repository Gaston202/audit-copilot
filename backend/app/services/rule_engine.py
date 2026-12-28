"""Deterministic rule engine — pure functions over normalized DataFrames.

Test 1.2 (Access Management — terminated employees with active accounts):
reconcile an HR termination extract against an AD/system user extract on a
mapped identity key, and flag:
  - active_account      : terminated user whose system account is still enabled
  - login_after_termination : account used (last logon) after the termination date
  - unmatched           : terminated user with no matching system account (human review)

These functions are pure (input + config -> output) so they are deterministic
(SRS NFR-R1) and independently unit-testable (SRS NFR-M2). They never touch the
DB or the filesystem.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

import pandas as pd

# Version of the rule logic shipped in this codebase. Recorded on each run and
# surfaced in the PDF report (SRS FR-5.4 reproducibility) so a reader can tell
# exactly which rule pack produced a given set of exceptions. Bump on any
# semantic change to a rule (thresholds, fail-safe behaviour, new exception
# type). Seeds P3 #23 rule-pack versioning.
RULE_PACK_VERSION = "1.0.0"

# ---------------------------------------------------------------------------
# Normalization helpers
# ---------------------------------------------------------------------------

_TRUE_TOKENS = {"true", "t", "yes", "y", "1", "enabled", "active"}
_TERMINATED_TOKENS = {"terminated", "inactive", "left", "resigned", "former", "departed"}


def _to_bool(v: Any) -> bool | None:
    if v is None:
        return None
    s = str(v).strip().lower()
    if s in _TRUE_TOKENS:
        return True
    if s in {"false", "f", "no", "n", "0", "disabled", "inactive"}:
        return False
    return None


def _bool_or_none(v: Any) -> bool | None:
    """Normalize a tri-state flag to a JSON-friendly bool | None."""
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    return _to_bool(v)


def _is_terminated(v: Any) -> bool:
    if v is None:
        return False
    s = str(v).strip().lower()
    return s in _TERMINATED_TOKENS


def _to_date(v: Any) -> date | None:
    """Parse a value to a date. Tolerates ISO, common locales, and pandas-parsed cells."""
    if v is None or str(v).strip() == "":
        return None
    if isinstance(v, (datetime,)):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()
    # try ISO and a few common formats
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d", "%d-%m-%Y", "%m-%d-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    # last resort: let pandas parse
    try:
        parsed = pd.to_datetime(s, errors="coerce", dayfirst=False)
        if pd.isna(parsed):
            parsed = pd.to_datetime(s, errors="coerce", dayfirst=True)
        if pd.isna(parsed):
            return None
        return parsed.date()
    except Exception:
        return None


def _to_datetime(v: Any) -> datetime | None:
    """Parse a value to a datetime (date+time). Tolerates ISO, common locales, pandas cells.

    Used by the SLA test to compute resolution duration in fractional hours.
    """
    if v is None or str(v).strip() == "":
        return None
    if isinstance(v, datetime):
        return v
    if isinstance(v, date):
        return datetime(v.year, v.month, v.day)
    s = str(v).strip()
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y %H:%M",
        "%d/%m/%Y %H:%M:%S",
        "%Y-%m-%d",
        "%m/%d/%Y",
        "%d/%m/%Y",
    ):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    try:
        parsed = pd.to_datetime(s, errors="coerce", dayfirst=False)
        if pd.isna(parsed):
            parsed = pd.to_datetime(s, errors="coerce", dayfirst=True)
        if pd.isna(parsed):
            return None
        return parsed.to_pydatetime()
    except Exception:
        return None


_SUCCESS_TOKENS = {
    "success",
    "successful",
    "ok",
    "completed",
    "complete",
    "pass",
    "passed",
    "true",
    "1",
    "y",
    "yes",
}
_FAIL_TOKENS = {
    "fail",
    "failed",
    "failure",
    "error",
    "partial",
    "incomplete",
    "incompleted",
    "aborted",
    "missed",
}
_YES_TOKENS = {
    "y",
    "yes",
    "true",
    "1",
    "t",
    "enabled",
    "active",
    "present",
    "reconciled",
    "controlled",
}


def _backup_status_token(v: Any) -> str:
    """Normalize a backup-status cell to success | fail | partial | unknown."""
    if v is None:
        return "unknown"
    s = str(v).strip().lower()
    if not s:
        return "unknown"
    if s in _SUCCESS_TOKENS:
        return "success"
    if "partial" in s or "incomplete" in s:
        return "partial"
    if s in _FAIL_TOKENS:
        return "fail"
    return "unknown"


def _is_yes(v: Any) -> bool:
    """Is this cell a truthy 'yes / reconciled / controlled' token?"""
    if v is None:
        return False
    return str(v).strip().lower() in _YES_TOKENS


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class Test12Config:
    __test__ = False  # tell pytest this is not a test class (name starts with "Test")
    grace_period_days: int = 0
    today: date | None = None  # injected for deterministic tests; defaults to date.today()


@dataclass
class ExceptionResult:
    exception_type: str  # active_account | login_after_termination | unmatched
    severity: str  # Low | Medium | High
    rule_id: str
    control_id: str = "1.2"
    summary: dict[str, Any] = field(default_factory=dict)
    evidence_rows: dict[str, Any] = field(default_factory=dict)
    evidence_refs: list[dict[str, Any]] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Test 1.2
# ---------------------------------------------------------------------------


def _mapped_col(mapping: dict[str, str], canonical: str, source_system: str) -> str | None:
    """Resolve the source column for a canonical name. Tolerates missing mappings."""
    col = mapping.get(canonical)
    return col if col else None


def _severities_for(exception_type: str) -> str:
    # SRS FR-6.3 — rule-based severity before LLM drafting.
    if exception_type == "login_after_termination":
        return "High"
    if exception_type == "active_account":
        return "Medium"
    if exception_type == "no_access_request":
        # Control deviation (recent account, no documented approval) without
        # evidence of misuse — same tier as active_account; High is reserved for
        # proven misuse (login_after_termination), Low for human-review (unmatched).
        return "Medium"
    if exception_type == "super_user_no_justification":
        # A privileged role held without documented justification is a direct
        # control failure with no mitigating signal — High.
        return "High"
    if exception_type == "password_policy_noncompliance":
        # A stale/weak password is a latent risk, not proven misuse — Medium.
        return "Medium"
    if exception_type == "access_outside_role_matrix":
        # An access right not present in the authorized role matrix is a
        # segregation-of-duties violation — High.
        return "High"
    if exception_type == "access_without_justification":
        # An in-matrix right without documented justification — Medium.
        return "Medium"
    # Module 2 — Change Management
    if exception_type == "change_no_approval":
        # A change promoted without any approval signature — governance failure.
        return "High"
    if exception_type == "change_no_test_evidence":
        # A change deployed without test evidence but (possibly) approved — Medium.
        return "Medium"
    if exception_type == "change_sod_requester_approver":
        # Requester approved their own change — SoD violation, High.
        return "High"
    if exception_type == "change_incompatible_roles":
        # Requester/approver roles are an incompatible pair per the SoD matrix — High.
        return "High"
    # Module 3 — Computer Operations
    if exception_type == "backup_failed_or_incomplete":
        # A failed/partial backup — direct control failure, High.
        return "High"
    if exception_type == "backup_no_restoration_test":
        # No restoration-test evidence (or stale) — latent recoverability risk, Medium.
        return "Medium"
    if exception_type == "incident_no_sla_category":
        # Incident with no SLA category / unconfigured priority — tracking gap, Medium.
        return "Medium"
    if exception_type == "incident_sla_breach":
        # Resolution exceeded the SLA threshold for its priority — High.
        return "High"
    # Module 4 — IT Dependencies
    if exception_type == "interface_no_reconciliation":
        # Interface with no reconciliation control — Medium.
        return "Medium"
    return "Low"  # unmatched


def run_test_1_2(
    access_df: pd.DataFrame,
    hr_df: pd.DataFrame,
    access_mapping: dict[str, str],
    hr_mapping: dict[str, str],
    config: Test12Config | None = None,
    access_source_system: str = "AD",
    hr_source_system: str = "HR",
) -> list[ExceptionResult]:
    """Run the leavers reconciliation test.

    Args:
        access_df: AD/system user extract (raw strings).
        hr_df: HR termination extract (raw strings).
        access_mapping / hr_mapping: canonical_name -> source column.
        config: tunable thresholds; today is injectable for deterministic tests.
    """
    config = config or Test12Config()
    today = config.today or date.today()
    results: list[ExceptionResult] = []

    # ---- resolve columns -------------------------------------------------
    access_id_col = _mapped_col(access_mapping, "employee_id", access_source_system) or _mapped_col(
        access_mapping, "account_name", access_source_system
    )
    hr_id_col = _mapped_col(hr_mapping, "employee_id", hr_source_system)

    if not hr_id_col or hr_id_col not in hr_df.columns:
        raise ValueError(
            f"HR mapping missing required 'employee_id' column (mapped to: {hr_id_col})"
        )
    if not access_id_col or access_id_col not in access_df.columns:
        raise ValueError(
            f"Access mapping missing required identity column (employee_id or account_name; mapped to: {access_id_col})"
        )

    access_enabled_col = _mapped_col(access_mapping, "enabled", access_source_system)
    access_logon_col = _mapped_col(access_mapping, "last_logon", access_source_system)
    hr_term_col = _mapped_col(hr_mapping, "termination_date", hr_source_system)
    hr_status_col = _mapped_col(hr_mapping, "employment_status", hr_source_system)

    # ---- normalize access (AD) ------------------------------------------
    ad = pd.DataFrame(
        {
            "employee_id": access_df[access_id_col].astype(str).str.strip(),
        }
    )
    if access_enabled_col and access_enabled_col in access_df.columns:
        ad["enabled"] = access_df[access_enabled_col].apply(_to_bool)
    else:
        ad["enabled"] = None
    if access_logon_col and access_logon_col in access_df.columns:
        ad["last_logon"] = access_df[access_logon_col].apply(_to_date)
    else:
        ad["last_logon"] = None
    # keep display columns if mapped (for summary)
    display_col = _mapped_col(access_mapping, "display_name", access_source_system)
    ad["display_name"] = (
        access_df[display_col].astype(str)
        if display_col and display_col in access_df.columns
        else ""
    )
    ad["account_name"] = (
        access_df[_mapped_col(access_mapping, "account_name", access_source_system)].astype(str)
        if _mapped_col(access_mapping, "account_name", access_source_system) in access_df.columns
        else access_df[access_id_col].astype(str)
    )
    ad["_row_index"] = range(len(ad))
    ad = ad.drop_duplicates(subset=["employee_id"], keep="first")

    # ---- normalize HR terminations -------------------------------------
    hr = pd.DataFrame(
        {
            "employee_id": hr_df[hr_id_col].astype(str).str.strip(),
        }
    )
    if hr_status_col and hr_status_col in hr_df.columns:
        hr["is_terminated"] = hr_df[hr_status_col].apply(_is_terminated)
    else:
        # If no status column, assume all rows in the HR termination extract ARE terminations.
        hr["is_terminated"] = True
    if hr_term_col and hr_term_col in hr_df.columns:
        hr["termination_date"] = hr_df[hr_term_col].apply(_to_date)
    else:
        hr["termination_date"] = None
    name_col = _mapped_col(hr_mapping, "full_name", hr_source_system)
    hr["full_name"] = hr_df[name_col].astype(str) if name_col and name_col in hr_df.columns else ""
    hr["_row_index"] = range(len(hr))

    # Only consider terminated employees
    terminated = hr[hr["is_terminated"]].copy()

    # ---- reconcile ------------------------------------------------------
    # `_row_index` exists in both frames; after merge pandas renames them to
    # _row_index_x (HR) and _row_index_y (AD). We use those to point back at the
    # original source rows for evidence.
    merged = terminated.merge(ad, on="employee_id", how="left", indicator=True)
    hr_idx_col = "_row_index_x" if "_row_index_x" in merged.columns else "_row_index"
    ad_idx_col = "_row_index_y" if "_row_index_y" in merged.columns else "_row_index"

    def _hr_evidence(idx: Any) -> dict:
        return {k: _json_safe(v) for k, v in hr_df.iloc[int(idx)].to_dict().items()}

    def _ad_evidence(idx: Any) -> dict:
        return {k: _json_safe(v) for k, v in access_df.iloc[int(idx)].to_dict().items()}

    for _, row in merged.iterrows():
        emp_id = row["employee_id"]
        matched = row["_merge"] == "both"
        name = row.get("full_name") or row.get("display_name") or ""
        term_date = row.get("termination_date")

        if not matched:
            # No system account at all
            results.append(
                ExceptionResult(
                    exception_type="unmatched",
                    severity=_severities_for("unmatched"),
                    rule_id="test_1_2.unmatched",
                    summary={
                        "employee_id": emp_id,
                        "name": str(name),
                        "termination_date": _iso(term_date),
                        "account_name": None,
                        "ad_enabled": None,
                        "last_logon": None,
                        "days_since_termination": _days_since(today, term_date),
                    },
                    evidence_rows={"hr": _hr_evidence(row[hr_idx_col])},
                    evidence_refs=[
                        {"source_system": hr_source_system, "row_index": int(row[hr_idx_col])}
                    ],
                )
            )
            continue

        enabled = row.get("enabled")
        last_logon = row.get("last_logon")

        # active_account: account still enabled
        is_active = enabled is True
        # login_after_termination: used after the term date (stronger signal)
        login_after = bool(term_date and last_logon and last_logon > term_date)

        ad_idx = row[ad_idx_col]
        refs = [
            {"source_system": hr_source_system, "row_index": int(row[hr_idx_col])},
            {"source_system": access_source_system, "row_index": int(ad_idx)},
        ]
        common_summary = {
            "employee_id": emp_id,
            "name": str(name),
            "termination_date": _iso(term_date),
            "account_name": str(row.get("account_name") or ""),
            "ad_enabled": bool(enabled) if enabled is not None else None,
            "last_logon": _iso(last_logon),
            "days_since_termination": _days_since(today, term_date),
        }

        if login_after:
            results.append(
                ExceptionResult(
                    exception_type="login_after_termination",
                    severity=_severities_for("login_after_termination"),
                    rule_id="test_1_2.login_after_termination",
                    summary=common_summary,
                    evidence_rows={
                        "hr": _hr_evidence(row[hr_idx_col]),
                        "access": _ad_evidence(ad_idx),
                    },
                    evidence_refs=refs,
                )
            )
        elif is_active:
            # FR-1.2.3 — configurable grace period between termination and the
            # account-disable expectation. Within the grace window we suppress
            # the active_account exception (the disablement is still within
            # tolerance). login_after_termination above is NEVER suppressed —
            # a post-termination login is a stronger signal that stands on its own.
            days_since = _days_since(today, term_date)
            if days_since is not None and days_since <= config.grace_period_days:
                continue  # within grace: suppress active_account only
            results.append(
                ExceptionResult(
                    exception_type="active_account",
                    severity=_severities_for("active_account"),
                    rule_id="test_1_2.active_account",
                    summary=common_summary,
                    evidence_rows={
                        "hr": _hr_evidence(row[hr_idx_col]),
                        "access": _ad_evidence(ad_idx),
                    },
                    evidence_refs=refs,
                )
            )
        # else: terminated AND disabled AND no post-term login -> PASS (no exception)

    return results


# ---------------------------------------------------------------------------
# Test 1.1 — New accounts without an Access Request form
# ---------------------------------------------------------------------------


@dataclass
class Test11Config:
    __test__ = False  # tell pytest this is not a test class (name starts with "Test")
    lookback_days: int = 90  # FR-1.1.2 default look-back window
    today: date | None = None  # injected for deterministic tests; defaults to date.today()


def run_test_1_1(
    access_df: pd.DataFrame,
    access_mapping: dict[str, str],
    config: Test11Config | None = None,
    access_source_system: str = "AD",
) -> list[ExceptionResult]:
    """Run the new-accounts-without-access-request test (single AD extract).

    Flags any account created within a configurable look-back window
    (default 90 days) for which no Access Request form reference is present
    (FR-1.1.2). Account status (enabled/disabled) is *evidence*, not a filter
    (FR-1.1.1) — a recently created account lacking approval is flagged whether
    or not it is currently enabled.

    Column-mapping conventions:
      - ``created_date`` is REQUIRED; without it the look-back window cannot be
        computed, so a missing mapping raises ``ValueError``.
      - ``access_request_ref`` is optional. If it is not mapped at all, the data
        cannot evidence any approval, so the fail-safe stance is to flag every
        account in the look-back window (mirrors Test 1.2 treating a missing
        employment_status column as "all rows are terminations"). If it is
        mapped, an empty/whitespace value counts as "no reference".

    Pure (input + config -> output) so it is deterministic (SRS NFR-R1) and
    independently unit-testable (SRS NFR-M2). Never touches the DB or filesystem.
    """
    config = config or Test11Config()
    today = config.today or date.today()
    results: list[ExceptionResult] = []

    # ---- resolve columns -------------------------------------------------
    created_col = _mapped_col(access_mapping, "created_date", access_source_system)
    if not created_col or created_col not in access_df.columns:
        raise ValueError(
            f"Access mapping missing required 'created_date' column (mapped to: {created_col})"
        )

    arf_col = _mapped_col(access_mapping, "access_request_ref", access_source_system)
    arf_mapped = bool(arf_col) and arf_col in access_df.columns

    id_col = _mapped_col(access_mapping, "employee_id", access_source_system) or _mapped_col(
        access_mapping, "account_name", access_source_system
    )
    account_name_col = _mapped_col(access_mapping, "account_name", access_source_system)
    display_col = _mapped_col(access_mapping, "display_name", access_source_system)
    enabled_col = _mapped_col(access_mapping, "enabled", access_source_system)

    # ---- normalize access (AD) ------------------------------------------
    ad = pd.DataFrame(
        {
            "employee_id": access_df[id_col].astype(str).str.strip()
            if id_col and id_col in access_df.columns
            else "",
        }
    )
    ad["account_name"] = (
        access_df[account_name_col].astype(str).str.strip()
        if account_name_col and account_name_col in access_df.columns
        else (
            access_df[id_col].astype(str).str.strip()
            if id_col and id_col in access_df.columns
            else ""
        )
    )
    ad["display_name"] = (
        access_df[display_col].astype(str).str.strip()
        if display_col and display_col in access_df.columns
        else ""
    )
    if enabled_col and enabled_col in access_df.columns:
        ad["enabled"] = access_df[enabled_col].apply(_to_bool)
    else:
        ad["enabled"] = None
    ad["created_date"] = access_df[created_col].apply(_to_date)
    if arf_mapped:
        ad["access_request_ref"] = access_df[arf_col].astype(str).str.strip()
    else:
        ad["access_request_ref"] = ""
    ad["_row_index"] = range(len(ad))

    # ---- evaluate -------------------------------------------------------
    for _, row in ad.iterrows():
        created = row.get("created_date")
        if created is None:
            # unparseable creation date -> cannot place it in the window; skip
            continue
        days_since_creation = (today - created).days
        if days_since_creation < 0:
            # future-dated creation -> not yet "created within lookback"; skip
            continue
        if days_since_creation > config.lookback_days:
            # older than the window -> out of scope for this test
            continue

        ref = row.get("access_request_ref") or ""
        has_access_request = bool(ref.strip())

        if has_access_request:
            continue  # approved -> PASS

        idx = int(row["_row_index"])
        results.append(
            ExceptionResult(
                exception_type="no_access_request",
                severity=_severities_for("no_access_request"),
                rule_id="test_1_1.no_access_request",
                control_id="1.1",
                summary={
                    "employee_id": row.get("employee_id") or "",
                    "account_name": row.get("account_name") or "",
                    "display_name": row.get("display_name") or "",
                    "created_date": _iso(created),
                    "enabled": bool(row.get("enabled")) if row.get("enabled") is not None else None,
                    "days_since_creation": _days_since(today, created),
                    "has_access_request": False,
                    "access_request_ref": ref or None,
                },
                evidence_rows={
                    "access": {k: _json_safe(v) for k, v in access_df.iloc[idx].to_dict().items()}
                },
                evidence_refs=[{"source_system": access_source_system, "row_index": idx}],
            )
        )

    return results


# ---------------------------------------------------------------------------
# Test 1.3 — Super Users without business justification
# ---------------------------------------------------------------------------


@dataclass
class Test13Config:
    __test__ = False
    privileged_roles: tuple[str, ...] = (
        "Domain Admins",
        "Enterprise Admins",
        "Schema Admins",
        "Account Operators",
        "Backup Operators",
    )
    privileged_user_ids: tuple[str, ...] = ()  # free-form override list (FR-1.3.1)
    today: date | None = None


def run_test_1_3(
    privileged_df: pd.DataFrame,
    privileged_mapping: dict[str, str],
    config: Test13Config | None = None,
    privileged_source_system: str = "AD_PRIV",
) -> list[ExceptionResult]:
    """Flag privileged-account holders without a documented business justification.

    FR-1.3.1–1.3.3: a configurable privileged-role set (and/or explicit user-id
    override list); any user holding one of those roles without a documented
    justification is flagged. ``justification`` is optional and *fail-safe* (as in
    Test 1.1): if it is not mapped at all, no approval can be evidenced, so every
    privileged row is flagged. An empty/whitespace justification also flags.

    Single extract. Pure (input + config -> output), deterministic, DB/FS-free.
    """
    config = config or Test13Config()
    results: list[ExceptionResult] = []

    role_col = _mapped_col(privileged_mapping, "privileged_role", privileged_source_system)
    if not role_col or role_col not in privileged_df.columns:
        raise ValueError(
            f"Privileged mapping missing required 'privileged_role' column (mapped to: {role_col})"
        )

    id_col = _mapped_col(
        privileged_mapping, "employee_id", privileged_source_system
    ) or _mapped_col(privileged_mapping, "account_name", privileged_source_system)
    if not id_col or id_col not in privileged_df.columns:
        raise ValueError(
            "Privileged mapping missing required identity column (employee_id or account_name)"
        )

    account_name_col = _mapped_col(privileged_mapping, "account_name", privileged_source_system)
    display_col = _mapped_col(privileged_mapping, "display_name", privileged_source_system)
    just_col = _mapped_col(privileged_mapping, "justification", privileged_source_system)
    just_mapped = bool(just_col) and just_col in privileged_df.columns

    priv_roles_lower = {r.lower() for r in config.privileged_roles}
    priv_ids_lower = {i.strip().lower() for i in config.privileged_user_ids if i and i.strip()}

    df = pd.DataFrame(
        {
            "employee_id": privileged_df[id_col].astype(str).str.strip(),
        }
    )
    df["account_name"] = (
        privileged_df[account_name_col].astype(str).str.strip()
        if account_name_col and account_name_col in privileged_df.columns
        else privileged_df[id_col].astype(str).str.strip()
    )
    df["display_name"] = (
        privileged_df[display_col].astype(str).str.strip()
        if display_col and display_col in privileged_df.columns
        else ""
    )
    df["privileged_role"] = privileged_df[role_col].astype(str).str.strip()
    if just_mapped:
        df["justification"] = privileged_df[just_col].astype(str).str.strip()
    else:
        df["justification"] = ""
    df["_row_index"] = range(len(df))

    for _, row in df.iterrows():
        role = row.get("privileged_role") or ""
        identity = row.get("employee_id") or ""
        is_privileged = role.lower() in priv_roles_lower or identity.lower() in priv_ids_lower
        if not is_privileged:
            continue

        just = row.get("justification") or ""
        has_justification = bool(just.strip())
        if has_justification:
            continue  # documented -> PASS

        idx = int(row["_row_index"])
        results.append(
            ExceptionResult(
                exception_type="super_user_no_justification",
                severity=_severities_for("super_user_no_justification"),
                rule_id="test_1_3.super_user_no_justification",
                control_id="1.3",
                summary={
                    "employee_id": row.get("employee_id") or "",
                    "account_name": row.get("account_name") or "",
                    "display_name": row.get("display_name") or "",
                    "privileged_role": role,
                    "has_justification": False,
                    "justification": just or None,
                },
                evidence_rows={
                    "privileged": {
                        k: _json_safe(v) for k, v in privileged_df.iloc[idx].to_dict().items()
                    }
                },
                evidence_refs=[{"source_system": privileged_source_system, "row_index": idx}],
            )
        )

    return results


# ---------------------------------------------------------------------------
# Test 1.4 — Passwords not meeting policy
# ---------------------------------------------------------------------------


@dataclass
class Test14Config:
    __test__ = False
    min_length: int = 12
    require_upper: bool = True
    require_lower: bool = True
    require_digit: bool = True
    require_special: bool = True
    max_age_days: int = 90
    reuse_history: int = 5  # informational only — surfaced in summary
    today: date | None = None


# Canonical names that look like raw password values — rejected (FR-1.4.4).
_PWD_VALUE_PREFIXES = ("password", "pwd_value", "pwd_hash", "pwd_secret")


def run_test_1_4(
    pwd_df: pd.DataFrame,
    pwd_mapping: dict[str, str],
    config: Test14Config | None = None,
    pwd_source_system: str = "PWD",
) -> list[ExceptionResult]:
    """Flag accounts whose password metadata fails the configured policy.

    FR-1.4.1–1.4.4: a configurable policy (min length, complexity, max age, reuse
    history). The extract must carry password METADATA only — actual password
    values MUST NOT be processed (FR-1.4.4): any mapped canonical whose name looks
    like a password value raises ``ValueError``.

    Fail-safe is *skip-not-flag* (deliberately the opposite of Tests 1.1/1.3):
    ``pwd_last_set`` is REQUIRED (without it the max-age check cannot run and we
    raise ``ValueError``), but the optional dimensions (``pwd_length`` for the
    min-length check, the ``has_*`` flags for the complexity check) are *skipped*
    when unmapped. Missing metadata means a dimension is untestable, NOT
    non-compliant — flagging it would manufacture a false positive.

    One exception per user; failing dimensions are listed in ``failed_dimensions``.
    Pure, deterministic, DB/FS-free.
    """
    config = config or Test14Config()
    today = config.today or date.today()
    results: list[ExceptionResult] = []

    # FR-1.4.4 — refuse to process anything that looks like a password value.
    for canonical in pwd_mapping:
        cl = canonical.lower()
        if any(cl.startswith(p) or cl == p for p in _PWD_VALUE_PREFIXES):
            raise ValueError(
                f"Test 1.4 must not process password values; refusing mapped canonical '{canonical}'"
            )

    # ---- resolve columns -------------------------------------------------
    pwd_last_set_col = _mapped_col(pwd_mapping, "pwd_last_set", pwd_source_system)
    if not pwd_last_set_col or pwd_last_set_col not in pwd_df.columns:
        raise ValueError(
            f"Password mapping missing required 'pwd_last_set' column (mapped to: {pwd_last_set_col})"
        )

    id_col = _mapped_col(pwd_mapping, "employee_id", pwd_source_system) or _mapped_col(
        pwd_mapping, "account_name", pwd_source_system
    )
    if not id_col or id_col not in pwd_df.columns:
        raise ValueError(
            "Password mapping missing required identity column (employee_id or account_name)"
        )

    account_name_col = _mapped_col(pwd_mapping, "account_name", pwd_source_system)
    display_col = _mapped_col(pwd_mapping, "display_name", pwd_source_system)
    pwd_length_col = _mapped_col(pwd_mapping, "pwd_length", pwd_source_system)
    history_col = _mapped_col(pwd_mapping, "pwd_history_count", pwd_source_system)
    flag_cols = {
        "has_upper": _mapped_col(pwd_mapping, "has_upper", pwd_source_system),
        "has_lower": _mapped_col(pwd_mapping, "has_lower", pwd_source_system),
        "has_digit": _mapped_col(pwd_mapping, "has_digit", pwd_source_system),
        "has_special": _mapped_col(pwd_mapping, "has_special", pwd_source_system),
    }

    def _col(name: str | None) -> str | None:
        return name if name and name in pwd_df.columns else None

    df = pd.DataFrame({"employee_id": pwd_df[id_col].astype(str).str.strip()})
    df["account_name"] = (
        pwd_df[account_name_col].astype(str).str.strip()
        if account_name_col and account_name_col in pwd_df.columns
        else pwd_df[id_col].astype(str).str.strip()
    )
    df["display_name"] = (
        pwd_df[display_col].astype(str).str.strip()
        if display_col and display_col in pwd_df.columns
        else ""
    )
    df["pwd_last_set"] = pwd_df[pwd_last_set_col].apply(_to_date)
    if _col(pwd_length_col):
        df["pwd_length"] = pd.to_numeric(pwd_df[pwd_length_col], errors="coerce")
    else:
        df["pwd_length"] = None
    if _col(history_col):
        df["pwd_history_count"] = pd.to_numeric(pwd_df[history_col], errors="coerce")
    else:
        df["pwd_history_count"] = None
    for key, col in flag_cols.items():
        if _col(col):
            df[key] = pwd_df[col].apply(_to_bool)
        else:
            df[key] = None
    df["_row_index"] = range(len(df))

    for _, row in df.iterrows():
        last_set = row.get("pwd_last_set")
        if last_set is None:
            continue  # unparseable -> cannot evaluate max age; skip
        days_since = (today - last_set).days
        if days_since < 0:
            continue  # future-dated -> skip

        failed: list[str] = []

        # max_age (always available — pwd_last_set is required)
        if days_since > config.max_age_days:
            failed.append("max_age")

        # min_length — skipped if pwd_length unmapped (skip-not-flag)
        pwd_length = row.get("pwd_length")
        if pwd_length is not None and pd.notna(pwd_length):
            if int(pwd_length) < config.min_length:
                failed.append("min_length")

        # complexity — skipped if NONE of the has_* flags are mapped
        complexity_mapped = any(row.get(k) is not None for k in flag_cols)
        if complexity_mapped:
            checks = (
                ("has_upper", config.require_upper),
                ("has_lower", config.require_lower),
                ("has_digit", config.require_digit),
                ("has_special", config.require_special),
            )
            fails_complexity = any(req and row.get(flag) is False for flag, req in checks)
            if fails_complexity:
                failed.append("complexity")

        if not failed:
            continue  # PASS

        idx = int(row["_row_index"])
        results.append(
            ExceptionResult(
                exception_type="password_policy_noncompliance",
                severity=_severities_for("password_policy_noncompliance"),
                rule_id="test_1_4.password_policy_noncompliance",
                control_id="1.4",
                summary={
                    "employee_id": row.get("employee_id") or "",
                    "account_name": row.get("account_name") or "",
                    "display_name": row.get("display_name") or "",
                    "pwd_last_set": _iso(last_set),
                    "days_since_pwd_set": days_since,
                    "failed_dimensions": failed,
                    "pwd_length": (
                        int(pwd_length) if pwd_length is not None and pd.notna(pwd_length) else None
                    ),
                    "has_upper": _bool_or_none(row.get("has_upper")),
                    "has_lower": _bool_or_none(row.get("has_lower")),
                    "has_digit": _bool_or_none(row.get("has_digit")),
                    "has_special": _bool_or_none(row.get("has_special")),
                    "pwd_history_count": (
                        int(row.get("pwd_history_count"))
                        if row.get("pwd_history_count") is not None
                        and pd.notna(row.get("pwd_history_count"))
                        else None
                    ),
                },
                evidence_rows={
                    "password": {k: _json_safe(v) for k, v in pwd_df.iloc[idx].to_dict().items()}
                },
                evidence_refs=[{"source_system": pwd_source_system, "row_index": idx}],
            )
        )

    return results


# ---------------------------------------------------------------------------
# Test 1.5 — Access rights outside role matrix / without legitimacy
# ---------------------------------------------------------------------------


@dataclass
class Test15Config:
    __test__ = False
    today: date | None = None


def run_test_1_5(
    rights_df: pd.DataFrame,
    role_matrix_df: pd.DataFrame,
    rights_mapping: dict[str, str],
    role_matrix_mapping: dict[str, str],
    config: Test15Config | None = None,
    rights_source_system: str = "UAR",
    role_matrix_source_system: str = "ROLE_MATRIX",
) -> list[ExceptionResult]:
    """Flag user-to-access-right assignments that fall outside the auditor's
    role matrix, or that lack a documented justification.

    FR-1.5.1–1.5.4. The role matrix is a ``(role, authorized_access_right)``
    lookup; we take the *direct-right* interpretation of "outside the role matrix"
    (matches the SRS wording and keeps the join one hop): an access right is
    authorized iff it appears as an ``authorized_access_right`` for ANY role.

    Per UAR row:
      - right NOT in the matrix  -> ``access_outside_role_matrix`` (High); the
        justification check is skipped (out-of-matrix is the stronger signal).
      - right in the matrix but no justification -> ``access_without_justification`` (Medium).
      - else PASS.

    ``justification`` is optional and fail-safe: if unmapped, in-matrix rows are
    flagged. Two extracts. Pure, deterministic, DB/FS-free.
    """
    config = config or Test15Config()  # noqa: F841 — today reserved for future date-based checks
    results: list[ExceptionResult] = []

    # ---- resolve columns -------------------------------------------------
    rights_right_col = _mapped_col(rights_mapping, "access_right", rights_source_system)
    if not rights_right_col or rights_right_col not in rights_df.columns:
        raise ValueError(
            f"UAR mapping missing required 'access_right' column (mapped to: {rights_right_col})"
        )
    matrix_right_col = _mapped_col(
        role_matrix_mapping, "authorized_access_right", role_matrix_source_system
    )
    if not matrix_right_col or matrix_right_col not in role_matrix_df.columns:
        raise ValueError(
            "ROLE_MATRIX mapping missing required 'authorized_access_right' column "
            f"(mapped to: {matrix_right_col})"
        )

    rights_id_col = _mapped_col(rights_mapping, "employee_id", rights_source_system) or _mapped_col(
        rights_mapping, "account_name", rights_source_system
    )
    if not rights_id_col or rights_id_col not in rights_df.columns:
        raise ValueError(
            "UAR mapping missing required identity column (employee_id or account_name)"
        )

    rights_account_col = _mapped_col(rights_mapping, "account_name", rights_source_system)
    rights_display_col = _mapped_col(rights_mapping, "display_name", rights_source_system)
    rights_assign_col = _mapped_col(rights_mapping, "assignment_date", rights_source_system)
    rights_just_col = _mapped_col(rights_mapping, "justification", rights_source_system)
    rights_just_mapped = bool(rights_just_col) and rights_just_col in rights_df.columns

    # authorized set (lower-cased for a tolerant compare)
    authorized_lower = {
        str(v).strip().lower()
        for v in role_matrix_df[matrix_right_col].tolist()
        if str(v).strip() != ""
    }

    def _row_evidence(frame: pd.DataFrame, idx: int) -> dict:
        return {k: _json_safe(v) for k, v in frame.iloc[int(idx)].to_dict().items()}

    # a representative role-matrix row index for out-of-matrix evidence context
    matrix_representative_idx = 0 if len(role_matrix_df) > 0 else None

    df = pd.DataFrame({"employee_id": rights_df[rights_id_col].astype(str).str.strip()})
    df["account_name"] = (
        rights_df[rights_account_col].astype(str).str.strip()
        if rights_account_col and rights_account_col in rights_df.columns
        else rights_df[rights_id_col].astype(str).str.strip()
    )
    df["display_name"] = (
        rights_df[rights_display_col].astype(str).str.strip()
        if rights_display_col and rights_display_col in rights_df.columns
        else ""
    )
    df["access_right"] = rights_df[rights_right_col].astype(str).str.strip()
    if rights_assign_col and rights_assign_col in rights_df.columns:
        df["assignment_date"] = rights_df[rights_assign_col].apply(_to_date)
    else:
        df["assignment_date"] = None
    if rights_just_mapped:
        df["justification"] = rights_df[rights_just_col].astype(str).str.strip()
    else:
        df["justification"] = ""
    df["_row_index"] = range(len(df))

    for _, row in df.iterrows():
        access_right = row.get("access_right") or ""
        in_matrix = access_right.lower() in authorized_lower
        just = row.get("justification") or ""
        has_justification = bool(just.strip())
        idx = int(row["_row_index"])

        if not in_matrix:
            refs = [{"source_system": rights_source_system, "row_index": idx}]
            evidence_rows = {"uar": _row_evidence(rights_df, idx)}
            if matrix_representative_idx is not None:
                refs.append(
                    {
                        "source_system": role_matrix_source_system,
                        "row_index": matrix_representative_idx,
                    }
                )
                evidence_rows["role_matrix"] = _row_evidence(
                    role_matrix_df, matrix_representative_idx
                )
            results.append(
                ExceptionResult(
                    exception_type="access_outside_role_matrix",
                    severity=_severities_for("access_outside_role_matrix"),
                    rule_id="test_1_5.access_outside_role_matrix",
                    control_id="1.5",
                    summary={
                        "employee_id": row.get("employee_id") or "",
                        "account_name": row.get("account_name") or "",
                        "display_name": row.get("display_name") or "",
                        "access_right": access_right,
                        "assignment_date": _iso(row.get("assignment_date")),
                        "has_justification": has_justification,
                        "justification": just or None,
                        "in_role_matrix": False,
                    },
                    evidence_rows=evidence_rows,
                    evidence_refs=refs,
                )
            )
            continue

        if not has_justification:
            results.append(
                ExceptionResult(
                    exception_type="access_without_justification",
                    severity=_severities_for("access_without_justification"),
                    rule_id="test_1_5.access_without_justification",
                    control_id="1.5",
                    summary={
                        "employee_id": row.get("employee_id") or "",
                        "account_name": row.get("account_name") or "",
                        "display_name": row.get("display_name") or "",
                        "access_right": access_right,
                        "assignment_date": _iso(row.get("assignment_date")),
                        "has_justification": False,
                        "justification": just or None,
                        "in_role_matrix": True,
                    },
                    evidence_rows={"uar": _row_evidence(rights_df, idx)},
                    evidence_refs=[{"source_system": rights_source_system, "row_index": idx}],
                )
            )
            continue
        # else: in matrix + justified -> PASS

    return results


# ---------------------------------------------------------------------------
# Test 2.1 — Changes missing test evidence or approval
# ---------------------------------------------------------------------------


@dataclass
class Test21Config:
    __test__ = False
    today: date | None = None  # injected for deterministic tests; unused downstream


def run_test_2_1(
    chg_df: pd.DataFrame,
    chg_mapping: dict[str, str],
    config: Test21Config | None = None,
    source_system: str = "CHG",
) -> list[ExceptionResult]:
    """Flag change records missing a test-evidence reference and/or an approval.

    FR-2.1.1–2.1.3. Single change-log extract. Per change row we emit SEPARATE
    sub-exceptions (FR-2.1.3) — one for a missing test-evidence reference, one
    for a missing approval (empty approver OR empty approval timestamp). A
    single change can therefore produce 0, 1, or 2 exceptions.

    ``test_evidence_ref`` and ``approver``/``approval_date`` are fail-safe: if a
    column is not mapped at all, no evidence of the control can be evidenced,
    so every change is flagged on that dimension (mirrors Tests 1.1/1.3). An
    empty/whitespace value also flags. ``change_id`` is required.

    Pure, deterministic, DB/FS-free.
    """
    config = config or Test21Config()  # noqa: F841 — reserved for future date checks
    results: list[ExceptionResult] = []

    id_col = _mapped_col(chg_mapping, "change_id", source_system)
    if not id_col or id_col not in chg_df.columns:
        raise ValueError(
            f"Change mapping missing required 'change_id' column (mapped to: {id_col})"
        )

    desc_col = _mapped_col(chg_mapping, "description", source_system)
    requester_col = _mapped_col(chg_mapping, "requester", source_system)
    approver_col = _mapped_col(chg_mapping, "approver", source_system)
    approval_date_col = _mapped_col(chg_mapping, "approval_date", source_system)
    evidence_col = _mapped_col(chg_mapping, "test_evidence_ref", source_system)
    change_date_col = _mapped_col(chg_mapping, "change_date", source_system)

    def _col(name: str | None) -> str | None:
        return name if name and name in chg_df.columns else None

    def _val(row, name: str | None) -> str:
        c = _col(name)
        return str(row[c]).strip() if c else ""

    df = pd.DataFrame({"change_id": chg_df[id_col].astype(str).str.strip()})
    df["description"] = chg_df[_col(desc_col)].astype(str) if _col(desc_col) else ""
    df["requester"] = (
        chg_df[_col(requester_col)].astype(str).str.strip() if _col(requester_col) else ""
    )
    df["approver"] = (
        chg_df[_col(approver_col)].astype(str).str.strip() if _col(approver_col) else ""
    )
    if _col(approval_date_col):
        df["approval_date"] = chg_df[approval_date_col].apply(_to_date)
    else:
        df["approval_date"] = None
    # fail-safe: test_evidence_ref unmapped -> treat every row as "no evidence"
    if _col(evidence_col):
        df["test_evidence_ref"] = chg_df[evidence_col].astype(str).str.strip()
    else:
        df["test_evidence_ref"] = ""
    if _col(change_date_col):
        df["change_date"] = chg_df[change_date_col].apply(_to_date)
    else:
        df["change_date"] = None
    df["_row_index"] = range(len(df))

    for _, row in df.iterrows():
        idx = int(row["_row_index"])
        evidence_row = {"change": {k: _json_safe(v) for k, v in chg_df.iloc[idx].to_dict().items()}}
        ref = [{"source_system": source_system, "row_index": idx}]
        change_id = row["change_id"]

        # ---- test-evidence dimension (fail-safe) ----
        has_evidence = bool(row["test_evidence_ref"].strip())
        if not has_evidence:
            results.append(
                ExceptionResult(
                    exception_type="change_no_test_evidence",
                    severity=_severities_for("change_no_test_evidence"),
                    rule_id="test_2_1.no_test_evidence",
                    control_id="2.1",
                    summary={
                        "change_id": change_id,
                        "description": row["description"],
                        "requester": row["requester"],
                        "approver": row["approver"] or "",
                        "approval_date": _iso(row["approval_date"]),
                        "change_date": _iso(row["change_date"]),
                        "has_test_evidence": False,
                        "has_approval": bool(row["approver"]) and row["approval_date"] is not None,
                    },
                    evidence_rows=evidence_row,
                    evidence_refs=ref,
                )
            )

        # ---- approval dimension (fail-safe) ----
        has_approver = bool(row["approver"].strip())
        has_approval_date = row["approval_date"] is not None
        has_approval = has_approver and has_approval_date
        if not has_approval:
            results.append(
                ExceptionResult(
                    exception_type="change_no_approval",
                    severity=_severities_for("change_no_approval"),
                    rule_id="test_2_1.no_approval",
                    control_id="2.1",
                    summary={
                        "change_id": change_id,
                        "description": row["description"],
                        "requester": row["requester"],
                        "approver": row["approver"] or "",
                        "approval_date": _iso(row["approval_date"]),
                        "change_date": _iso(row["change_date"]),
                        "has_test_evidence": bool(row["test_evidence_ref"].strip()),
                        "has_approval": False,
                    },
                    evidence_rows=evidence_row,
                    evidence_refs=ref,
                )
            )

    return results


# ---------------------------------------------------------------------------
# Test 2.2 — Segregation of Duties violation in change approval
# ---------------------------------------------------------------------------


@dataclass
class Test22Config:
    __test__ = False
    # additional incompatible-role pairs beyond requester==approver (FR-2.2.2)
    incompatible_roles: tuple[tuple[str, str], ...] = ()
    today: date | None = None


def run_test_2_2(
    chg_df: pd.DataFrame,
    chg_mapping: dict[str, str],
    config: Test22Config | None = None,
    sod_df: pd.DataFrame | None = None,
    sod_mapping: dict[str, str] | None = None,
    chg_source_system: str = "CHG",
    sod_source_system: str = "SOD_MATRIX",
) -> list[ExceptionResult]:
    """Flag SoD violations in change approval (FR-2.2.1–2.2.3).

    Single change-log extract (required: change_id, requester, approver) plus
    an OPTIONAL SoD matrix extract (role_a, role_b). Two violation types:
      - ``change_sod_requester_approver`` (High) — requester == approver.
      - ``change_incompatible_roles`` (High) — when the change log carries
        requester_role/approver_role AND the (role_a, role_b) pair (either
        order) is in the matrix. Skip-not-flag when roles are not mapped (the
        SoD matrix dimension is simply untestable, like 1.4's optional dims).

    Pure, deterministic, DB/FS-free.
    """
    config = config or Test22Config()
    results: list[ExceptionResult] = []

    id_col = _mapped_col(chg_mapping, "change_id", chg_source_system)
    requester_col = _mapped_col(chg_mapping, "requester", chg_source_system)
    approver_col = _mapped_col(chg_mapping, "approver", chg_source_system)
    if not id_col or id_col not in chg_df.columns:
        raise ValueError(
            f"Change mapping missing required 'change_id' column (mapped to: {id_col})"
        )
    if not requester_col or requester_col not in chg_df.columns:
        raise ValueError(
            f"Change mapping missing required 'requester' column (mapped to: {requester_col})"
        )
    if not approver_col or approver_col not in chg_df.columns:
        raise ValueError(
            f"Change mapping missing required 'approver' column (mapped to: {approver_col})"
        )

    req_role_col = _mapped_col(chg_mapping, "requester_role", chg_source_system)
    app_role_col = _mapped_col(chg_mapping, "approver_role", chg_source_system)
    change_date_col = _mapped_col(chg_mapping, "change_date", chg_source_system)
    roles_mapped = (
        bool(req_role_col)
        and req_role_col in chg_df.columns
        and bool(app_role_col)
        and app_role_col in chg_df.columns
    )

    # Build the incompatible-pair set from config + optional SOD_MATRIX extract.
    pairs_lower: set[tuple[str, str]] = set()
    for a, b in config.incompatible_roles:
        pairs_lower.add((str(a).strip().lower(), str(b).strip().lower()))

    matrix_present = False
    if sod_df is not None and sod_mapping:
        ra = _mapped_col(sod_mapping, "role_a", sod_source_system)
        rb = _mapped_col(sod_mapping, "role_b", sod_source_system)
        if ra and ra in sod_df.columns and rb and rb in sod_df.columns:
            matrix_present = True
            for _, mrow in sod_df.iterrows():
                a = str(mrow[ra]).strip().lower()
                b = str(mrow[rb]).strip().lower()
                if a and b:
                    pairs_lower.add((a, b))

    df = pd.DataFrame(
        {
            "change_id": chg_df[id_col].astype(str).str.strip(),
            "requester": chg_df[requester_col].astype(str).str.strip(),
            "approver": chg_df[approver_col].astype(str).str.strip(),
        }
    )
    if roles_mapped:
        df["requester_role"] = chg_df[req_role_col].astype(str).str.strip()
        df["approver_role"] = chg_df[app_role_col].astype(str).str.strip()
    else:
        df["requester_role"] = ""
        df["approver_role"] = ""
    if change_date_col and change_date_col in chg_df.columns:
        df["change_date"] = chg_df[change_date_col].apply(_to_date)
    else:
        df["change_date"] = None
    df["_row_index"] = range(len(df))

    for _, row in df.iterrows():
        idx = int(row["_row_index"])
        requester = row["requester"]
        approver = row["approver"]
        evidence_row = {"change": {k: _json_safe(v) for k, v in chg_df.iloc[idx].to_dict().items()}}
        ref = [{"source_system": chg_source_system, "row_index": idx}]
        common = {
            "change_id": row["change_id"],
            "requester": requester,
            "approver": approver,
            "change_date": _iso(row["change_date"]),
            "requester_role": row["requester_role"] or "",
            "approver_role": row["approver_role"] or "",
        }

        # FR-2.2.1 — requester == approver
        if requester and approver and requester.lower() == approver.lower():
            results.append(
                ExceptionResult(
                    exception_type="change_sod_requester_approver",
                    severity=_severities_for("change_sod_requester_approver"),
                    rule_id="test_2_2.requester_equals_approver",
                    control_id="2.2",
                    summary={**common, "violation": "requester_equals_approver"},
                    evidence_rows=evidence_row,
                    evidence_refs=ref,
                )
            )

        # FR-2.2.2 — incompatible roles (skip-not-flag if roles/matrix absent)
        if roles_mapped and pairs_lower:
            ra = row["requester_role"].lower()
            rb = row["approver_role"].lower()
            if ra and rb and ((ra, rb) in pairs_lower or (rb, ra) in pairs_lower):
                results.append(
                    ExceptionResult(
                        exception_type="change_incompatible_roles",
                        severity=_severities_for("change_incompatible_roles"),
                        rule_id="test_2_2.incompatible_roles",
                        control_id="2.2",
                        summary={**common, "violation": "incompatible_roles"},
                        evidence_rows=evidence_row,
                        evidence_refs=ref,
                    )
                )

    # matrix_present is surfaced for callers/tests; not used to raise.
    _ = matrix_present
    return results


# ---------------------------------------------------------------------------
# Test 3.1 — Backup completeness and restoration-test evidence
# ---------------------------------------------------------------------------


@dataclass
class Test31Config:
    __test__ = False
    restoration_lookback_days: int = 30  # FR-3.1.2(b) default window
    today: date | None = None


def run_test_3_1(
    backup_df: pd.DataFrame,
    backup_mapping: dict[str, str],
    config: Test31Config | None = None,
    source_system: str = "BACKUP",
) -> tuple[list[ExceptionResult], dict[str, Any]]:
    """Flag failed/incomplete backups and backups lacking restoration evidence,
    and report per-system completeness (FR-3.1.1–3.1.3).

    Returns ``(exceptions, metrics)`` where metrics carries the per-system
    completeness percentage (success / total * 100), plus totals — so the run
    router can surface it in the RunResult ``metrics`` field (FR-3.1.3).

    ``backup_status`` is required; ``restoration_test_ref``/``restoration_test_date``
    are fail-safe: a successful backup with no restoration-test evidence is the
    exact control gap, so missing evidence flags (Medium). A restoration date
    older than ``restoration_lookback_days`` also flags.

    Pure, deterministic, DB/FS-free.
    """
    config = config or Test31Config()
    today = config.today or date.today()
    results: list[ExceptionResult] = []

    job_col = _mapped_col(backup_mapping, "backup_job_id", source_system)
    system_col = _mapped_col(backup_mapping, "system", source_system)
    status_col = _mapped_col(backup_mapping, "backup_status", source_system)
    if not job_col or job_col not in backup_df.columns:
        raise ValueError(
            f"Backup mapping missing required 'backup_job_id' column (mapped to: {job_col})"
        )
    if not system_col or system_col not in backup_df.columns:
        raise ValueError(
            f"Backup mapping missing required 'system' column (mapped to: {system_col})"
        )
    if not status_col or status_col not in backup_df.columns:
        raise ValueError(
            f"Backup mapping missing required 'backup_status' column (mapped to: {status_col})"
        )

    sched_col = _mapped_col(backup_mapping, "scheduled_time", source_system)
    actual_col = _mapped_col(backup_mapping, "actual_time", source_system)
    rest_ref_col = _mapped_col(backup_mapping, "restoration_test_ref", source_system)
    rest_date_col = _mapped_col(backup_mapping, "restoration_test_date", source_system)

    def _col(name: str | None) -> str | None:
        return name if name and name in backup_df.columns else None

    df = pd.DataFrame(
        {
            "backup_job_id": backup_df[job_col].astype(str).str.strip(),
            "system": backup_df[system_col].astype(str).str.strip(),
            "backup_status_raw": backup_df[status_col].astype(str).str.strip(),
        }
    )
    df["backup_status"] = df["backup_status_raw"].apply(_backup_status_token)
    if _col(sched_col):
        df["scheduled_time"] = backup_df[sched_col].apply(_to_datetime)
    else:
        df["scheduled_time"] = None
    if _col(actual_col):
        df["actual_time"] = backup_df[actual_col].apply(_to_datetime)
    else:
        df["actual_time"] = None
    # fail-safe: restoration_test_ref unmapped -> treat as "no evidence"
    if _col(rest_ref_col):
        df["restoration_test_ref"] = backup_df[rest_ref_col].astype(str).str.strip()
    else:
        df["restoration_test_ref"] = ""
    if _col(rest_date_col):
        df["restoration_test_date"] = backup_df[rest_date_col].apply(_to_date)
    else:
        df["restoration_test_date"] = None
    df["_row_index"] = range(len(df))

    for _, row in df.iterrows():
        idx = int(row["_row_index"])
        evidence_row = {
            "backup": {k: _json_safe(v) for k, v in backup_df.iloc[idx].to_dict().items()}
        }
        ref = [{"source_system": source_system, "row_index": idx}]
        status = row["backup_status"]

        # FR-3.1.2(a) — failed or incomplete backup
        if status != "success":
            results.append(
                ExceptionResult(
                    exception_type="backup_failed_or_incomplete",
                    severity=_severities_for("backup_failed_or_incomplete"),
                    rule_id="test_3_1.backup_failed_or_incomplete",
                    control_id="3.1",
                    summary={
                        "backup_job_id": row["backup_job_id"],
                        "system": row["system"],
                        "backup_status": status,
                        "scheduled_time": _dt_iso(row["scheduled_time"]),
                        "actual_time": _dt_iso(row["actual_time"]),
                        "has_restoration_test": bool(row["restoration_test_ref"].strip()),
                        "restoration_test_date": _iso(row["restoration_test_date"]),
                    },
                    evidence_rows=evidence_row,
                    evidence_refs=ref,
                )
            )

        # FR-3.1.2(b) — no restoration test evidence, or stale within lookback
        rest_ref = row["restoration_test_ref"].strip()
        rest_date = row["restoration_test_date"]
        stale = False
        if rest_date is not None:
            days_since = (today - rest_date).days
            if days_since > config.restoration_lookback_days:
                stale = True
        if not rest_ref or stale:
            results.append(
                ExceptionResult(
                    exception_type="backup_no_restoration_test",
                    severity=_severities_for("backup_no_restoration_test"),
                    rule_id="test_3_1.backup_no_restoration_test",
                    control_id="3.1",
                    summary={
                        "backup_job_id": row["backup_job_id"],
                        "system": row["system"],
                        "backup_status": status,
                        "scheduled_time": _dt_iso(row["scheduled_time"]),
                        "actual_time": _dt_iso(row["actual_time"]),
                        "has_restoration_test": bool(rest_ref),
                        "restoration_test_date": _iso(rest_date),
                        "restoration_stale": stale,
                    },
                    evidence_rows=evidence_row,
                    evidence_refs=ref,
                )
            )

    # FR-3.1.3 — per-system completeness percentage
    per_system: dict[str, dict[str, Any]] = {}
    for system, group in df.groupby("system"):
        total = len(group)
        ok = int((group["backup_status"] == "success").sum())
        per_system[system] = {
            "total_jobs": total,
            "successful_jobs": ok,
            "completeness_pct": round((ok / total * 100.0), 2) if total else 0.0,
        }
    metrics = {
        "completeness_pct": {s: v["completeness_pct"] for s, v in per_system.items()},
        "per_system": per_system,
        "total_jobs": int(len(df)),
        "successful_jobs": int((df["backup_status"] == "success").sum()),
    }
    return results, metrics


# ---------------------------------------------------------------------------
# Test 3.2 — Incidents with no SLA tracking or resolution beyond threshold
# ---------------------------------------------------------------------------


@dataclass
class Test32Config:
    __test__ = False
    # SLA thresholds in HOURS per priority category (FR-3.2.2).
    sla_thresholds: dict[str, float] = field(
        default_factory=lambda: {"P1": 4.0, "P2": 24.0, "P3": 72.0}
    )
    today: date | None = None


def run_test_3_2(
    incident_df: pd.DataFrame,
    incident_mapping: dict[str, str],
    config: Test32Config | None = None,
    sla_df: pd.DataFrame | None = None,
    sla_mapping: dict[str, str] | None = None,
    inc_source_system: str = "INCIDENT",
    sla_source_system: str = "SLA_MATRIX",
) -> list[ExceptionResult]:
    """Flag incidents with no SLA category and incidents breaching their SLA
    (FR-3.2.1–3.2.4).

    Required: incident_id, open_date, priority. Optional: close_date,
    resolution_status. An optional SLA_MATRIX extract (priority, sla_hours)
    OVERRIDES the config thresholds when present (mirrors the role-matrix
    pattern). Resolution time = (close_date − open_date) in hours (FR-3.2.4);
    a still-open incident (no close_date) is skipped for the breach check (the
    category check still applies).

    ``priority`` is fail-safe: unmapped → flag every incident as
    ``incident_no_sla_category`` (mirrors 1.1/1.3). A priority value not in the
    threshold table is also flagged (unconfigured priority).

    Pure, deterministic, DB/FS-free.
    """
    config = config or Test32Config()
    results: list[ExceptionResult] = []

    id_col = _mapped_col(incident_mapping, "incident_id", inc_source_system)
    open_col = _mapped_col(incident_mapping, "open_date", inc_source_system)
    priority_col = _mapped_col(incident_mapping, "priority", inc_source_system)
    if not id_col or id_col not in incident_df.columns:
        raise ValueError(
            f"Incident mapping missing required 'incident_id' column (mapped to: {id_col})"
        )
    if not open_col or open_col not in incident_df.columns:
        raise ValueError(
            f"Incident mapping missing required 'open_date' column (mapped to: {open_col})"
        )
    # priority is fail-safe — its absence is handled below, not raised.

    close_col = _mapped_col(incident_mapping, "close_date", inc_source_system)
    status_col = _mapped_col(incident_mapping, "resolution_status", inc_source_system)

    # Build the threshold table: config defaults overridden by SLA_MATRIX.
    thresholds: dict[str, float] = dict(config.sla_thresholds)
    if sla_df is not None and sla_mapping:
        p_col = _mapped_col(sla_mapping, "priority", sla_source_system)
        h_col = _mapped_col(sla_mapping, "sla_hours", sla_source_system)
        if p_col and p_col in sla_df.columns and h_col and h_col in sla_df.columns:
            for _, mrow in sla_df.iterrows():
                p = str(mrow[p_col]).strip()
                if p:
                    try:
                        thresholds[p] = float(mrow[h_col])
                    except (TypeError, ValueError):
                        continue

    def _col(name: str | None) -> str | None:
        return name if name and name in incident_df.columns else None

    df = pd.DataFrame({"incident_id": incident_df[id_col].astype(str).str.strip()})
    if _col(open_col):
        df["open_date"] = incident_df[open_col].apply(_to_datetime)
    else:
        df["open_date"] = None
    if _col(close_col):
        df["close_date"] = incident_df[close_col].apply(_to_datetime)
    else:
        df["close_date"] = None
    if _col(priority_col):
        df["priority"] = incident_df[priority_col].astype(str).str.strip()
    else:
        df["priority"] = ""  # fail-safe: unmapped -> flag no_sla_category
    if _col(status_col):
        df["resolution_status"] = incident_df[status_col].astype(str).str.strip()
    else:
        df["resolution_status"] = ""
    df["_row_index"] = range(len(df))

    for _, row in df.iterrows():
        idx = int(row["_row_index"])
        evidence_row = {
            "incident": {k: _json_safe(v) for k, v in incident_df.iloc[idx].to_dict().items()}
        }
        ref = [{"source_system": inc_source_system, "row_index": idx}]
        priority = row["priority"]
        open_dt = row["open_date"]
        close_dt = row["close_date"]

        # ---- FR-3.2.3(a): no SLA category (empty, unmapped, or unconfigured) ----
        if not priority or priority not in thresholds:
            results.append(
                ExceptionResult(
                    exception_type="incident_no_sla_category",
                    severity=_severities_for("incident_no_sla_category"),
                    rule_id="test_3_2.no_sla_category",
                    control_id="3.2",
                    summary={
                        "incident_id": row["incident_id"],
                        "priority": priority or "",
                        "open_date": _dt_iso(open_dt),
                        "close_date": _dt_iso(close_dt),
                        "resolution_status": row["resolution_status"] or "",
                        "sla_hours": thresholds.get(priority) if priority else None,
                        "resolution_hours": None,
                        "breach_hours": None,
                    },
                    evidence_rows=evidence_row,
                    evidence_refs=ref,
                )
            )
            # Without a category the breach check is undefined; skip it.
            continue

        # ---- FR-3.2.3(b)/3.2.4: SLA breach (needs a close date to compute) ----
        if open_dt is None or close_dt is None:
            continue  # still-open / unparseable -> cannot breach yet

        resolution_hours = (close_dt - open_dt).total_seconds() / 3600.0
        threshold_hours = thresholds[priority]
        if resolution_hours > threshold_hours:
            results.append(
                ExceptionResult(
                    exception_type="incident_sla_breach",
                    severity=_severities_for("incident_sla_breach"),
                    rule_id="test_3_2.sla_breach",
                    control_id="3.2",
                    summary={
                        "incident_id": row["incident_id"],
                        "priority": priority,
                        "open_date": _dt_iso(open_dt),
                        "close_date": _dt_iso(close_dt),
                        "resolution_status": row["resolution_status"] or "",
                        "sla_hours": threshold_hours,
                        "resolution_hours": round(resolution_hours, 2),
                        "breach_hours": round(resolution_hours - threshold_hours, 2),
                    },
                    evidence_rows=evidence_row,
                    evidence_refs=ref,
                )
            )

    return results


# ---------------------------------------------------------------------------
# Test 4.3 — Interfaces with no reconciliation control (Module 4)
# ---------------------------------------------------------------------------


@dataclass
class Test43Config:
    __test__ = False
    today: date | None = None


def run_test_4_3(
    iface_df: pd.DataFrame,
    iface_mapping: dict[str, str],
    config: Test43Config | None = None,
    source_system: str = "INTERFACE",
) -> list[ExceptionResult]:
    """Flag interfaces with no reconciliation control (FR-4.3).

    Single interface-mapping extract. Required: source_system, source_field,
    target_system, target_field. Optional: reconciliation_control (Y/N).
    ``interface_no_reconciliation`` (Medium) is emitted when the
    reconciliation_control cell is not a truthy "yes" token. The reconciliation
    column is fail-safe: unmapped -> flag every interface (mirrors 1.1/1.3).

    Pure, deterministic, DB/FS-free.
    """
    config = config or Test43Config()  # noqa: F841 — reserved for future date checks
    results: list[ExceptionResult] = []

    src_sys_col = _mapped_col(iface_mapping, "source_system", source_system)
    src_field_col = _mapped_col(iface_mapping, "source_field", source_system)
    tgt_sys_col = _mapped_col(iface_mapping, "target_system", source_system)
    tgt_field_col = _mapped_col(iface_mapping, "target_field", source_system)
    missing = [
        (name, col)
        for name, col in (
            ("source_system", src_sys_col),
            ("source_field", src_field_col),
            ("target_system", tgt_sys_col),
            ("target_field", tgt_field_col),
        )
        if not col or col not in iface_df.columns
    ]
    if missing:
        raise ValueError(
            "Interface mapping missing required columns: "
            + ", ".join(f"{n} (mapped to {c})" for n, c in missing)
        )

    recon_col = _mapped_col(iface_mapping, "reconciliation_control", source_system)
    recon_mapped = bool(recon_col) and recon_col in iface_df.columns

    def _col(name: str | None) -> str | None:
        return name if name and name in iface_df.columns else None

    df = pd.DataFrame(
        {
            "source_system": iface_df[src_sys_col].astype(str).str.strip(),
            "source_field": iface_df[src_field_col].astype(str).str.strip(),
            "target_system": iface_df[tgt_sys_col].astype(str).str.strip(),
            "target_field": iface_df[tgt_field_col].astype(str).str.strip(),
        }
    )
    if recon_mapped:
        df["reconciliation_control"] = iface_df[recon_col].astype(str).str.strip()
    else:
        df["reconciliation_control"] = ""  # fail-safe: unmapped -> no control
    df["_row_index"] = range(len(df))

    for _, row in df.iterrows():
        idx = int(row["_row_index"])
        has_recon = _is_yes(row["reconciliation_control"]) if recon_mapped else False
        if has_recon:
            continue  # reconciled -> PASS
        evidence_row = {
            "interface": {k: _json_safe(v) for k, v in iface_df.iloc[idx].to_dict().items()}
        }
        ref = [{"source_system": source_system, "row_index": idx}]
        results.append(
            ExceptionResult(
                exception_type="interface_no_reconciliation",
                severity=_severities_for("interface_no_reconciliation"),
                rule_id="test_4_3.interface_no_reconciliation",
                control_id="4.3",
                summary={
                    "source_system": row["source_system"],
                    "source_field": row["source_field"],
                    "target_system": row["target_system"],
                    "target_field": row["target_field"],
                    "has_reconciliation_control": False,
                },
                evidence_rows=evidence_row,
                evidence_refs=ref,
            )
        )

    return results


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def _dt_iso(dt: datetime | None) -> str | None:
    """ISO string for a datetime (or date); None-safe."""
    if dt is None:
        return None
    if isinstance(dt, datetime):
        return dt.isoformat()
    if isinstance(dt, date):
        return dt.isoformat()
    return None


def _days_since(today: date, term: date | None) -> int | None:
    if not term:
        return None
    delta = (today - term).days
    return delta if delta >= 0 else None


def _json_safe(v: Any) -> Any:
    if v is None:
        return None
    try:
        import json

        json.dumps(v)
        return v
    except Exception:
        return str(v)


# Registry for future tests — routers look up by control id.
RULES = {
    "1.1": run_test_1_1,
    "1.2": run_test_1_2,
    "1.3": run_test_1_3,
    "1.4": run_test_1_4,
    "1.5": run_test_1_5,
    "2.1": run_test_2_1,
    "2.2": run_test_2_2,
    "3.1": run_test_3_1,
    "3.2": run_test_3_2,
    "4.3": run_test_4_3,
}
