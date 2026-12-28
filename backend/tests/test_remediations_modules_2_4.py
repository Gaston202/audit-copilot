"""Hermetic tests for the exception_type → remediation action_type mapping
(Workstream C). No database required: these exercise the pure
`expected_action_for` lookup that the remediation endpoint delegates to.

Covers Module 1 (preserved behavior), Modules 2/3/4 (new), and the non-remediable
exception types that must return None (→ 409 in the endpoint).
"""

from app.routers.remediations import expected_action_for

# ---- Module 1 — Access Management (preserved behavior) ----


def test_module1_access_request_maps_to_arf():
    assert expected_action_for("no_access_request") == "access_request_ref"


def test_module1_justification_types():
    assert expected_action_for("super_user_no_justification") == "justification"
    assert expected_action_for("access_outside_role_matrix") == "justification"
    assert expected_action_for("access_without_justification") == "justification"


def test_module1_non_remediable_types_return_none():
    # 1.2 / 1.4 exception types require a source-system fix, not an after-the-fact ref.
    assert expected_action_for("active_account") is None
    assert expected_action_for("login_after_termination") is None
    assert expected_action_for("unmatched") is None
    assert expected_action_for("password_policy_noncompliance") is None


# ---- Module 2 — Change Management ----


def test_module2_missing_evidence_maps_to_evidence_ref():
    assert expected_action_for("change_no_test_evidence") == "evidence_ref"
    assert expected_action_for("change_no_approval") == "evidence_ref"


def test_module2_sod_maps_to_justification():
    assert expected_action_for("change_sod_requester_approver") == "justification"
    assert expected_action_for("change_incompatible_roles") == "justification"


# ---- Module 3 — Computer Operations ----


def test_module3_restoration_maps_to_evidence_ref():
    # Distinct action from the same control's other exception type (3.1 has two).
    assert expected_action_for("backup_no_restoration_test") == "evidence_ref"


def test_module3_backup_failure_maps_to_justification():
    assert expected_action_for("backup_failed_or_incomplete") == "justification"


def test_module3_incident_types_map_to_justification():
    assert expected_action_for("incident_no_sla_category") == "justification"
    assert expected_action_for("incident_sla_breach") == "justification"


def test_module3_same_control_different_actions():
    # The exception_type key (not control_id) is what lets 3.1's two exception
    # types take different remediation actions.
    assert expected_action_for("backup_no_restoration_test") == "evidence_ref"
    assert expected_action_for("backup_failed_or_incomplete") == "justification"
    assert expected_action_for("backup_no_restoration_test") != expected_action_for(
        "backup_failed_or_incomplete"
    )


# ---- Module 4 — IT Dependencies ----


def test_module4_interface_maps_to_evidence_ref():
    assert expected_action_for("interface_no_reconciliation") == "evidence_ref"


# ---- Unknown / empty ----


def test_unknown_exception_type_returns_none():
    assert expected_action_for("does_not_exist") is None
    assert expected_action_for("") is None
