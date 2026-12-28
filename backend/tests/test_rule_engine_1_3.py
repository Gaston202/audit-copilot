"""Unit tests for the Test 1.3 rule engine (pure function).

Test 1.3 — Super Users without business justification (FR-1.3.1–1.3.3):
flag privileged-account holders (role in the configured privileged set, or
identity in the override list) who have no documented business justification.

Covers:
  - pass: privileged user WITH justification -> not flagged
  - flagged: privileged user no justification -> super_user_no_justification / High
  - privileged_user_ids override flags a user whose role is NOT in the default set
  - role outside the privileged set and not in override list -> not flagged
  - empty/whitespace justification -> flagged
  - evidence ref + summary fields
  - determinism
  - missing privileged_role mapping -> ValueError
  - missing identity mapping -> ValueError
  - fail-safe: justification unmapped -> flags all privileged rows
"""

from pathlib import Path

import pandas as pd
import pytest

from app.services.rule_engine import Test13Config, run_test_1_3

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_data"

PRIV_MAPPING = {
    "account_name": "samaccountname",
    "employee_id": "employeeID",
    "display_name": "displayname",
    "privileged_role": "privileged_role",
    "justification": "justification",
}


@pytest.fixture
def priv_df() -> pd.DataFrame:
    return pd.read_csv(SAMPLE_DIR / "ad_privileged_groups_sample.csv", dtype=str).fillna("")


def run(priv_df, mapping=PRIV_MAPPING, config=None):
    return run_test_1_3(
        privileged_df=priv_df,
        privileged_mapping=mapping,
        config=config or Test13Config(),
        privileged_source_system="AD_PRIV",
    )


def _by_id(results, emp_id):
    return next((r for r in results if r.summary.get("employee_id") == emp_id), None)


def test_pass_with_justification_not_flagged(priv_df):
    results = run(priv_df)
    assert _by_id(results, "E40001") is None  # admin.alice: Domain Admins + justification
    assert _by_id(results, "E40003") is None  # svc.backup: Backup Operators + justification


def test_no_justification_flagged_high(priv_df):
    results = run(priv_df)
    r = _by_id(results, "E40002")  # admin.bob: Enterprise Admins, no justification
    assert r is not None
    assert r.exception_type == "super_user_no_justification"
    assert r.severity == "High"
    assert r.control_id == "1.3"
    assert r.rule_id == "test_1_3.super_user_no_justification"
    assert r.summary["has_justification"] is False
    assert r.summary["privileged_role"] == "Enterprise Admins"


def test_all_three_flagged(priv_df):
    results = run(priv_df)
    flagged = {r.summary["employee_id"] for r in results}
    assert flagged == {"E40002", "E40004", "E40005"}


def test_privileged_user_ids_override_flags_non_default(priv_df):
    # admin.alice is normally PASS (has justification). If we add her employee_id
    # to the override list AND clear her justification, the override path should
    # flag her even though her role is in the default set anyway. Instead, test
    # the override-only case: a user whose role is NOT privileged but whose id
    # IS in the override list. We use E40001 but strip justification by editing
    # the row to a non-privileged role and clear justification.
    df = priv_df.copy()
    df.loc[df["employeeID"] == "E40001", "privileged_role"] = "DNS Admins"
    df.loc[df["employeeID"] == "E40001", "justification"] = ""
    config = Test13Config(privileged_user_ids=("E40001",))
    results = run(df, config=config)
    r = _by_id(results, "E40001")
    assert r is not None
    assert r.exception_type == "super_user_no_justification"


def test_non_privileged_not_flagged(priv_df):
    # If a row has a non-privileged role and is not in the override list it is not
    # flagged, regardless of justification.
    df = priv_df.copy()
    df.loc[df["employeeID"] == "E40001", "privileged_role"] = "Domain Users"
    df.loc[df["employeeID"] == "E40001", "justification"] = ""
    results = run(df)
    assert _by_id(results, "E40001") is None


def test_empty_whitespace_justification_flagged(priv_df):
    df = priv_df.copy()
    df.loc[df["employeeID"] == "E40001", "justification"] = "   "
    results = run(df)
    r = _by_id(results, "E40001")
    assert r is not None
    assert r.summary["has_justification"] is False


def test_evidence_refs_single(priv_df):
    results = run(priv_df)
    r = _by_id(results, "E40002")
    assert r is not None
    assert len(r.evidence_refs) == 1
    assert r.evidence_refs[0]["source_system"] == "AD_PRIV"
    assert r.evidence_refs[0]["row_index"] == 1  # 2nd CSV row
    assert r.evidence_rows["privileged"]["employeeID"] == "E40002"


def test_summary_fields(priv_df):
    results = run(priv_df)
    r = _by_id(results, "E40004")
    assert r is not None
    s = r.summary
    assert s["employee_id"] == "E40004"
    assert s["account_name"] == "carol.priv"
    assert s["display_name"] == "Carol Privileged"
    assert s["privileged_role"] == "Domain Admins"
    assert s["has_justification"] is False
    assert s["justification"] is None


def test_determinism(priv_df):
    a = run(priv_df)
    b = run(priv_df)
    assert [r.summary for r in a] == [r.summary for r in b]
    assert [r.exception_type for r in a] == [r.exception_type for r in b]


def test_missing_privileged_role_mapping_raises(priv_df):
    mapping = {k: v for k, v in PRIV_MAPPING.items() if k != "privileged_role"}
    with pytest.raises(ValueError):
        run_test_1_3(priv_df, mapping, Test13Config(), privileged_source_system="AD_PRIV")


def test_missing_identity_mapping_raises(priv_df):
    # Neither employee_id nor account_name mapped -> no identity column at all.
    mapping = {
        "display_name": "displayname",
        "privileged_role": "privileged_role",
        "justification": "justification",
    }
    with pytest.raises(ValueError):
        run_test_1_3(priv_df, mapping, Test13Config(), privileged_source_system="AD_PRIV")


def test_fail_safe_justification_unmapped_flags_all(priv_df):
    # With no justification column mapped, no approval can be evidenced, so every
    # privileged row is flagged — including E40001/E40003 which normally pass.
    mapping = {k: v for k, v in PRIV_MAPPING.items() if k != "justification"}
    results = run(priv_df, mapping=mapping)
    flagged = {r.summary["employee_id"] for r in results}
    assert flagged == {"E40001", "E40002", "E40003", "E40004", "E40005"}
