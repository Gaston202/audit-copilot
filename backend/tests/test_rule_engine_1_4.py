"""Unit tests for the Test 1.4 rule engine (pure function).

Test 1.4 — Passwords not meeting policy (FR-1.4.1–1.4.4): flag accounts whose
password metadata fails a configurable policy (min length, complexity, max age).
Password VALUES must never be processed (FR-1.4.4); such canonicals are rejected.

Covers:
  - pass: compliant account -> not flagged
  - flagged: min_length + complexity + max_age all fail -> password_policy_noncompliance / Medium
  - flagged: max_age only
  - flagged: complexity only (missing digit + missing special)
  - flagged: max_age (just over the boundary)
  - failed_dimensions lists the failing checks
  - skip-not-flag: pwd_length unmapped -> min_length check skipped, no false positive
  - skip-not-flag: all complexity flags unmapped -> complexity check skipped
  - missing pwd_last_set mapping -> ValueError
  - password-value canonical (password) -> ValueError (FR-1.4.4)
  - password-value canonical (pwd_hash) -> ValueError
  - unparseable pwd_last_set -> row skipped
  - determinism
"""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from app.services.rule_engine import Test14Config, run_test_1_4

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_data"
TODAY = date(2026, 6, 18)  # fixed for deterministic day counts

PWD_MAPPING = {
    "account_name": "samaccountname",
    "employee_id": "employeeID",
    "display_name": "displayname",
    "pwd_last_set": "pwd_last_set",
    "pwd_length": "pwd_length",
    "has_upper": "has_upper",
    "has_lower": "has_lower",
    "has_digit": "has_digit",
    "has_special": "has_special",
    "pwd_history_count": "pwd_history_count",
}


@pytest.fixture
def pwd_df() -> pd.DataFrame:
    return pd.read_csv(SAMPLE_DIR / "pwd_policy_compliance_sample.csv", dtype=str).fillna("")


def run(pwd_df, mapping=PWD_MAPPING, config=None):
    return run_test_1_4(
        pwd_df=pwd_df,
        pwd_mapping=mapping,
        config=config or Test14Config(today=TODAY),
        pwd_source_system="PWD",
    )


def _by_id(results, emp_id):
    return next((r for r in results if r.summary.get("employee_id") == emp_id), None)


def test_pass_compliant_not_flagged(pwd_df):
    results = run(pwd_df)
    assert _by_id(results, "E50001") is None  # alice: 14 chars, complex, 17 days
    assert _by_id(results, "E50006") is None  # frank: 14 chars, complex, 8 days


def test_all_dimensions_fail(pwd_df):
    # bob: pwd_length 8 < 12, missing special -> complexity fail, 2026-02-10 -> 128 days > 90
    results = run(pwd_df)
    r = _by_id(results, "E50002")
    assert r is not None
    assert r.exception_type == "password_policy_noncompliance"
    assert r.severity == "Medium"
    assert r.control_id == "1.4"
    assert r.rule_id == "test_1_4.password_policy_noncompliance"
    dims = set(r.summary["failed_dimensions"])
    assert {"min_length", "complexity", "max_age"} == dims


def test_max_age_only(pwd_df):
    # carol: 14 chars, all complexity true, but 2026-01-05 -> 164 days > 90
    results = run(pwd_df)
    r = _by_id(results, "E50003")
    assert r is not None
    assert r.summary["failed_dimensions"] == ["max_age"]
    assert r.summary["days_since_pwd_set"] == 164


def test_complexity_only(pwd_df):
    # dave: 14 chars (ok), 2026-05-20 -> 29 days (ok), but missing digit + missing special
    results = run(pwd_df)
    r = _by_id(results, "E50004")
    assert r is not None
    assert r.summary["failed_dimensions"] == ["complexity"]
    assert r.summary["has_digit"] is False
    assert r.summary["has_special"] is False


def test_max_age_boundary(pwd_df):
    # eve: 16 chars, complex, but 2025-11-01 -> 229 days > 90
    results = run(pwd_df)
    r = _by_id(results, "E50005")
    assert r is not None
    assert r.summary["failed_dimensions"] == ["max_age"]


def test_count(pwd_df):
    results = run(pwd_df)
    flagged = {r.summary["employee_id"] for r in results}
    assert flagged == {"E50002", "E50003", "E50004", "E50005"}


