"""Unit tests for the Test 3.1 rule engine (pure function).

Test 3.1 — Backup completeness + restoration-test evidence (FR-3.1.1–3.1.3):
flag failed/incomplete backups and backups lacking (recent) restoration-test
evidence, and report per-system completeness as a percentage.

Covers:
  - failed backup -> backup_failed_or_incomplete / High
  - no restoration-test evidence -> backup_no_restoration_test / Medium
  - stale restoration date (older than lookback) -> backup_no_restoration_test
  - successful + recent restoration -> PASS
  - per-system completeness % (FR-3.1.3)
  - determinism
  - missing required mapping -> ValueError
"""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from app.services.rule_engine import Test31Config, run_test_3_1

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_data"

BK_MAPPING = {
    "backup_job_id": "backup_job_id",
    "system": "system",
    "scheduled_time": "scheduled_time",
    "actual_time": "actual_time",
    "backup_status": "backup_status",
    "restoration_test_ref": "restoration_test_ref",
    "restoration_test_date": "restoration_test_date",
}

TODAY = date(2026, 7, 15)


@pytest.fixture
def bk_df() -> pd.DataFrame:
    return pd.read_csv(SAMPLE_DIR / "backup_log_sample.csv", dtype=str).fillna("")


def run(df, mapping=BK_MAPPING, config=None):
    return run_test_3_1(
        backup_df=df, backup_mapping=mapping, config=config or Test31Config(today=TODAY)
    )


def _by_id(results, job_id):
    return [r for r in results if r.summary.get("backup_job_id") == job_id]


def test_failed_backup_flagged_high(bk_df):
    results, _ = run(bk_df)
    r = _by_id(results, "BK-003")
    assert any(x.exception_type == "backup_failed_or_incomplete" for x in r)
    fail = next(x for x in r if x.exception_type == "backup_failed_or_incomplete")
    assert fail.severity == "High"
    assert fail.control_id == "3.1"
    assert fail.summary["backup_status"] == "fail"


def test_no_restoration_test_flagged_medium(bk_df):
    results, _ = run(bk_df)
    r = _by_id(results, "BK-002")
    assert len(r) == 1
    assert r[0].exception_type == "backup_no_restoration_test"
    assert r[0].severity == "Medium"
    assert r[0].summary["has_restoration_test"] is False


def test_stale_restoration_date_flagged(bk_df):
    results, _ = run(bk_df)
    # BK-004: success but restoration_test_date 2026-05-01 -> stale (>30 days)
    r = _by_id(results, "BK-004")
    assert len(r) == 1
    assert r[0].exception_type == "backup_no_restoration_test"
    assert r[0].summary["restoration_stale"] is True


def test_success_recent_restoration_passes(bk_df):
    results, _ = run(bk_df)
    assert _by_id(results, "BK-001") == []  # success + recent restoration -> PASS


def test_failed_backup_also_lacks_restoration(bk_df):
    # BK-003 fails AND has no restoration -> two exceptions on the same job.
    results, _ = run(bk_df)
    r = _by_id(results, "BK-003")
    types = {x.exception_type for x in r}
    assert types == {"backup_failed_or_incomplete", "backup_no_restoration_test"}


def test_per_system_completeness(bk_df):
    _, metrics = run(bk_df)
    assert metrics["completeness_pct"]["ERP-FIN"] == 100.0
    assert metrics["completeness_pct"]["CRM"] == 50.0
    assert metrics["total_jobs"] == 4
    assert metrics["successful_jobs"] == 3
    # per-system detail carries counts
    assert metrics["per_system"]["ERP-FIN"]["total_jobs"] == 2
    assert metrics["per_system"]["CRM"]["successful_jobs"] == 1


def test_lookback_window_configurable(bk_df):
    # With a 120-day lookback, BK-004's 2026-05-01 restoration is NOT stale.
    _, metrics = run(bk_df, config=Test31Config(today=TODAY, restoration_lookback_days=120))
    results, _ = run(bk_df, config=Test31Config(today=TODAY, restoration_lookback_days=120))
    r = _by_id(results, "BK-004")
    # success + non-stale restoration -> no exception
    assert r == []


def test_determinism(bk_df):
    a, ma = run(bk_df)
    b, mb = run(bk_df)
    assert [r.summary for r in a] == [r.summary for r in b]
    assert ma == mb


def test_missing_required_mapping_raises(bk_df):
    mapping = {k: v for k, v in BK_MAPPING.items() if k != "backup_status"}
    with pytest.raises(ValueError):
        run_test_3_1(bk_df, mapping, Test31Config(today=TODAY))


def test_fail_safe_restoration_unmapped_flags_all(bk_df):
    mapping = {k: v for k, v in BK_MAPPING.items() if k != "restoration_test_ref"}
    # restoration_test_date still mapped but ref unmapped: BK-001 has a date but
    # no ref -> flagged no_restoration (fail-safe).
    results, _ = run(bk_df, mapping=mapping)
    flagged = sorted(
        r.summary["backup_job_id"]
        for r in results
        if r.exception_type == "backup_no_restoration_test"
    )
    # every job lacks a ref when the column is unmapped
    assert flagged == ["BK-001", "BK-002", "BK-003", "BK-004"]
