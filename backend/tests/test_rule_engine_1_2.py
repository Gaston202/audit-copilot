"""Unit tests for the Test 1.2 rule engine (pure function).

Covers the four cases the SRS verification section requires:
  - pass: leaver correctly disabled, no post-termination login -> no exception
  - active_account: leaver still enabled -> Medium
  - login_after_termination: account used after term date -> High
  - unmatched: terminated user with no system account -> Low
Plus determinism (same inputs -> identical exceptions) and that active
(non-terminated) users are never flagged.
"""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from app.services.rule_engine import Test12Config, run_test_1_2

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_data"
TODAY = date(2026, 6, 18)  # fixed for deterministic day counts

AD_MAPPING = {
    "account_name": "samaccountname",
    "employee_id": "employeeID",
    "display_name": "displayname",
    "enabled": "enabled",
    "last_logon": "lastlogondate",
}
HR_MAPPING = {
    "employee_id": "employee_id",
    "full_name": "full_name",
    "termination_date": "termination_date",
    "employment_status": "employment_status",
}


@pytest.fixture
def ad_df() -> pd.DataFrame:
    return pd.read_csv(SAMPLE_DIR / "ad_users_sample.csv", dtype=str).fillna("")


@pytest.fixture
def hr_df() -> pd.DataFrame:
    return pd.read_csv(SAMPLE_DIR / "hr_terminations_sample.csv", dtype=str).fillna("")


def run(ad_df, hr_df):
    return run_test_1_2(
        access_df=ad_df,
        hr_df=hr_df,
        access_mapping=AD_MAPPING,
        hr_mapping=HR_MAPPING,
        config=Test12Config(today=TODAY),
        access_source_system="AD",
        hr_source_system="HR",
    )


def _by_id(results, emp_id):
    return next((r for r in results if r.summary.get("employee_id") == emp_id), None)


def test_pass_case_not_flagged(ad_df, hr_df):
    results = run(ad_df, hr_df)
    # Sarah Chen (E10432) terminated + disabled + no post-term login -> no exception
    assert _by_id(results, "E10432") is None
    # Ahmed Khan (E10477) terminated + disabled -> no exception
    assert _by_id(results, "E10477") is None


def test_active_account_flagged_medium(ad_df, hr_df):
    results = run(ad_df, hr_df)
    r = _by_id(results, "E10460")  # Li Wei: enabled, last_logon before term
    assert r is not None
    assert r.exception_type == "active_account"
    assert r.severity == "Medium"
    assert r.summary["ad_enabled"] is True


def test_login_after_termination_flagged_high(ad_df, hr_df):
    results = run(ad_df, hr_df)
    r = _by_id(results, "E10451")  # Marc Dubois: enabled, logged in after term
    assert r is not None
    assert r.exception_type == "login_after_termination"
    assert r.severity == "High"


def test_unmatched_flagged_low(ad_df, hr_df):
    results = run(ad_df, hr_df)
    r = _by_id(results, "E10501")  # John Smith: no AD account
    assert r is not None
    assert r.exception_type == "unmatched"
    assert r.severity == "Low"


def test_nina_petrova_active_account(ad_df, hr_df):
    results = run(ad_df, hr_df)
    r = _by_id(results, "E10488")  # Nina: enabled, last_logon before term
    assert r is not None
    assert r.exception_type == "active_account"


def test_active_non_terminated_user_not_flagged(ad_df, hr_df):
    # Robert Jones (E20001) is active in AD but not in HR termination list -> never flagged.
    results = run(ad_df, hr_df)
    assert _by_id(results, "E20001") is None


def test_evidence_refs_present(ad_df, hr_df):
    results = run(ad_df, hr_df)
    r = _by_id(results, "E10451")
    assert r is not None
    assert len(r.evidence_refs) == 2  # HR + AD rows
    assert {"source_system": "HR", "row_index": 1} in r.evidence_refs
    assert r.evidence_rows["hr"]["employee_id"] == "E10451"
    assert r.evidence_rows["access"]["employeeID"] == "E10451"


def test_determinism(ad_df, hr_df):
    a = run(ad_df, hr_df)
    b = run(ad_df, hr_df)
    assert [r.summary for r in a] == [r.summary for r in b]
    assert [r.exception_type for r in a] == [r.exception_type for r in b]


def test_days_since_termination(ad_df, hr_df):
    results = run(ad_df, hr_df)
    r = _by_id(results, "E10460")  # terminated 2026-04-02, today 2026-06-18
    assert r.summary["days_since_termination"] == (TODAY - date(2026, 4, 2)).days


def test_missing_hr_mapping_raises(ad_df, hr_df):
    import pytest as _pytest

    with _pytest.raises(ValueError):
        run_test_1_2(
            access_df=ad_df,
            hr_df=hr_df,
            access_mapping=AD_MAPPING,
            hr_mapping={"employee_id": "nonexistent_col"},
            config=Test12Config(today=TODAY),
        )


# ---------------------------------------------------------------------------
# Grace period (FR-1.2.3) — within the grace window, suppress active_account
# only; login_after_termination is never suppressed (stronger signal).
# Uses a separate config so the default-config tests above stay unchanged.
# ---------------------------------------------------------------------------


def run_with_grace(ad_df, hr_df, grace):
    return run_test_1_2(
        access_df=ad_df,
        hr_df=hr_df,
        access_mapping=AD_MAPPING,
        hr_mapping=HR_MAPPING,
        config=Test12Config(today=TODAY, grace_period_days=grace),
        access_source_system="AD",
        hr_source_system="HR",
    )


def test_active_account_suppressed_within_grace(ad_df, hr_df):
    # 90-day grace: Li Wei (77d) and Nina (59d) are within grace -> suppressed.
    results = run_with_grace(ad_df, hr_df, grace=90)
    assert _by_id(results, "E10460") is None  # Li Wei, 77 days
    assert _by_id(results, "E10488") is None  # Nina, 59 days


def test_active_account_still_flagged_outside_grace(ad_df, hr_df):
    # 10-day grace: Li Wei (77 days) is beyond grace -> still flagged.
    results = run_with_grace(ad_df, hr_df, grace=10)
    r = _by_id(results, "E10460")
    assert r is not None
    assert r.exception_type == "active_account"
    assert r.severity == "Medium"


def test_login_after_termination_still_flagged_within_grace(ad_df, hr_df):
    # Marc Dubois: 82 days (within 90-day grace) but logged in AFTER termination.
    # login_after_termination is never suppressed by grace -> still High.
    results = run_with_grace(ad_df, hr_df, grace=90)
    r = _by_id(results, "E10451")
    assert r is not None
    assert r.exception_type == "login_after_termination"
    assert r.severity == "High"


def test_grace_boundary_zero_matches_default(ad_df, hr_df):
    # grace=0 behaves identically to the default config (no suppression unless
    # same-day termination, of which there are none in the sample).
    results = run_with_grace(ad_df, hr_df, grace=0)
    r = _by_id(results, "E10460")
    assert r is not None
    assert r.exception_type == "active_account"
