"""Tests for the optional per-run config overrides exposed by the runs router
(Tests 2.2 / 3.1 / 3.2 — SRS FR-0.4 + per-test config FRs).

The runs endpoints accept an OPTIONAL JSON body that overrides the rule-engine
config defaults. These tests cover the pure ``body -> config`` translators in
``app.routers.runs`` — the resulting rule-engine behavior with overridden configs
is already covered by the per-test rule-engine suites
(``test_rule_engine_2_2/3_1/3_2.py``), so this file stays DB-free and focuses on the
translation layer that wiring through the body added.
"""

from __future__ import annotations

from app.routers.runs import (
    _test22_config_from_body,
    _test31_config_from_body,
    _test32_config_from_body,
)
from app.schemas import Test22RunConfig, Test31RunConfig, Test32RunConfig

# ---- Test 3.1 — restoration_lookback_days ----------------------------------


def test_test31_default_when_no_body():
    cfg = _test31_config_from_body(None)
    assert cfg.restoration_lookback_days == 30  # dataclass default preserved


def test_test31_default_when_field_none():
    # An empty body (field left null) must NOT override the default.
    cfg = _test31_config_from_body(Test31RunConfig())
    assert cfg.restoration_lookback_days == 30


def test_test31_override_applied():
    cfg = _test31_config_from_body(Test31RunConfig(restoration_lookback_days=120))
    assert cfg.restoration_lookback_days == 120


# ---- Test 3.2 — sla_thresholds ---------------------------------------------


def test_test32_default_when_no_body():
    cfg = _test32_config_from_body(None)
    assert cfg.sla_thresholds == {"P1": 4.0, "P2": 24.0, "P3": 72.0}


def test_test32_default_when_field_none():
    cfg = _test32_config_from_body(Test32RunConfig())
    assert cfg.sla_thresholds == {"P1": 4.0, "P2": 24.0, "P3": 72.0}


def test_test32_override_replaces_thresholds():
    cfg = _test32_config_from_body(Test32RunConfig(sla_thresholds={"P1": 2.0, "P4": 200.0}))
    assert cfg.sla_thresholds == {"P1": 2.0, "P4": 200.0}
    # Override replaces (does not merge into) the defaults.
    assert "P2" not in cfg.sla_thresholds


# ---- Test 2.2 — incompatible_roles -----------------------------------------


def test_test22_default_when_no_body():
    cfg = _test22_config_from_body(None)
    assert cfg.incompatible_roles == ()


def test_test22_default_when_field_none():
    cfg = _test22_config_from_body(Test22RunConfig())
    assert cfg.incompatible_roles == ()


def test_test22_override_parses_pairs():
    cfg = _test22_config_from_body(
        Test22RunConfig(
            incompatible_roles=[["Developer", "Release Manager"], ["Analyst", "Approver"]]
        )
    )
    assert cfg.incompatible_roles == (
        ("Developer", "Release Manager"),
        ("Analyst", "Approver"),
    )


def test_test22_override_drops_short_pairs():
    # Pairs with fewer than two elements are ignored, not crashed on.
    cfg = _test22_config_from_body(
        Test22RunConfig(incompatible_roles=[["Developer", "Release Manager"], ["solo"]])
    )
    assert cfg.incompatible_roles == (("Developer", "Release Manager"),)
