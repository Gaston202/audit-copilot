"""Unit tests for the Test 2.1 rule engine (pure function).

Test 2.1 — Changes missing test evidence or approval (FR-2.1.1–2.1.3):
flag change records that lack a test-evidence reference and/or an approval
(empty approver OR empty approval timestamp). A single change can produce BOTH
sub-exceptions (FR-2.1.3).

Covers:
  - pass: approved + tested change -> not flagged
  - flagged: missing test-evidence -> change_no_test_evidence / Medium
  - flagged: missing approval -> change_no_approval / High
  - both sub-exceptions on the same change (FR-2.1.3)
  - determinism
  - missing change_id mapping -> ValueError
  - fail-safe: test_evidence_ref unmapped -> flags every change on that dim
  - evidence ref + summary fields
"""

from pathlib import Path

import pandas as pd
import pytest

from app.services.rule_engine import Test21Config, run_test_2_1

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_data"

CHG_MAPPING = {
    "change_id": "change_id",
    "description": "description",
    "requester": "requester",
    "approver": "approver",
    "approval_date": "approval_date",
    "test_evidence_ref": "test_evidence_ref",
    "change_date": "change_date",
}


@pytest.fixture
def chg_df() -> pd.DataFrame:
    return pd.read_csv(SAMPLE_DIR / "change_log_sample.csv", dtype=str).fillna("")


def run(df, mapping=CHG_MAPPING, config=None):
    return run_test_2_1(chg_df=df, chg_mapping=mapping, config=config or Test21Config())


def _ids(results, etype):
    return sorted(r.summary["change_id"] for r in results if r.exception_type == etype)


def test_pass_approved_tested_not_flagged(chg_df):
    results = run(chg_df)
    assert _by_id(results, "CHG-1001") is None  # approved + tested
    assert _by_id(results, "CHG-1007") is None
    assert _by_id(results, "CHG-1008") is None


def test_no_test_evidence_flagged_medium(chg_df):
    results = run(chg_df)
    r = _by_id(results, "CHG-1002")
    assert r is not None
    assert r.exception_type == "change_no_test_evidence"
    assert r.severity == "Medium"
    assert r.control_id == "2.1"
    assert r.rule_id == "test_2_1.no_test_evidence"
    assert r.summary["has_test_evidence"] is False


def test_no_approval_flagged_high(chg_df):
    results = run(chg_df)
    r = _by_id(results, "CHG-1003")
    assert r is not None
    assert r.exception_type == "change_no_approval"
    assert r.severity == "High"
    assert r.summary["has_approval"] is False


def test_both_sub_exceptions_on_same_change(chg_df):
    results = run(chg_df)
    # CHG-1004 has neither test evidence nor an approval -> two separate results
    both = [r for r in results if r.summary["change_id"] == "CHG-1004"]
    assert len(both) == 2
    types = {r.exception_type for r in both}
    assert types == {"change_no_test_evidence", "change_no_approval"}
    # cross-references: each dimension's summary reports the other dimension honestly
    no_evi = next(r for r in both if r.exception_type == "change_no_test_evidence")
    assert no_evi.summary["has_approval"] is False
    no_app = next(r for r in both if r.exception_type == "change_no_approval")
    assert no_app.summary["has_test_evidence"] is False


def test_total_count(chg_df):
    results = run(chg_df)
    # 1002 (no evi) + 1003 (no app) + 1004 (both) = 4 results
    assert len(results) == 4
    assert _ids(results, "change_no_test_evidence") == ["CHG-1002", "CHG-1004"]
    assert _ids(results, "change_no_approval") == ["CHG-1003", "CHG-1004"]


def test_evidence_refs_single(chg_df):
    results = run(chg_df)
    r = _by_id(results, "CHG-1002")
    assert r is not None
    assert len(r.evidence_refs) == 1
    assert r.evidence_refs[0]["source_system"] == "CHG"
    assert r.evidence_rows["change"]["change_id"] == "CHG-1002"


def test_determinism(chg_df):
    a = run(chg_df)
    b = run(chg_df)
    assert [r.summary for r in a] == [r.summary for r in b]
    assert [r.exception_type for r in a] == [r.exception_type for r in b]


def test_missing_change_id_mapping_raises(chg_df):
    mapping = {k: v for k, v in CHG_MAPPING.items() if k != "change_id"}
    with pytest.raises(ValueError):
        run_test_2_1(chg_df, mapping, Test21Config())


def test_fail_safe_test_evidence_unmapped_flags_all(chg_df):
    # With no test_evidence_ref column mapped, every change is flagged on the
    # test-evidence dimension (mirrors Test 1.1's fail-safe).
    mapping = {k: v for k, v in CHG_MAPPING.items() if k != "test_evidence_ref"}
    results = run(chg_df, mapping=mapping)
    # all 8 changes flagged no_test_evidence
    assert _ids(results, "change_no_test_evidence") == sorted(chg_df["change_id"].tolist())


def _by_id(results, change_id):
    return next((r for r in results if r.summary.get("change_id") == change_id), None)
