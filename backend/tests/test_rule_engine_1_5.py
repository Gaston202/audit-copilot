"""Unit tests for the Test 1.5 rule engine (pure function).

Test 1.5 — Access rights outside the role matrix / without legitimacy
(FR-1.5.1–1.5.4): flag user-to-access-right assignments whose right is not in
the auditor's role matrix, or that lack a documented justification.

Covers:
  - pass: in-matrix right WITH justification -> not flagged
  - flagged: out-of-matrix right -> access_outside_role_matrix / High
  - flagged: in-matrix right no justification -> access_without_justification / Medium
  - out-of-matrix skips justification check (stronger signal)
  - empty role matrix -> every right is out-of-matrix
  - case-insensitive right match
  - evidence refs: UAR only (in-matrix) vs UAR+ROLE_MATRIX (out-of-matrix)
  - determinism
  - missing access_right mapping -> ValueError
  - missing identity mapping -> ValueError
  - missing authorized_access_right mapping -> ValueError
  - fail-safe: justification unmapped -> in-matrix rows flagged
"""

from pathlib import Path

import pandas as pd
import pytest

from app.services.rule_engine import Test15Config, run_test_1_5

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_data"

UAR_MAPPING = {
    "account_name": "samaccountname",
    "employee_id": "employeeID",
    "display_name": "displayname",
    "access_right": "access_right",
    "assignment_date": "assignment_date",
    "justification": "justification",
}

RM_MAPPING = {
    "role": "role",
    "authorized_access_right": "authorized_access_right",
}


@pytest.fixture
def uar_df() -> pd.DataFrame:
    return pd.read_csv(SAMPLE_DIR / "user_access_rights_sample.csv", dtype=str).fillna("")


@pytest.fixture
def rm_df() -> pd.DataFrame:
    return pd.read_csv(SAMPLE_DIR / "role_matrix_sample.csv", dtype=str).fillna("")


def run(uar_df, rm_df, uar_mapping=UAR_MAPPING, rm_mapping=RM_MAPPING, config=None):
    return run_test_1_5(
        rights_df=uar_df,
        role_matrix_df=rm_df,
        rights_mapping=uar_mapping,
        role_matrix_mapping=rm_mapping,
        config=config or Test15Config(),
        rights_source_system="UAR",
        role_matrix_source_system="ROLE_MATRIX",
    )


def _by_id(results, emp_id):
    return next((r for r in results if r.summary.get("employee_id") == emp_id), None)


def test_pass_in_matrix_with_justification(uar_df, rm_df):
    results = run(uar_df, rm_df)
    assert _by_id(results, "E60001") is None  # alice: AP_AR_INVOICE_ENTRY + justification
    assert _by_id(results, "E60004") is None  # dave: AP_AR_INVOICE_ENTRY + justification


def test_outside_role_matrix_flagged_high(uar_df, rm_df):
    # carol: SEC_ADMIN_OVERRIDE is not in the matrix
    results = run(uar_df, rm_df)
    r = _by_id(results, "E60003")
    assert r is not None
    assert r.exception_type == "access_outside_role_matrix"
    assert r.severity == "High"
    assert r.control_id == "1.5"
    assert r.rule_id == "test_1_5.access_outside_role_matrix"
    assert r.summary["in_role_matrix"] is False
    assert r.summary["access_right"] == "SEC_ADMIN_OVERRIDE"


def test_in_matrix_no_justification_flagged_medium(uar_df, rm_df):
    # bob: AP_JE_POST is in matrix, no justification
    results = run(uar_df, rm_df)
    r = _by_id(results, "E60002")
    assert r is not None
    assert r.exception_type == "access_without_justification"
    assert r.severity == "Medium"
    assert r.rule_id == "test_1_5.access_without_justification"
    assert r.summary["in_role_matrix"] is True
    assert r.summary["has_justification"] is False


def test_outside_skips_justification(uar_df, rm_df):
    # carol is out-of-matrix; she has no justification, but the stronger
    # out-of-matrix signal takes precedence (we do NOT also emit
    # access_without_justification). Exactly one exception for carol.
    results = run(uar_df, rm_df)
    carol = [r for r in results if r.summary["employee_id"] == "E60003"]
    assert len(carol) == 1
    assert carol[0].exception_type == "access_outside_role_matrix"


def test_count(uar_df, rm_df):
    results = run(uar_df, rm_df)
    flagged = {(r.summary["employee_id"], r.exception_type) for r in results}
    assert flagged == {
        ("E60002", "access_without_justification"),
        ("E60003", "access_outside_role_matrix"),
        ("E60005", "access_without_justification"),
    }