def test_evidence_refs_single(pwd_df):
    results = run(pwd_df)
    r = _by_id(results, "E50002")
    assert r is not None
    assert len(r.evidence_refs) == 1
    assert r.evidence_refs[0]["source_system"] == "PWD"
    assert r.evidence_refs[0]["row_index"] == 1
    assert r.evidence_rows["password"]["employeeID"] == "E50002"


def test_summary_fields(pwd_df):
    results = run(pwd_df)
    r = _by_id(results, "E50004")
    s = r.summary
    assert s["employee_id"] == "E50004"
    assert s["account_name"] == "dave.pwd"
    assert s["display_name"] == "Dave Pwd"
    assert s["pwd_last_set"] == "2026-05-20"
    assert s["days_since_pwd_set"] == 29
    assert s["pwd_length"] == 14
    assert s["has_upper"] is True
    assert s["has_lower"] is True
    assert s["has_digit"] is False
    assert s["has_special"] is False
    assert s["pwd_history_count"] == 5


def test_skip_not_flag_pwd_length_unmapped(pwd_df):
    # Without pwd_length mapped, the min_length check is SKIPPED. bob (length 8)
    # should still fail on complexity + max_age but NOT on min_length.
    mapping = {k: v for k, v in PWD_MAPPING.items() if k != "pwd_length"}
    results = run(pwd_df, mapping=mapping)
    r = _by_id(results, "E50002")
    assert r is not None
    assert "min_length" not in r.summary["failed_dimensions"]
    assert r.summary["pwd_length"] is None


def test_skip_not_flag_complexity_unmapped(pwd_df):
    # Without ANY complexity flag mapped, the complexity check is SKIPPED. dave
    # (missing digit/special) should NOT be flagged at all (he passes length + age).
    mapping = {
        "account_name": "samaccountname",
        "employee_id": "employeeID",
        "display_name": "displayname",
        "pwd_last_set": "pwd_last_set",
        "pwd_length": "pwd_length",
        "pwd_history_count": "pwd_history_count",
    }
    results = run(pwd_df, mapping=mapping)
    assert _by_id(results, "E50004") is None
    # bob still fails on min_length + max_age (no complexity check)
    r = _by_id(results, "E50002")
    assert r is not None
    assert "complexity" not in r.summary["failed_dimensions"]


def test_missing_pwd_last_set_mapping_raises(pwd_df):
    mapping = {k: v for k, v in PWD_MAPPING.items() if k != "pwd_last_set"}
    with pytest.raises(ValueError):
        run_test_1_4(pwd_df, mapping, Test14Config(today=TODAY), pwd_source_system="PWD")


def test_password_value_canonical_rejected(pwd_df):
    mapping = dict(PWD_MAPPING)
    mapping["password"] = "samaccountname"  # looks like a raw password value
    with pytest.raises(ValueError):
        run_test_1_4(pwd_df, mapping, Test14Config(today=TODAY), pwd_source_system="PWD")


def test_pwd_hash_canonical_rejected(pwd_df):
    mapping = dict(PWD_MAPPING)
    mapping["pwd_hash"] = "samaccountname"
    with pytest.raises(ValueError):
        run_test_1_4(pwd_df, mapping, Test14Config(today=TODAY), pwd_source_system="PWD")


def test_unparseable_pwd_last_set_skipped(pwd_df):
    df = pwd_df.copy()
    df.loc[df["employeeID"] == "E50001", "pwd_last_set"] = "not-a-date"
    results = run(df)
    assert _by_id(results, "E50001") is None


def test_determinism(pwd_df):
    a = run(pwd_df)
    b = run(pwd_df)
    assert [r.summary for r in a] == [r.summary for r in b]
    assert [r.exception_type for r in a] == [r.exception_type for r in b]


def test_custom_min_length(pwd_df):
    # With min_length raised to 16, alice (length 14) fails min_length.
    config = Test14Config(today=TODAY, min_length=16)
    results = run(pwd_df, config=config)
    r = _by_id(results, "E50001")
    assert r is not None
    assert "min_length" in r.summary["failed_dimensions"]


def test_custom_max_age(pwd_df):
    # With max_age_days raised to 200, carol (164 days) no longer fails.
    config = Test14Config(today=TODAY, max_age_days=200)
    results = run(pwd_df, config=config)
    assert _by_id(results, "E50003") is None
