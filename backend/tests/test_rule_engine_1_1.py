"""Unit tests for the Test 1.1 rule engine (pure function).

Test 1.1 — New accounts without an Access Request form (FR-1.1.1–1.1.4):
flag accounts created within a configurable look-back window (default 90 days)
for which no Access Request form reference is present.

Covers:
  - pass: recent account WITH an access request ref -> not flagged
  - flagged: recent account with no ref -> no_access_request / Medium
  - status is evidence not a filter: disabled recent account with no ref -> flagged
  - old account (outside window) with no ref -> not flagged
  - boundary just inside the window -> flagged
  - boundary just outside the window -> not flagged
  - future-dated creation -> skipped
  - evidence ref + summary fields + days_since_creation
  - determinism
  - missing created_date mapping -> ValueError
  - missing access_request_ref mapping -> fail-safe: flags all in-window accounts
"""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from app.services.rule_engine import Test11Config, run_test_1_1

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_data"
TODAY = date(2026, 6, 18)  # fixed for deterministic day counts

AD_MAPPING = {
    "account_name": "samaccountname",
    "employee_id": "employeeID",
    "display_name": "displayname",
    "enabled": "enabled",
    "created_date": "whencreated",
    "access_request_ref": "access_request_id",
}


@pytest.fixture
def ad_df() -> pd.DataFrame:
    return pd.read_csv(SAMPLE_DIR / "ad_new_accounts_sample.csv", dtype=str).fillna("")


def run(ad_df, mapping=AD_MAPPING):
    return run_test_1_1(
        access_df=ad_df,
        access_mapping=mapping,
        config=Test11Config(today=TODAY),  # default lookback_days=90
        access_source_system="AD",
    )


def _by_id(results, emp_id):
    return next((r for r in results if r.summary.get("employee_id") == emp_id), None)


def test_pass_with_ref_not_flagged(ad_df):
    results = run(ad_df)
    assert _by_id(results, "E30001") is None  # Alice: in window, has ARF-1001
    assert _by_id(results, "E30005") is None  # Eve: in window, has ARF-1002


def test_no_ref_flagged_medium(ad_df):
    results = run(ad_df)
    r = _by_id(results, "E30002")  # Bob: in window, no ref
    assert r is not None
    assert r.exception_type == "no_access_request"
    assert r.severity == "Medium"
    assert r.control_id == "1.1"
    assert r.summary["has_access_request"] is False


def test_disabled_no_ref_still_flagged(ad_df):
    # Carol: disabled but created recently without an ARF -> status is evidence,
    # not a filter (FR-1.1.1), so she is still flagged.
    results = run(ad_df)
    r = _by_id(results, "E30003")
    assert r is not None
    assert r.exception_type == "no_access_request"
    assert r.summary["enabled"] is False


def test_old_account_not_flagged(ad_df):
    results = run(ad_df)
    assert _by_id(results, "E30004") is None  # Dave: 159 days, outside window
    assert _by_id(results, "E30007") is None  # Grace: 91 days, just outside


def test_future_dated_skipped(ad_df):
    results = run(ad_df)
    assert _by_id(results, "E30008") is None  # Heidi: created 2026-06-30 (future)


def test_boundary_just_inside_flagged(ad_df):
    # Frank: created 2026-03-25 -> 85 days, just inside the 90-day window.
    results = run(ad_df)
    r = _by_id(results, "E30006")
    assert r is not None
    assert r.exception_type == "no_access_request"
    assert r.summary["days_since_creation"] == 85


def test_evidence_refs_single(ad_df):
    results = run(ad_df)
    r = _by_id(results, "E30002")
    assert r is not None
    # single-extract test -> exactly one evidence ref
    assert len(r.evidence_refs) == 1
    assert r.evidence_refs[0]["source_system"] == "AD"
    assert r.evidence_refs[0]["row_index"] == 1  # bob is the 2nd CSV row
    assert r.evidence_rows["access"]["employeeID"] == "E30002"


def test_summary_fields(ad_df):
    results = run(ad_df)
    r = _by_id(results, "E30002")
    assert r is not None
    s = r.summary
    assert s["employee_id"] == "E30002"
    assert s["account_name"] == "bob.blue"
    assert s["display_name"] == "Bob Blue"
    assert s["created_date"] == "2026-04-15"
    assert s["enabled"] is True
    assert s["has_access_request"] is False


def test_days_since_creation(ad_df):
    results = run(ad_df)
    r = _by_id(results, "E30002")  # created 2026-04-15, today 2026-06-18
    assert r is not None
    assert r.summary["days_since_creation"] == (TODAY - date(2026, 4, 15)).days
    assert r.summary["days_since_creation"] == 64


def test_determinism(ad_df):
    a = run(ad_df)
    b = run(ad_df)
    assert [r.summary for r in a] == [r.summary for r in b]
    assert [r.exception_type for r in a] == [r.exception_type for r in b]


def test_missing_created_date_mapping_raises(ad_df):
    mapping = {k: v for k, v in AD_MAPPING.items() if k != "created_date"}
    with pytest.raises(ValueError):
        run_test_1_1(
            access_df=ad_df,
            access_mapping=mapping,
            config=Test11Config(today=TODAY),
            access_source_system="AD",
        )


def test_missing_arf_mapping_flags_all_in_window(ad_df):
    # Fail-safe: with no access_request_ref column mapped, the data cannot
    # evidence any approval, so EVERY account in the look-back window is flagged
    # — including E30001 and E30005 which normally pass because they have refs.
    mapping = {k: v for k, v in AD_MAPPING.items() if k != "access_request_ref"}
    results = run(ad_df, mapping=mapping)
    flagged = {r.summary["employee_id"] for r in results}
    assert flagged == {"E30001", "E30002", "E30003", "E30005", "E30006"}