def test_empty_role_matrix_flags_all_outside(uar_df):
    rm = pd.DataFrame({"role": [], "authorized_access_right": []})
    results = run(uar_df, rm)
    flagged = {r.summary["employee_id"] for r in results}
    # Every right is out-of-matrix -> all 5 flagged as access_outside_role_matrix
    assert flagged == {"E60001", "E60002", "E60003", "E60004", "E60005"}
    assert all(r.exception_type == "access_outside_role_matrix" for r in results)


def test_case_insensitive_match(uar_df, rm_df):
    df = uar_df.copy()
    # carol's right with different casing — should match the matrix (case-insensitive)
    df.loc[df["employeeID"] == "E60003", "access_right"] = "ap_ar_invoice_entry"
    # give her a justification so she passes
    df.loc[df["employeeID"] == "E60003", "justification"] = "Documented"
    results = run(df, rm_df)
    assert _by_id(results, "E60003") is None


def test_evidence_refs_in_matrix(uar_df, rm_df):
    results = run(uar_df, rm_df)
    r = _by_id(results, "E60002")  # in-matrix -> UAR only
    assert r is not None
    assert len(r.evidence_refs) == 1
    assert r.evidence_refs[0]["source_system"] == "UAR"
    assert r.evidence_rows["uar"]["employeeID"] == "E60002"


def test_evidence_refs_out_of_matrix(uar_df, rm_df):
    results = run(uar_df, rm_df)
    r = _by_id(results, "E60003")  # out-of-matrix -> UAR + ROLE_MATRIX
    assert r is not None
    assert len(r.evidence_refs) == 2
    systems = {ref["source_system"] for ref in r.evidence_refs}
    assert systems == {"UAR", "ROLE_MATRIX"}
    assert "role_matrix" in r.evidence_rows


def test_summary_fields(uar_df, rm_df):
    results = run(uar_df, rm_df)
    r = _by_id(results, "E60003")
    s = r.summary
    assert s["employee_id"] == "E60003"
    assert s["account_name"] == "carol.uar"
    assert s["display_name"] == "Carol Uar"
    assert s["access_right"] == "SEC_ADMIN_OVERRIDE"
    assert s["assignment_date"] == "2026-05-01"
    assert s["in_role_matrix"] is False


def test_determinism(uar_df, rm_df):
    a = run(uar_df, rm_df)
    b = run(uar_df, rm_df)
    assert [r.summary for r in a] == [r.summary for r in b]
    assert [r.exception_type for r in a] == [r.exception_type for r in b]


def test_missing_access_right_mapping_raises(uar_df, rm_df):
    uar_mapping = {k: v for k, v in UAR_MAPPING.items() if k != "access_right"}
    with pytest.raises(ValueError):
        run_test_1_5(
            rights_df=uar_df,
            role_matrix_df=rm_df,
            rights_mapping=uar_mapping,
            role_matrix_mapping=RM_MAPPING,
            config=Test15Config(),
        )


def test_missing_identity_mapping_raises(uar_df, rm_df):
    # Neither employee_id nor account_name mapped -> no identity column at all.
    uar_mapping = {
        "display_name": "displayname",
        "access_right": "access_right",
        "assignment_date": "assignment_date",
        "justification": "justification",
    }
    with pytest.raises(ValueError):
        run_test_1_5(
            rights_df=uar_df,
            role_matrix_df=rm_df,
            rights_mapping=uar_mapping,
            role_matrix_mapping=RM_MAPPING,
            config=Test15Config(),
        )


def test_missing_authorized_access_right_mapping_raises(uar_df, rm_df):
    rm_mapping = {"role": "role"}  # no authorized_access_right
    with pytest.raises(ValueError):
        run_test_1_5(
            rights_df=uar_df,
            role_matrix_df=rm_df,
            rights_mapping=UAR_MAPPING,
            role_matrix_mapping=rm_mapping,
            config=Test15Config(),
        )


def test_fail_safe_justification_unmapped_flags_in_matrix(uar_df, rm_df):
    # With no justification mapped, in-matrix rows are flagged (cannot evidence
    # legitimacy). alice/dave (in-matrix, normally pass) get flagged; carol stays
    # out-of-matrix.
    uar_mapping = {k: v for k, v in UAR_MAPPING.items() if k != "justification"}
    results = run(uar_df, rm_df, uar_mapping=uar_mapping)
    flagged = {(r.summary["employee_id"], r.exception_type) for r in results}
    assert ("E60001", "access_without_justification") in flagged
    assert ("E60004", "access_without_justification") in flagged
    assert ("E60003", "access_outside_role_matrix") in flagged
