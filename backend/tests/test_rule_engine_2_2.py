"""Unit tests for the Test 2.2 rule engine (pure function).

Test 2.2 — Segregation of Duties violation in change approval (FR-2.2.1–2.2.3):
flag changes where the requester == approver, and (optionally, via a SoD
matrix) changes where the requester/approver roles are an incompatible pair.

Covers:
  - requester == approver -> change_sod_requester_approver / High
  - incompatible roles via SOD_MATRIX -> change_incompatible_roles / High
  - skip-not-flag when roles are unmapped (SoD dimension untestable)
  - skip-not-flag when no matrix and no config pairs
  - report change_id/requester/approver/date (FR-2.2.3)
  - determinism
  - missing required mapping -> ValueError
"""

from pathlib import Path

import pandas as pd
import pytest

from app.services.rule_engine import Test22Config, run_test_2_2

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_data"

CHG_MAPPING = {
    "change_id": "change_id",
    "requester": "requester",
    "approver": "approver",
    "change_date": "change_date",
    "requester_role": "requester_role",
    "approver_role": "approver_role",
}
SOD_MAPPING = {"role_a": "role_a", "role_b": "role_b"}


@pytest.fixture
def chg_df() -> pd.DataFrame:
    return pd.read_csv(SAMPLE_DIR / "change_log_sample.csv", dtype=str).fillna("")


@pytest.fixture
def sod_df() -> pd.DataFrame:
    return pd.read_csv(SAMPLE_DIR / "sod_matrix_sample.csv", dtype=str).fillna("")


def run(chg, sod=None, chg_map=CHG_MAPPING, config=None):
    return run_test_2_2(
        chg_df=chg,
        chg_mapping=chg_map,
        config=config or Test22Config(),
        sod_df=sod,
        sod_mapping=SOD_MAPPING if sod is not None else None,
    )


def _by_id(results, change_id):
    return [r for r in results if r.summary.get("change_id") == change_id]


def test_requester_equals_approver_flagged_high(chg_df):
    results = run(chg_df, sod=None)  # no matrix needed for this check
    hits = _by_id(results, "CHG-1005")
    assert len(hits) == 1
    r = hits[0]
    assert r.exception_type == "change_sod_requester_approver"
    assert r.severity == "High"
    assert r.control_id == "2.2"
    assert r.rule_id == "test_2_2.requester_equals_approver"
    assert r.summary["violation"] == "requester_equals_approver"


def test_incompatible_roles_via_matrix(chg_df, sod_df):
    results = run(chg_df, sod=sod_df)
    hits = _by_id(results, "CHG-1006")
    assert len(hits) == 1
    r = hits[0]
    assert r.exception_type == "change_incompatible_roles"
    assert r.severity == "High"
    assert r.summary["violation"] == "incompatible_roles"
    assert r.summary["requester_role"] == "Developer"
    assert r.summary["approver_role"] == "Change Manager"


def test_no_matrix_no_incompatible_roles(chg_df):
    # Without the matrix (and no config pairs), only requester==approver fires.
    results = run(chg_df, sod=None)
    types = {r.exception_type for r in results}
    assert types == {"change_sod_requester_approver"}
    assert len(results) == 1


def test_skip_when_roles_unmapped(chg_df, sod_df):
    # Roles not mapped -> incompatible-roles dimension is untestable -> skip.
    mapping = {k: v for k, v in CHG_MAPPING.items() if k not in ("requester_role", "approver_role")}
    results = run(chg_df, sod=sod_df, chg_map=mapping)
    assert all(r.exception_type == "change_sod_requester_approver" for r in results)
    assert len(results) == 1  # only CHG-1005


def test_config_incompatible_pairs_override(chg_df):
    # Config pairs work even without a matrix extract (FR-2.2.2 future-proofing).
    cfg = Test22Config(incompatible_roles=(("Developer", "Release Manager"),))
    # CHG-1001 has Developer/Release Manager -> flagged
    results = run(chg_df, sod=None, config=cfg)
    chg1001 = _by_id(results, "CHG-1001")
    assert any(r.exception_type == "change_incompatible_roles" for r in chg1001)


def test_report_fields(chg_df, sod_df):
    results = run(chg_df, sod=sod_df)
    r = _by_id(results, "CHG-1005")[0]
    assert r.summary["change_id"] == "CHG-1005"
    assert r.summary["requester"] == "lee"
    assert r.summary["approver"] == "lee"
    assert r.summary["change_date"] == "2026-06-10"
    assert len(r.evidence_refs) == 1
    assert r.evidence_refs[0]["source_system"] == "CHG"


def test_determinism(chg_df, sod_df):
    a = run(chg_df, sod=sod_df)
    b = run(chg_df, sod=sod_df)
    assert [r.summary for r in a] == [r.summary for r in b]


def test_missing_required_mapping_raises(chg_df):
    mapping = {k: v for k, v in CHG_MAPPING.items() if k != "approver"}
    with pytest.raises(ValueError):
        run_test_2_2(chg_df, mapping, Test22Config())
