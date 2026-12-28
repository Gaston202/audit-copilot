"""Unit tests for the Test 3.2 rule engine (pure function).

Test 3.2 — Incidents with no SLA tracking or resolution beyond threshold
(FR-3.2.1–3.2.4): flag incidents with no SLA category (empty/unconfigured
priority) and incidents whose resolution time exceeds the SLA threshold.

Covers:
  - SLA breach with breach_hours (FR-3.2.4)
  - no SLA category (empty priority / unconfigured priority)
  - SLA_MATRIX extract overrides config thresholds
  - still-open incident (no close_date) skips the breach check
  - resolution within SLA -> PASS
  - determinism
  - missing required mapping -> ValueError
  - fail-safe: priority unmapped -> flag all as no_sla_category
"""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from app.services.rule_engine import Test32Config, run_test_3_2

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_data"

INC_MAPPING = {
    "incident_id": "incident_id",
    "open_date": "open_date",
    "close_date": "close_date",
    "priority": "priority",
    "resolution_status": "resolution_status",
}
SLA_MAPPING = {"priority": "priority", "sla_hours": "sla_hours"}

TODAY = date(2026, 7, 15)


@pytest.fixture
def inc_df() -> pd.DataFrame:
    return pd.read_csv(SAMPLE_DIR / "incident_register_sample.csv", dtype=str).fillna("")


@pytest.fixture
def sla_df() -> pd.DataFrame:
    return pd.read_csv(SAMPLE_DIR / "sla_matrix_sample.csv", dtype=str).fillna("")


def run(inc, sla=None, config=None):
    return run_test_3_2(
        incident_df=inc,
        incident_mapping=INC_MAPPING,
        config=config or Test32Config(today=TODAY),
        sla_df=sla,
        sla_mapping=SLA_MAPPING if sla is not None else None,
    )


def _by_id(results, inc_id):
    return next((r for r in results if r.summary.get("incident_id") == inc_id), None)


def test_sla_breach_flagged_high(inc_df):
    results = run(inc_df)
    r = _by_id(results, "INC-002")  # P1, 12h > 4h
    assert r is not None
    assert r.exception_type == "incident_sla_breach"
    assert r.severity == "High"
    assert r.control_id == "3.2"
    assert r.summary["sla_hours"] == 4.0
    assert r.summary["resolution_hours"] == 12.0
    assert r.summary["breach_hours"] == 8.0


def test_within_sla_passes(inc_df):
    results = run(inc_df)
    assert _by_id(results, "INC-001") is None  # P1, 3h < 4h
    assert _by_id(results, "INC-003") is None  # P2, 23h < 24h


def test_no_sla_category_empty_priority(inc_df):
    results = run(inc_df)
    r = _by_id(results, "INC-005")  # empty priority, still open
    assert r is not None
    assert r.exception_type == "incident_no_sla_category"
    assert r.severity == "Medium"
    assert r.summary["priority"] == ""


def test_no_sla_category_unconfigured_priority(inc_df):
    results = run(inc_df)
    r = _by_id(results, "INC-006")  # P4 not in thresholds
    assert r is not None
    assert r.exception_type == "incident_no_sla_category"
    assert r.summary["priority"] == "P4"


def test_sla_matrix_overrides_config(inc_df, sla_df):
    # SLA matrix says P2=24 (same as config). Tighten P1 to 2h via matrix to
    # prove the matrix overrides config: INC-001 (3h) now breaches.
    tight = sla_df.copy()
    tight.loc[tight["priority"] == "P1", "sla_hours"] = "2"
    results = run(inc_df, sla=tight)
    assert _by_id(results, "INC-001") is not None  # now breaches at 2h


def test_still_open_skips_breach(inc_df):
    # INC-005 has no close_date and an empty priority -> only no_sla_category.
    results = run(inc_df)
    r = _by_id(results, "INC-005")
    assert r.exception_type == "incident_no_sla_category"
    assert r.summary["resolution_hours"] is None


def test_determinism(inc_df, sla_df):
    a = run(inc_df, sla=sla_df)
    b = run(inc_df, sla=sla_df)
    assert [r.summary for r in a] == [r.summary for r in b]


def test_missing_required_mapping_raises(inc_df):
    mapping = {k: v for k, v in INC_MAPPING.items() if k != "open_date"}
    with pytest.raises(ValueError):
        run_test_3_2(inc_df, mapping, Test32Config(today=TODAY))


def test_fail_safe_priority_unmapped_flags_all(inc_df):
    mapping = {k: v for k, v in INC_MAPPING.items() if k != "priority"}
    results = run_test_3_2(inc_df, mapping, Test32Config(today=TODAY))
    # every incident flagged no_sla_category (cannot assign an SLA)
    assert len(results) == len(inc_df)
    assert all(r.exception_type == "incident_no_sla_category" for r in results)
