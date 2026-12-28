"""Unit tests for the Test 4.3 rule engine (pure function).

Test 4.3 — Interfaces with no reconciliation control (FR-4.3):
flag interface mappings whose reconciliation_control is not a truthy "yes".

Covers:
  - reconciliation_control == Y -> PASS
  - empty reconciliation_control -> interface_no_reconciliation / Medium
  - "N" -> flagged
  - determinism
  - missing required mapping -> ValueError
  - fail-safe: reconciliation_control unmapped -> flags every interface
"""

from pathlib import Path

import pandas as pd
import pytest

from app.services.rule_engine import Test43Config, run_test_4_3

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_data"

IFACE_MAPPING = {
    "source_system": "source_system",
    "source_field": "source_field",
    "target_system": "target_system",
    "target_field": "target_field",
    "reconciliation_control": "reconciliation_control",
}


@pytest.fixture
def iface_df() -> pd.DataFrame:
    return pd.read_csv(SAMPLE_DIR / "interfaces_sample.csv", dtype=str).fillna("")


def run(df, mapping=IFACE_MAPPING, config=None):
    return run_test_4_3(iface_df=df, iface_mapping=mapping, config=config or Test43Config())


def _by_src_tgt(results, src, tgt):
    return next(
        (
            r
            for r in results
            if r.summary.get("source_system") == src and r.summary.get("target_system") == tgt
        ),
        None,
    )


def test_reconciled_passes(iface_df):
    results = run(iface_df)
    assert _by_src_tgt(results, "SAP", "OracleGL") is None
    assert _by_src_tgt(results, "CRM", "DW") is None


def test_no_reconciliation_flagged_medium(iface_df):
    results = run(iface_df)
    r = _by_src_tgt(results, "LegacyHR", "Payroll")  # "N"
    assert r is not None
    assert r.exception_type == "interface_no_reconciliation"
    assert r.severity == "Medium"
    assert r.control_id == "4.3"
    assert r.rule_id == "test_4_3.interface_no_reconciliation"
    assert r.summary["has_reconciliation_control"] is False


def test_empty_reconciliation_flagged(iface_df):
    results = run(iface_df)
    assert _by_src_tgt(results, "Salesforce", "BI") is not None
    assert _by_src_tgt(results, "Mainframe", "DW") is not None


def test_total_flagged(iface_df):
    results = run(iface_df)
    assert len(results) == 3


def test_evidence_refs(iface_df):
    results = run(iface_df)
    r = _by_src_tgt(results, "LegacyHR", "Payroll")
    assert len(r.evidence_refs) == 1
    assert r.evidence_refs[0]["source_system"] == "INTERFACE"
    assert r.evidence_rows["interface"]["source_system"] == "LegacyHR"


def test_determinism(iface_df):
    a = run(iface_df)
    b = run(iface_df)
    assert [r.summary for r in a] == [r.summary for r in b]


def test_missing_required_mapping_raises(iface_df):
    mapping = {k: v for k, v in IFACE_MAPPING.items() if k != "target_field"}
    with pytest.raises(ValueError):
        run_test_4_3(iface_df, mapping, Test43Config())


def test_fail_safe_reconciliation_unmapped_flags_all(iface_df):
    mapping = {k: v for k, v in IFACE_MAPPING.items() if k != "reconciliation_control"}
    results = run(iface_df, mapping=mapping)
    assert len(results) == len(iface_df)
    assert all(r.exception_type == "interface_no_reconciliation" for r in results)
