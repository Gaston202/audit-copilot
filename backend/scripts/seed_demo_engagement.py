"""Seed a clean, rich demo engagement through the ITGC API.

Creates 'Demo Manufacturing SARL' (auditor label 'Demo Auditor'), uploads all
anonymized sample extracts with canonical mappings, runs all 10 tests, drafts
findings, polishes one accepted finding, remediates a few exceptions, and runs
the Module 4 AI-assisted document review. Reuses the exact payloads proven by
scripts/e2e_workflow.py but skips its assertions.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx

API = os.environ.get("ITGC_API_URL", "http://localhost:8000")
SAMPLES = Path(__file__).resolve().parent.parent / "sample_data"
EMAIL, PASSWORD = "auditor@itgc.local", "auditor-demo-2026"
AUDITOR = "Demo Auditor"


def up(client, eid, fname, module, source, mime="text/csv"):
    with open(SAMPLES / fname, "rb") as f:
        r = client.post(
            f"/engagements/{eid}/extracts",
            data={"module": module, "source_system": source},
            files={"file": (fname, f, mime)},
        )
    r.raise_for_status()
    return r.json()["extract_id"]


def mapx(client, eid_x, mapping):
    r = client.put(f"/extracts/{eid_x}/mapping", json={"column_mapping": mapping})
    r.raise_for_status()


def run(client, eid, control):
    r = client.post(f"/engagements/{eid}/runs/{control}")
    r.raise_for_status()
    return r.json()


def main() -> int:
    c = httpx.Client(base_url=API, timeout=180.0)
    h = c.get("/health").json()
    print("health:", h["status"], h["database"], "llm:", h["model_reachable"])
    tok = c.post("/auth/login", json={"email": EMAIL, "password": PASSWORD}).json()["access_token"]
    c.headers["Authorization"] = f"Bearer {tok}"

    eng = c.post(
        "/engagements",
        json={"client_label": "Demo Manufacturing SARL", "period": "2026-H1", "auditor": AUDITOR},
    ).json()
    eid = eng["id"]
    print("engagement:", eid)

    # ---- M1 ----
    ad11 = up(c, eid, "ad_new_accounts_sample.csv", "access_management", "AD")
    mapx(
        c,
        ad11,
        {
            "account_name": "samaccountname",
            "employee_id": "employeeID",
            "display_name": "displayname",
            "enabled": "enabled",
            "created_date": "whencreated",
            "access_request_ref": "access_request_id",
        },
    )
    r11 = run(c, eid, "test-1.1")
    print("1.1:", r11["exceptions_created"])

    ad12 = up(c, eid, "ad_users_sample.csv", "access_management", "AD")
    mapx(
        c,
        ad12,
        {
            "account_name": "samaccountname",
            "employee_id": "employeeID",
            "display_name": "displayname",
            "enabled": "enabled",
            "last_logon": "lastlogondate",
        },
    )
    hr12 = up(c, eid, "hr_terminations_sample.csv", "access_management", "HR")
    mapx(
        c,
        hr12,
        {
            "employee_id": "employee_id",
            "full_name": "full_name",
            "termination_date": "termination_date",
            "employment_status": "employment_status",
        },
    )
    r12 = run(c, eid, "test-1.2")
    print("1.2:", r12["exceptions_created"])

    pr13 = up(c, eid, "ad_privileged_groups_sample.csv", "access_management", "AD_PRIV")
    mapx(
        c,
        pr13,
        {
            "account_name": "samaccountname",
            "employee_id": "employeeID",
            "display_name": "displayname",
            "privileged_role": "privileged_role",
            "justification": "justification",
        },
    )
    r13 = run(c, eid, "test-1.3")
    print("1.3:", r13["exceptions_created"])

    pw14 = up(c, eid, "pwd_policy_compliance_sample.csv", "access_management", "PWD")
    mapx(
        c,
        pw14,
        {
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
        },
    )
    r14 = run(c, eid, "test-1.4")
    print("1.4:", r14["exceptions_created"])

    uar15 = up(c, eid, "user_access_rights_sample.csv", "access_management", "UAR")
    mapx(
        c,
        uar15,
        {
            "account_name": "samaccountname",
            "employee_id": "employeeID",
            "display_name": "displayname",
            "access_right": "access_right",
            "assignment_date": "assignment_date",
            "justification": "justification",
        },
    )
    rm15 = up(c, eid, "role_matrix_sample.csv", "access_management", "ROLE_MATRIX")
    mapx(c, rm15, {"role": "role", "authorized_access_right": "authorized_access_right"})
    r15 = run(c, eid, "test-1.5")
    print("1.5:", r15["exceptions_created"])

    # ---- M2 ----
    chg = up(c, eid, "change_log_sample.csv", "change_mgmt", "CHG")
    mapx(
        c,
        chg,
        {
            "change_id": "change_id",
            "description": "description",
            "requester": "requester",
            "approver": "approver",
            "approval_date": "approval_date",
            "test_evidence_ref": "test_evidence_ref",
            "change_date": "change_date",
            "requester_role": "requester_role",
            "approver_role": "approver_role",
        },
    )
    r21 = run(c, eid, "test-2.1")
    print("2.1:", r21["exceptions_created"])

    sod = up(c, eid, "sod_matrix_sample.csv", "change_mgmt", "SOD_MATRIX")
    mapx(c, sod, {"role_a": "role_a", "role_b": "role_b"})
    r22 = run(c, eid, "test-2.2")
    print("2.2:", r22["exceptions_created"])

    # ---- M3 ----
    bk = up(c, eid, "backup_log_sample.csv", "computer_ops", "BACKUP")
    mapx(
        c,
        bk,
        {
            "backup_job_id": "backup_job_id",
            "system": "system",
            "scheduled_time": "scheduled_time",
            "actual_time": "actual_time",
            "backup_status": "backup_status",
            "restoration_test_ref": "restoration_test_ref",
            "restoration_test_date": "restoration_test_date",
        },
    )
    r31 = run(c, eid, "test-3.1")
    print(
        "3.1:",
        r31["exceptions_created"],
        "metrics:",
        r31.get("metrics", {}).get("completeness_pct"),
    )

    sla = up(c, eid, "sla_matrix_sample.csv", "computer_ops", "SLA_MATRIX")
    mapx(c, sla, {"priority": "priority", "sla_hours": "sla_hours"})
    inc = up(c, eid, "incident_register_sample.csv", "computer_ops", "INCIDENT")
    mapx(
        c,
        inc,
        {
            "incident_id": "incident_id",
            "open_date": "open_date",
            "close_date": "close_date",
            "priority": "priority",
            "resolution_status": "resolution_status",
        },
    )
    r32 = run(c, eid, "test-3.2")
    print("3.2:", r32["exceptions_created"])

    # ---- M4 ----
    ifc = up(c, eid, "interfaces_sample.csv", "it_deps", "INTERFACE")
    mapx(
        c,
        ifc,
        {
            "source_system": "source_system",
            "source_field": "source_field",
            "target_system": "target_system",
            "target_field": "target_field",
            "reconciliation_control": "reconciliation_control",
        },
    )
    r43 = run(c, eid, "test-4.3")
    print("4.3:", r43["exceptions_created"])

    # ---- M4 AI-assisted document review (Key Report config) ----
    with open(SAMPLES / "key_report_config_sample.md", "rb") as f:
        dep = c.post(
            f"/engagements/{eid}/dependencies/analyze",
            data={"kind": "key_report"},
            files={"file": ("key_report_config_sample.md", f, "text/markdown")},
        ).json()
    print("M4 review source:", dep.get("source"), "| model:", dep.get("model"))
    deps = c.get(f"/engagements/{eid}/dependencies").json()
    dep_id = deps[0]["id"]
    c.put(
        f"/dependencies/{dep_id}", json={"status": "accepted", "auditor": AUDITOR}
    ).raise_for_status()
    print("M4 review accepted")

    # ---- Findings: draft narrative for one 2.2 SoD exception, polish + accept ----
    excs = c.get(f"/engagements/{eid}/exceptions").json()
    sod_exc = next(e for e in excs if e["control_id"] == "2.2")
    fin = c.post(f"/exceptions/{sod_exc['id']}/narrative", timeout=180.0).json()
    print("finding source:", fin.get("source"), "| id:", fin.get("id"))
    fid = fin["id"]
    # Polish the narrative to production wording (the auditor-edit step of the flow)
    polished = {
        "observation": (
            "For change CHG-1005, the requester and the approver are the same person "
            "(domain account j.martin). The change-management procedure requires that "
            "development changes be approved by a person other than the requester. "
            "One of 8 changes tested in the period (12.5%) was self-approved."
        ),
        "risk": (
            "Self-approval removes the independent review that detects unauthorized or "
            "defective changes. A developer could push unreviewed code into production, "
            "which may result in incorrect financial processing or undetected data "
            "manipulation in systems feeding the financial statements."
        ),
        "root_cause": (
            "The workflow tool does not technically prevent self-approval, and the "
            "change-management standard operating procedure does not restate the "
            "requester/approver segregation for emergency changes."
        ),
        "recommendation": (
            "Enforce a system rule preventing the approver from equaling the requester "
            "in the change tool, and require documented delegated approval for emergency "
            "changes. Re-perform SoD testing after remediation."
        ),
    }
    upd = c.put(f"/findings/{fid}", json={**polished, "status": "accepted", "auditor": AUDITOR})
    upd.raise_for_status()
    print("finding accepted")

    # ---- Remediate two exceptions (audit-trail entries) ----
    exc11 = next(e for e in excs if e["control_id"] == "1.1")
    rem1 = c.post(
        f"/exceptions/{exc11['id']}/remediate",
        json={
            "action_type": "access_request_ref",
            "access_request_ref": "ARF-2026-0142",
            "justification": "Late-filed Access Request form located and validated with HR.",
        },
    )
    print("remediate 1.1:", rem1.status_code)
    exc21 = next(e for e in excs if e["control_id"] == "2.1")
    rem2 = c.post(
        f"/exceptions/{exc21['id']}/remediate",
        json={
            "action_type": "evidence_ref",
            "evidence_ref": "TEST-EVID-CHG-1002",
            "justification": "Test evidence filed by the client after extract date.",
        },
    )
    print("remediate 2.1:", rem2.status_code)

    # ---- Audit trail verify ----
    trail = c.get(f"/engagements/{eid}/audit-trail").json()
    print("audit-trail entries:", len(trail) if isinstance(trail, list) else trail.keys())

    print("\nENGAGEMENT_ID:", eid)
    return 0


if __name__ == "__main__":
    sys.exit(main())
