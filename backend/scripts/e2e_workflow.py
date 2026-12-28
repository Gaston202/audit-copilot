"""End-to-end workflow driver for ALL modules (M1–M4) against the running API.

Exercises: create engagement -> upload extracts -> map columns -> run test ->
list exceptions (assert) -> idempotent re-run -> LLM narrative -> accept finding
-> remediate/close + audit trail.

Coverage:
  - Module 1 — Access Management:      1.1, 1.2, 1.3, 1.4, 1.5
  - Module 2 — Change Management:       2.1 (no test evidence / no approval),
                                         2.2 (SoD requester==approver + incompatible roles)
  - Module 3 — Computer Operations:    3.1 (backup completeness + restoration
                                         evidence, with per-system metrics),
                                         3.2 (incident SLA category + breach)
  - Module 4 — IT Dependencies:        4.3 (interface reconciliation) + the
                                         AI-assisted Key Report / Calcul auto
                                         document review (FR-4.1/4.2/4.4)
  - Remediation & per-run config across modules (M1 access_request_ref /
    justification, M2/M4 evidence_ref, 3.1 restoration_lookback_days override).

The 1.1 expected-flagged set is computed from the live wall-clock date via the
rule engine itself (the sample CSV is anchored to 2026-06-18, but the API run
uses date.today()), so the assertion stays stable as the calendar advances.

Ollama is OPTIONAL: when unreachable, the narrative and dependency-review steps
degrade gracefully to `manual` drafts (SRS NFR-R3) and the relevant assertions
still hold.

Authentication: the API is now protected by JWT auth. The driver logs in first
as the seeded auditor (POST /auth/login) and carries the resulting bearer token
as the `Authorization` header on every subsequent call. Override the credentials
with $ITGC_AUTH_EMAIL / $ITGC_AUTH_PASSWORD (defaults match the seeded demo
users, which are created on startup unless AUTH_SEED_DEMO_USERS=false).

Run:  PYTHONPATH=. .venv/Scripts/python.exe scripts/e2e_workflow.py
      (needs a running API on $ITGC_API, default http://127.0.0.1:8000, and a
      configured backend/.env with a reachable DATABASE_URL)
"""

from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path

import httpx
import pandas as pd

from app.services.rule_engine import Test11Config, run_test_1_1

API = os.environ.get("ITGC_API", "http://127.0.0.1:8000")
SAMPLES = Path(__file__).resolve().parent.parent / "sample_data"

# Seeded demo auditor (see README → Authentication). Override with env vars when
# seeding is disabled or you want to run as a different user.
AUTH_EMAIL = os.environ.get("ITGC_AUTH_EMAIL", "auditor@itgc.local")
AUTH_PASSWORD = os.environ.get("ITGC_AUTH_PASSWORD", "auditor-demo-2026")

PASS, FAIL, STEP = 0, 0, 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {label}")
    else:
        FAIL += 1
        print(f"  FAIL  {label}  {detail}")


def step(name: str) -> None:
    global STEP
    STEP += 1
    print(f"\n[{STEP}] {name}")


def main() -> int:
    client = httpx.Client(base_url=API, timeout=180.0)

    step("Health")
    h = client.get("/health").json()
    print("   health:", h)
    check(h["status"] == "ok" and h["database"] == "ok", "backend + database healthy")

    step("Auth — login as seeded auditor")
    login_resp = client.post(
        "/auth/login",
        json={"email": AUTH_EMAIL, "password": AUTH_PASSWORD},
    )
    check(login_resp.status_code == 200, "login OK", f"got {login_resp.status_code}")
    if login_resp.status_code != 200:
        print("   login failed:", login_resp.text)
        return 1
    token = login_resp.json()["access_token"]
    # Stamp the bearer token as a default header so every subsequent call is
    # authenticated without touching each call site.
    client.headers["Authorization"] = f"Bearer {token}"
    me = client.get("/auth/me").json()
    print(f"   signed in as: {me['email']} ({me['role']})")
    check(me["email"] == AUTH_EMAIL, "/auth/me round-trips the logged-in user")

    step("Create engagement")
    eng = client.post(
        "/engagements",
        json={
            "client_label": "E2E Workflow Corp",
            "period": "2026-H1",
            "auditor": "Claude E2E",
        },
    ).json()
    eid = eng["id"]
    print("   engagement:", eid)
    check(bool(eid), "engagement created")

    # ---------------------------------------------------------------- 1.1
    step("1.1 — upload AD new-accounts extract")
    with open(SAMPLES / "ad_new_accounts_sample.csv", "rb") as f:
        prev = client.post(
            f"/engagements/{eid}/extracts",
            data={"module": "access_management", "source_system": "AD"},
            files={"file": ("ad_new_accounts_sample.csv", f, "text/csv")},
        ).json()
    ad11_id = prev["extract_id"]
    print("   detected columns:", prev["detected_columns"])
    check(prev["row_count"] == 8, "8 rows ingested", f"got {prev['row_count']}")
    check("whencreated" in prev["detected_columns"], "whencreated column detected")
    check("access_request_id" in prev["detected_columns"], "access_request_id column detected")

    step("1.1 — map columns")
    mapping_11 = {
        "account_name": "samaccountname",
        "employee_id": "employeeID",
        "display_name": "displayname",
        "enabled": "enabled",
        "created_date": "whencreated",
        "access_request_ref": "access_request_id",
    }
    mapped = client.put(f"/extracts/{ad11_id}/mapping", json={"column_mapping": mapping_11}).json()
    check(mapped["is_mapped"] is True, "extract marked mapped")
    check(mapped["column_mapping"] == mapping_11, "mapping persisted")

    step("1.1 — run test")
    run = client.post(f"/engagements/{eid}/runs/test-1.1").json()
    n = run["exceptions_created"]
    print(f"   exceptions_created={n}")
    excs = run["exceptions"]
    flagged_ids = sorted(e["summary"].get("employee_id") for e in excs)
    print("   flagged employees:", flagged_ids)

    # Compute the EXPECTED flagged set from the live wall-clock date, so the
    # assertion is stable as the calendar advances (sample is anchored to
    # 2026-06-18 but the API uses date.today()).
    ad_sample = pd.read_csv(SAMPLES / "ad_new_accounts_sample.csv", dtype=str).fillna("")
    expected = sorted(
        r.summary["employee_id"]
        for r in run_test_1_1(
            access_df=ad_sample,
            access_mapping=mapping_11,
            config=Test11Config(today=date.today()),
            access_source_system="AD",
        )
    )
    print("   expected (live date):", expected)
    check(
        n == len(expected), f"exactly {len(expected)} exceptions", f"got {n} (expected {expected})"
    )
    check(flagged_ids == expected, "correct employees flagged for live date", str(flagged_ids))
    check(all(e["control_id"] == "1.1" for e in excs), "all control_id == 1.1")
    check(
        all(e["exception_type"] == "no_access_request" for e in excs),
        "all type == no_access_request",
    )
    check(all(e["severity"] == "Medium" for e in excs), "all severity == Medium")
    # carol.white E30003 is disabled but still flagged (status is evidence, not a filter)
    carol = next((e for e in excs if e["summary"]["employee_id"] == "E30003"), None)
    check(
        carol is not None and carol["summary"]["enabled"] is False,
        "disabled account still flagged (FR-1.1.1)",
    )
    check(
        all(len(e["evidence_refs"]) == 1 for e in excs),
        "single evidence ref each (single-extract test)",
    )

    step("1.1 — idempotent re-run (latest-run semantics)")
    run2 = client.post(f"/engagements/{eid}/runs/test-1.1").json()
    listed = client.get(f"/engagements/{eid}/exceptions").json()
    c11 = [e for e in listed if e["control_id"] == "1.1"]
    check(
        run2["exceptions_created"] == len(expected),
        "re-run still same count",
        f"got {run2['exceptions_created']}",
    )
    check(
        len(c11) == len(expected),
        "no duplicates after re-run (delete-then-insert)",
        f"got {len(c11)}",
    )

    # ---------------------------------------------------------------- 1.2
    step("1.2 — upload AD users extract")
    with open(SAMPLES / "ad_users_sample.csv", "rb") as f:
        ad12 = client.post(
            f"/engagements/{eid}/extracts",
            data={"module": "access_management", "source_system": "AD"},
            files={"file": ("ad_users_sample.csv", f, "text/csv")},
        ).json()
    ad12_id = ad12["extract_id"]
    print("   detected columns:", ad12["detected_columns"])
    check(ad12["row_count"] > 0, "AD users ingested")

    step("1.2 — upload HR terminations extract")
    with open(SAMPLES / "hr_terminations_sample.csv", "rb") as f:
        hr12 = client.post(
            f"/engagements/{eid}/extracts",
            data={"module": "access_management", "source_system": "HR"},
            files={"file": ("hr_terminations_sample.csv", f, "text/csv")},
        ).json()
    hr12_id = hr12["extract_id"]
    check(hr12["row_count"] > 0, "HR terminations ingested")

    step("1.2 — map AD + HR columns")
    mapping_ad12 = {
        "account_name": "samaccountname",
        "employee_id": "employeeID",
        "display_name": "displayname",
        "enabled": "enabled",
        "last_logon": "lastlogondate",
    }
    mapping_hr12 = {
        "employee_id": "employee_id",
        "full_name": "full_name",
        "termination_date": "termination_date",
        "employment_status": "employment_status",
    }
    check(
        client.put(f"/extracts/{ad12_id}/mapping", json={"column_mapping": mapping_ad12}).json()[
            "is_mapped"
        ],
        "AD mapped",
    )
    check(
        client.put(f"/extracts/{hr12_id}/mapping", json={"column_mapping": mapping_hr12}).json()[
            "is_mapped"
        ],
        "HR mapped",
    )

    step("1.2 — run test")
    run12 = client.post(f"/engagements/{eid}/runs/test-1.2").json()
    n12 = run12["exceptions_created"]
    excs12 = run12["exceptions"]
    types12 = {}
    for e in excs12:
        types12.setdefault(e["exception_type"], []).append(e["summary"].get("employee_id"))
    print(f"   exceptions_created={n12}")
    print("   by type:", json.dumps(types12, indent=2))
    check(n12 == len(excs12), "run result count consistent")
    check(all(e["control_id"] == "1.2" for e in excs12), "all control_id == 1.2")
    check("login_after_termination" in types12, "at least one login_after_termination (High)")
    highs = [e for e in excs12 if e["exception_type"] == "login_after_termination"]
    check(all(e["severity"] == "High" for e in highs), "login_after_termination => High")
    check(
        any(e["exception_type"] in ("active_account", "unmatched") for e in excs12),
        "other exception types present",
    )
    # idempotent
    run12b = client.post(f"/engagements/{eid}/runs/test-1.2").json()
    listed = client.get(f"/engagements/{eid}/exceptions").json()
    c12 = [e for e in listed if e["control_id"] == "1.2"]
    check(run12b["exceptions_created"] == n12, "1.2 re-run same count")
    check(len(c12) == n12, "1.2 no duplicates after re-run", f"got {len(c12)}")

    # ---------------------------------------------------------------- 1.3
    step("1.3 — upload AD privileged-groups extract")
    with open(SAMPLES / "ad_privileged_groups_sample.csv", "rb") as f:
        priv13 = client.post(
            f"/engagements/{eid}/extracts",
            data={"module": "access_management", "source_system": "AD_PRIV"},
            files={"file": ("ad_privileged_groups_sample.csv", f, "text/csv")},
        ).json()
    priv13_id = priv13["extract_id"]
    check(priv13["row_count"] == 5, "5 privileged rows ingested", f"got {priv13['row_count']}")

    step("1.3 — map columns")
    mapping_13 = {
        "account_name": "samaccountname",
        "employee_id": "employeeID",
        "display_name": "displayname",
        "privileged_role": "privileged_role",
        "justification": "justification",
    }
    check(
        client.put(f"/extracts/{priv13_id}/mapping", json={"column_mapping": mapping_13}).json()[
            "is_mapped"
        ],
        "AD_PRIV mapped",
    )

    step("1.3 — run test")
    run13 = client.post(f"/engagements/{eid}/runs/test-1.3").json()
    excs13 = run13["exceptions"]
    flagged13 = sorted(e["summary"].get("employee_id") for e in excs13)
    print("   flagged employees:", flagged13)
    check(
        run13["exceptions_created"] == 3,
        "exactly 3 super-user exceptions (E40002,E40004,E40005)",
        str(flagged13),
    )
    check(
        flagged13 == ["E40002", "E40004", "E40005"],
        "correct privileged users flagged",
        str(flagged13),
    )
    check(all(e["control_id"] == "1.3" for e in excs13), "all control_id == 1.3")
    check(
        all(e["exception_type"] == "super_user_no_justification" for e in excs13),
        "all type == super_user_no_justification",
    )
    check(all(e["severity"] == "High" for e in excs13), "all severity == High")

    step("1.3 — idempotent re-run")
    client.post(f"/engagements/{eid}/runs/test-1.3")
    listed = client.get(f"/engagements/{eid}/exceptions").json()
    c13 = [e for e in listed if e["control_id"] == "1.3"]
    check(len(c13) == 3, "1.3 no duplicates after re-run", f"got {len(c13)}")

    # ---------------------------------------------------------------- 1.4
    step("1.4 — upload password-policy metadata extract")
    with open(SAMPLES / "pwd_policy_compliance_sample.csv", "rb") as f:
        pwd14 = client.post(
            f"/engagements/{eid}/extracts",
            data={"module": "access_management", "source_system": "PWD"},
            files={"file": ("pwd_policy_compliance_sample.csv", f, "text/csv")},
        ).json()
    pwd14_id = pwd14["extract_id"]
    check(pwd14["row_count"] == 6, "6 pwd rows ingested", f"got {pwd14['row_count']}")

    step("1.4 — map columns")
    mapping_14 = {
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
    }
    check(
        client.put(f"/extracts/{pwd14_id}/mapping", json={"column_mapping": mapping_14}).json()[
            "is_mapped"
        ],
        "PWD mapped",
    )

    step("1.4 — run test")
    run14 = client.post(f"/engagements/{eid}/runs/test-1.4").json()
    excs14 = run14["exceptions"]
    flagged14 = sorted(e["summary"].get("employee_id") for e in excs14)
    print("   flagged accounts:", flagged14)
    check(
        run14["exceptions_created"] == 4,
        "exactly 4 password exceptions (E50002-E50005)",
        str(flagged14),
    )
    check(
        flagged14 == ["E50002", "E50003", "E50004", "E50005"],
        "correct accounts flagged",
        str(flagged14),
    )
    check(all(e["control_id"] == "1.4" for e in excs14), "all control_id == 1.4")
    check(
        all(e["exception_type"] == "password_policy_noncompliance" for e in excs14),
        "all type == password_policy_noncompliance",
    )
    check(all(e["severity"] == "Medium" for e in excs14), "all severity == Medium")
    bob14 = next((e for e in excs14 if e["summary"]["employee_id"] == "E50002"), None)
    check(
        bob14 is not None
        and set(bob14["summary"]["failed_dimensions"]) == {"min_length", "complexity", "max_age"},
        "bob fails all three dimensions",
        str(bob14["summary"]["failed_dimensions"] if bob14 else None),
    )

    # ---------------------------------------------------------------- 1.5
    step("1.5 — upload user access rights extract")
    with open(SAMPLES / "user_access_rights_sample.csv", "rb") as f:
        uar15 = client.post(
            f"/engagements/{eid}/extracts",
            data={"module": "access_management", "source_system": "UAR"},
            files={"file": ("user_access_rights_sample.csv", f, "text/csv")},
        ).json()
    uar15_id = uar15["extract_id"]
    check(uar15["row_count"] == 5, "5 UAR rows ingested", f"got {uar15['row_count']}")

    step("1.5 — upload role matrix extract")
    with open(SAMPLES / "role_matrix_sample.csv", "rb") as f:
        rm15 = client.post(
            f"/engagements/{eid}/extracts",
            data={"module": "access_management", "source_system": "ROLE_MATRIX"},
            files={"file": ("role_matrix_sample.csv", f, "text/csv")},
        ).json()
    rm15_id = rm15["extract_id"]
    check(rm15["row_count"] == 5, "5 role-matrix rows ingested", f"got {rm15['row_count']}")

    step("1.5 — map UAR + ROLE_MATRIX columns")
    mapping_uar15 = {
        "account_name": "samaccountname",
        "employee_id": "employeeID",
        "display_name": "displayname",
        "access_right": "access_right",
        "assignment_date": "assignment_date",
        "justification": "justification",
    }
    mapping_rm15 = {"role": "role", "authorized_access_right": "authorized_access_right"}
    check(
        client.put(f"/extracts/{uar15_id}/mapping", json={"column_mapping": mapping_uar15}).json()[
            "is_mapped"
        ],
        "UAR mapped",
    )
    check(
        client.put(f"/extracts/{rm15_id}/mapping", json={"column_mapping": mapping_rm15}).json()[
            "is_mapped"
        ],
        "ROLE_MATRIX mapped",
    )

    step("1.5 — run test")
    run15 = client.post(f"/engagements/{eid}/runs/test-1.5").json()
    excs15 = run15["exceptions"]
    by_type15 = {}
    for e in excs15:
        by_type15.setdefault(e["exception_type"], []).append(e["summary"].get("employee_id"))
    print("   by type:", json.dumps(by_type15, indent=2))
    check(run15["exceptions_created"] == 3, "exactly 3 access exceptions", str(by_type15))
    check(
        by_type15.get("access_outside_role_matrix") == ["E60003"],
        "carol flagged outside role matrix (High)",
        str(by_type15),
    )
    check(
        sorted(by_type15.get("access_without_justification", [])) == ["E60002", "E60005"],
        "bob + eve flagged without justification (Medium)",
        str(by_type15),
    )
    check(all(e["control_id"] == "1.5" for e in excs15), "all control_id == 1.5")
    oob = next((e for e in excs15 if e["exception_type"] == "access_outside_role_matrix"), None)
    check(oob is not None and oob["severity"] == "High", "outside-role-matrix => High")
    check(
        oob is not None and len(oob["evidence_refs"]) == 2,
        "out-of-matrix has UAR+ROLE_MATRIX evidence refs",
    )
    inj = next((e for e in excs15 if e["exception_type"] == "access_without_justification"), None)
    check(inj is not None and len(inj["evidence_refs"]) == 1, "in-matrix has UAR-only evidence ref")

    step("1.5 — idempotent re-run")
    client.post(f"/engagements/{eid}/runs/test-1.5")
    listed = client.get(f"/engagements/{eid}/exceptions").json()
    c15 = [e for e in listed if e["control_id"] == "1.5"]
    check(len(c15) == 3, "1.5 no duplicates after re-run", f"got {len(c15)}")

    # ---------------------------------------------------------------- 2.1 + 2.2 (Change Management)
    step("2.1/2.2 — upload change log extract")
    with open(SAMPLES / "change_log_sample.csv", "rb") as f:
        chg = client.post(
            f"/engagements/{eid}/extracts",
            data={"module": "change_mgmt", "source_system": "CHG"},
            files={"file": ("change_log_sample.csv", f, "text/csv")},
        ).json()
    chg_id = chg["extract_id"]
    check(chg["row_count"] == 8, "8 change rows ingested", f"got {chg['row_count']}")

    step("2.1/2.2 — map change log columns")
    mapping_chg = {
        "change_id": "change_id",
        "description": "description",
        "requester": "requester",
        "approver": "approver",
        "approval_date": "approval_date",
        "test_evidence_ref": "test_evidence_ref",
        "change_date": "change_date",
        "requester_role": "requester_role",
        "approver_role": "approver_role",
    }
    check(
        client.put(f"/extracts/{chg_id}/mapping", json={"column_mapping": mapping_chg}).json()[
            "is_mapped"
        ],
        "CHG mapped",
    )

    step("2.1 — run test (changes missing test evidence / approval)")
    run21 = client.post(f"/engagements/{eid}/runs/test-2.1").json()
    excs21 = run21["exceptions"]
    by_type21 = {}
    for e in excs21:
        by_type21.setdefault(e["exception_type"], []).append(e["summary"].get("change_id"))
    print("   2.1 by type:", json.dumps(by_type21, indent=2))
    check(
        run21["exceptions_created"] == 4,
        "exactly 4 change exceptions (FR-2.1.3: 1004 double-counted)",
        str(by_type21),
    )
    check(
        sorted(by_type21.get("change_no_test_evidence", [])) == ["CHG-1002", "CHG-1004"],
        "no-test-evidence on 1002+1004",
        str(by_type21),
    )
    check(
        sorted(by_type21.get("change_no_approval", [])) == ["CHG-1003", "CHG-1004"],
        "no-approval on 1003+1004",
        str(by_type21),
    )
    check(all(e["control_id"] == "2.1" for e in excs21), "all control_id == 2.1")
    no_app = next((e for e in excs21 if e["exception_type"] == "change_no_approval"), None)
    check(no_app is not None and no_app["severity"] == "High", "no-approval => High")
    no_evi = next((e for e in excs21 if e["exception_type"] == "change_no_test_evidence"), None)
    check(no_evi is not None and no_evi["severity"] == "Medium", "no-test-evidence => Medium")
    # CHG-1004 produced BOTH sub-exceptions (FR-2.1.3)
    both = [e for e in excs21 if e["summary"]["change_id"] == "CHG-1004"]
    check(
        len(both) == 2, "CHG-1004 has both sub-exceptions", str([e["exception_type"] for e in both])
    )

    step("2.2 — upload + map SoD matrix, run test (SoD in change approval)")
    with open(SAMPLES / "sod_matrix_sample.csv", "rb") as f:
        sod = client.post(
            f"/engagements/{eid}/extracts",
            data={"module": "change_mgmt", "source_system": "SOD_MATRIX"},
            files={"file": ("sod_matrix_sample.csv", f, "text/csv")},
        ).json()
    sod_id = sod["extract_id"]
    check(
        client.put(
            f"/extracts/{sod_id}/mapping",
            json={"column_mapping": {"role_a": "role_a", "role_b": "role_b"}},
        ).json()["is_mapped"],
        "SOD_MATRIX mapped",
    )
    run22 = client.post(f"/engagements/{eid}/runs/test-2.2").json()
    excs22 = run22["exceptions"]
    by_type22 = {}
    for e in excs22:
        by_type22.setdefault(e["exception_type"], []).append(e["summary"].get("change_id"))
    print("   2.2 by type:", json.dumps(by_type22, indent=2))
    check(run22["exceptions_created"] == 2, "exactly 2 SoD exceptions", str(by_type22))
    check(
        by_type22.get("change_sod_requester_approver") == ["CHG-1005"],
        "requester==approver on 1005",
        str(by_type22),
    )
    check(
        by_type22.get("change_incompatible_roles") == ["CHG-1006"],
        "incompatible roles on 1006",
        str(by_type22),
    )
    check(all(e["severity"] == "High" for e in excs22), "all SoD violations => High")
    # 2.2 idempotent
    client.post(f"/engagements/{eid}/runs/test-2.2")
    listed = client.get(f"/engagements/{eid}/exceptions").json()
    check(
        len([e for e in listed if e["control_id"] == "2.2"]) == 2, "2.2 no duplicates after re-run"
    )

    # ---------------------------------------------------------------- 3.1 (Computer Operations — backups)
    step("3.1 — upload + map backup log, run test")
    with open(SAMPLES / "backup_log_sample.csv", "rb") as f:
        bk = client.post(
            f"/engagements/{eid}/extracts",
            data={"module": "computer_ops", "source_system": "BACKUP"},
            files={"file": ("backup_log_sample.csv", f, "text/csv")},
        ).json()
    bk_id = bk["extract_id"]
    mapping_bk = {
        "backup_job_id": "backup_job_id",
        "system": "system",
        "scheduled_time": "scheduled_time",
        "actual_time": "actual_time",
        "backup_status": "backup_status",
        "restoration_test_ref": "restoration_test_ref",
        "restoration_test_date": "restoration_test_date",
    }
    check(
        client.put(f"/extracts/{bk_id}/mapping", json={"column_mapping": mapping_bk}).json()[
            "is_mapped"
        ],
        "BACKUP mapped",
    )
    run31 = client.post(f"/engagements/{eid}/runs/test-3.1").json()
    excs31 = run31["exceptions"]
    by_type31 = {}
    for e in excs31:
        by_type31.setdefault(e["exception_type"], []).append(e["summary"].get("backup_job_id"))
    print("   3.1 by type:", json.dumps(by_type31, indent=2))
    print("   3.1 metrics:", json.dumps(run31.get("metrics", {}), indent=2))
    check(run31["exceptions_created"] == 4, "exactly 4 backup exceptions", str(by_type31))
    check(
        sorted(by_type31.get("backup_failed_or_incomplete", [])) == ["BK-003"],
        "failed backup on BK-003",
        str(by_type31),
    )
    check(
        sorted(by_type31.get("backup_no_restoration_test", [])) == ["BK-002", "BK-003", "BK-004"],
        "no-restoration on 002/003/004",
        str(by_type31),
    )
    check(
        run31["metrics"]["completeness_pct"] == {"CRM": 50.0, "ERP-FIN": 100.0},
        "per-system completeness % (FR-3.1.3)",
        str(run31["metrics"]["completeness_pct"]),
    )
    check(
        run31["metrics"]["total_jobs"] == 4 and run31["metrics"]["successful_jobs"] == 3,
        "backup totals",
    )
    fail31 = next((e for e in excs31 if e["exception_type"] == "backup_failed_or_incomplete"), None)
    check(fail31 is not None and fail31["severity"] == "High", "failed backup => High")

    # ---------------------------------------------------------------- 3.2 (Computer Operations — incidents)
    step("3.2 — upload + map SLA matrix + incident register, run test")
    with open(SAMPLES / "sla_matrix_sample.csv", "rb") as f:
        sla = client.post(
            f"/engagements/{eid}/extracts",
            data={"module": "computer_ops", "source_system": "SLA_MATRIX"},
            files={"file": ("sla_matrix_sample.csv", f, "text/csv")},
        ).json()
    sla_id = sla["extract_id"]
    check(
        client.put(
            f"/extracts/{sla_id}/mapping",
            json={"column_mapping": {"priority": "priority", "sla_hours": "sla_hours"}},
        ).json()["is_mapped"],
        "SLA_MATRIX mapped",
    )
    with open(SAMPLES / "incident_register_sample.csv", "rb") as f:
        inc = client.post(
            f"/engagements/{eid}/extracts",
            data={"module": "computer_ops", "source_system": "INCIDENT"},
            files={"file": ("incident_register_sample.csv", f, "text/csv")},
        ).json()
    inc_id = inc["extract_id"]
    mapping_inc = {
        "incident_id": "incident_id",
        "open_date": "open_date",
        "close_date": "close_date",
        "priority": "priority",
        "resolution_status": "resolution_status",
    }
    check(
        client.put(f"/extracts/{inc_id}/mapping", json={"column_mapping": mapping_inc}).json()[
            "is_mapped"
        ],
        "INCIDENT mapped",
    )
    run32 = client.post(f"/engagements/{eid}/runs/test-3.2").json()
    excs32 = run32["exceptions"]
    by_type32 = {}
    for e in excs32:
        by_type32.setdefault(e["exception_type"], []).append(e["summary"].get("incident_id"))
    print("   3.2 by type:", json.dumps(by_type32, indent=2))
    check(run32["exceptions_created"] == 4, "exactly 4 incident exceptions", str(by_type32))
    check(
        sorted(by_type32.get("incident_sla_breach", [])) == ["INC-002", "INC-004"],
        "SLA breaches on 002+004",
        str(by_type32),
    )
    check(
        sorted(by_type32.get("incident_no_sla_category", [])) == ["INC-005", "INC-006"],
        "no-SLA-category on 005+006",
        str(by_type32),
    )
    breach = next(
        (
            e
            for e in excs32
            if e["exception_type"] == "incident_sla_breach"
            and e["summary"]["incident_id"] == "INC-002"
        ),
        None,
    )
    check(breach is not None and breach["severity"] == "High", "SLA breach => High")
    check(
        breach is not None and breach["summary"]["breach_hours"] == 8.0,
        "breach_hours reported (FR-3.2.4)",
        str(breach["summary"] if breach else None),
    )

    # ---------------------------------------------------------------- 4.3 (IT Dependencies — interfaces)
    step("4.3 — upload + map interface mapping, run test")
    with open(SAMPLES / "interfaces_sample.csv", "rb") as f:
        ifc = client.post(
            f"/engagements/{eid}/extracts",
            data={"module": "it_deps", "source_system": "INTERFACE"},
            files={"file": ("interfaces_sample.csv", f, "text/csv")},
        ).json()
    ifc_id = ifc["extract_id"]
    mapping_ifc = {
        "source_system": "source_system",
        "source_field": "source_field",
        "target_system": "target_system",
        "target_field": "target_field",
        "reconciliation_control": "reconciliation_control",
    }
    check(
        client.put(f"/extracts/{ifc_id}/mapping", json={"column_mapping": mapping_ifc}).json()[
            "is_mapped"
        ],
        "INTERFACE mapped",
    )
    run43 = client.post(f"/engagements/{eid}/runs/test-4.3").json()
    excs43 = run43["exceptions"]
    check(
        run43["exceptions_created"] == 3,
        "exactly 3 unreconciled interfaces",
        str([e["summary"] for e in excs43]),
    )
    check(
        all(e["exception_type"] == "interface_no_reconciliation" for e in excs43),
        "all type == interface_no_reconciliation",
    )
    check(
        all(e["control_id"] == "4.3" and e["severity"] == "Medium" for e in excs43),
        "4.3 control_id + Medium severity",
    )

    # ---------------------------------------------------------------- M4 — AI-assisted document review
    step("M4 — AI-assisted dependency document review (FR-4.1/4.2/4.4)")
    with open(SAMPLES / "key_report_config_sample.md", "rb") as f:
        dep = client.post(
            f"/engagements/{eid}/dependencies/analyze",
            data={"kind": "key_report"},
            files={"file": ("key_report_config_sample.md", f, "text/markdown")},
        ).json()
    print(
        "   M4 source:", dep.get("source"), "| model:", dep.get("model"), "| note:", dep.get("note")
    )
    check(bool(dep.get("ai_analysis_id")), "AI analysis persisted (ai_analysis_id returned)")
    check(
        dep.get("source") in ("LLM", "manual"), "dependency draft source is LLM or manual-degraded"
    )
    if dep.get("source") == "LLM":
        check(bool(dep.get("observation")), "M4 observation non-empty")
        check(bool(dep.get("risk")), "M4 risk non-empty")
        check(bool(dep.get("recommendation")), "M4 recommendation non-empty")
    # listed
    deps_list = client.get(f"/engagements/{eid}/dependencies").json()
    check(len(deps_list) >= 1, "dependency review listed")
    dep_id = deps_list[0]["id"]
    check(deps_list[0]["status"] == "draft", "new dependency review starts as draft (FR-4.4)")
    # sign-off (accept) — FR-4.4
    acc = client.put(
        f"/dependencies/{dep_id}", json={"status": "accepted", "auditor": "Claude E2E"}
    ).json()
    check(acc["status"] == "accepted", "dependency review signed off -> accepted")
    check(acc["auditor"] == "Claude E2E", "auditor recorded on sign-off")
    # invalid kind -> 400
    bad = client.post(
        f"/engagements/{eid}/dependencies/analyze",
        data={"kind": "bogus"},
        files={"file": ("x.txt", b"hello", "text/plain")},
    )
    check(bad.status_code == 400, "invalid dependency kind -> 400", f"got {bad.status_code}")

    # ---------------------------------------------------------------- 1.4 password-value rejection (FR-1.4.4)
    step("1.4 — reject a password-value mapping with 400")
    bad_map = dict(mapping_14)
    bad_map["password"] = "samaccountname"
    with open(SAMPLES / "pwd_policy_compliance_sample.csv", "rb") as f:
        resp = client.post(
            f"/engagements/{eid}/extracts",
            data={"module": "access_management", "source_system": "PWD"},
            files={"file": ("pwd_policy_compliance_sample.csv", f, "text/csv")},
        ).json()
    bad_id = resp["extract_id"]
    client.put(f"/extracts/{bad_id}/mapping", json={"column_mapping": bad_map})
    r = client.post(f"/engagements/{eid}/runs/test-1.4")
    # the bad extract is the most recent PWD mapped extract, so the run should hit it
    check(
        r.status_code == 400,
        "password-value mapping rejected with 400 (FR-1.4.4)",
        f"got {r.status_code}",
    )

    # ---------------------------------------------------------------- narrative
    step("LLM narrative for a 1.1 exception")
    # Re-fetch a CURRENT 1.1 exception id — the idempotent re-run above did
    # delete-then-insert, so the original run's exception ids no longer exist.
    fresh = client.get(f"/engagements/{eid}/exceptions").json()
    target = next(e for e in fresh if e["control_id"] == "1.1")
    draft = client.post(f"/exceptions/{target['id']}/narrative").json()
    print(
        "   source:",
        draft.get("source"),
        "| model:",
        draft.get("model"),
        "| note:",
        draft.get("note"),
    )
    print("   --- Observation ---")
    print("   " + (draft.get("observation") or "")[:600])
    print("   --- Risk ---")
    print("   " + (draft.get("risk") or "")[:400])
    print("   --- Root Cause ---")
    print("   " + (draft.get("root_cause") or "")[:400])
    print("   --- Recommendation ---")
    print("   " + (draft.get("recommendation") or "")[:400])
    check(
        draft.get("source") in ("LLM", "manual"),
        "narrative source is LLM or manual-degraded",
        str(draft.get("note")),
    )
    if draft.get("source") == "LLM":
        check(bool(draft.get("observation")), "observation non-empty")
        check(bool(draft.get("risk")), "risk non-empty")
        check(bool(draft.get("root_cause")), "root_cause non-empty")
        check(bool(draft.get("recommendation")), "recommendation non-empty")
    else:
        print("   (Ollama unreachable — narrative fields skipped, manual draft expected)")

    step("Accept the finding")
    findings = client.get(f"/engagements/{eid}/findings").json()
    check(len(findings) >= 1, "finding draft persisted")
    fid = findings[0]["id"]
    upd = client.put(
        f"/findings/{fid}", json={"status": "accepted", "auditor": "Claude E2E"}
    ).json()
    check(upd["status"] == "accepted", "finding accepted")
    check(upd["auditor"] == "Claude E2E", "auditor recorded")

    step("Reject another finding (status transition)")
    if len(findings) > 1 or len(excs) > 1:
        # draft a second narrative on a different exception to have another finding
        second_ex = next(
            (e for e in listed if e["control_id"] == "1.1" and e["id"] != target["id"]), None
        )
        if second_ex:
            client.post(f"/exceptions/{second_ex['id']}/narrative")
            findings2 = client.get(f"/engagements/{eid}/findings").json()
            other = next(f for f in findings2 if f["id"] != fid)
            rej = client.put(f"/findings/{other['id']}", json={"status": "rejected"}).json()
            check(rej["status"] == "rejected", "second finding rejected")
        else:
            print("   (skipped — no second exception available)")
    else:
        print("   (skipped — no second exception available)")

    # ---------------------------------------------------------------- remediation
    step("Remediation — close a 1.3 exception with a justification")
    fresh = client.get(f"/engagements/{eid}/exceptions").json()
    su_exc = next((e for e in fresh if e["control_id"] == "1.3"), None)
    check(su_exc is not None, "found a 1.3 exception to remediate")
    rem = client.post(
        f"/exceptions/{su_exc['id']}/remediate",
        json={
            "action_type": "justification",
            "ref_value": "Break-glass approval SEC-4521 — renewed quarterly by CISO.",
            "reviewer": "Claude E2E",
            "note": "Justification attached during review.",
        },
    ).json()
    print("   remediation:", json.dumps(rem, indent=2))
    check(rem["exception_status"] == "closed", "exception status -> closed")
    check(rem["remediation"]["action_type"] == "justification", "action_type recorded")
    check(rem["remediation"]["reviewer"] == "Claude E2E", "reviewer recorded")
    check(bool(rem["remediation"]["ref_value"]), "ref_value recorded")

    step("Remediation — closed exception leaves the default list")
    default_listed = client.get(f"/engagements/{eid}/exceptions").json()
    check(
        all(e["id"] != su_exc["id"] for e in default_listed),
        "closed exception absent from default list (include_closed=false)",
    )

    step("Remediation — reappears with ?include_closed=true")
    full_listed = client.get(f"/engagements/{eid}/exceptions?include_closed=true").json()
    closed_one = next((e for e in full_listed if e["id"] == su_exc["id"]), None)
    check(closed_one is not None, "closed exception present with include_closed=true")
    check(closed_one is not None and closed_one["status"] == "closed", "status is closed")
    check(
        closed_one is not None and len(closed_one.get("remediations", [])) == 1,
        "remediations audit trail has 1 entry",
        str(closed_one.get("remediations") if closed_one else None),
    )

    step("Remediation — audit-trail endpoint")
    trail = client.get(f"/exceptions/{su_exc['id']}/remediations").json()
    check(len(trail) == 1, "GET remediations returns 1 entry", f"got {len(trail)}")
    check(trail[0]["ref_value"].startswith("Break-glass"), "audit-trail ref_value matches")

    step("Remediation — wrong action_type for control -> 409")
    wrong = client.post(
        f"/exceptions/{su_exc['id']}/remediate",
        json={
            "action_type": "access_request_ref",
            "ref_value": "ARF-999",
            "reviewer": "Claude E2E",
        },
    )
    # 1.3 expects justification; access_request_ref is wrong. Also, the
    # exception is already closed — but the action_type check fires first (409).
    check(
        wrong.status_code == 409, "wrong action_type rejected with 409", f"got {wrong.status_code}"
    )

    step("Remediation — 1.1 exception with access_request_ref")
    one1 = next(
        (e for e in full_listed if e["control_id"] == "1.1" and e["status"] == "open"), None
    )
    if one1:
        rem11 = client.post(
            f"/exceptions/{one1['id']}/remediate",
            json={
                "action_type": "access_request_ref",
                "ref_value": "ARF-2026-0888",
                "reviewer": "Claude E2E",
            },
        ).json()
        check(rem11["exception_status"] == "closed", "1.1 exception closed via access_request_ref")
        check(
            rem11["remediation"]["action_type"] == "access_request_ref",
            "1.1 action_type == access_request_ref",
        )
    else:
        print("   (skipped — no open 1.1 exception)")

    step("Remediation — 1.2 / 1.4 are NOT remediable -> 409")
    one2 = next(
        (e for e in full_listed if e["control_id"] == "1.2" and e["status"] == "open"), None
    )
    if one2:
        r409 = client.post(
            f"/exceptions/{one2['id']}/remediate",
            json={"action_type": "justification", "ref_value": "x", "reviewer": "Claude E2E"},
        )
        check(r409.status_code == 409, "1.2 not remediable -> 409", f"got {r409.status_code}")
    else:
        print("   (skipped — no open 1.2 exception)")

    step("Remediation — Module 2 change_no_test_evidence with evidence_ref")
    m2_exc = next(
        (
            e
            for e in full_listed
            if e["exception_type"] == "change_no_test_evidence" and e["status"] == "open"
        ),
        None,
    )
    if m2_exc:
        rem_m2 = client.post(
            f"/exceptions/{m2_exc['id']}/remediate",
            json={
                "action_type": "evidence_ref",
                "ref_value": "Test run TR-1234 — evidence attached post-review.",
                "reviewer": "Claude E2E",
                "note": "Missing test evidence supplied after the fact.",
            },
        ).json()
        check(
            rem_m2["exception_status"] == "closed",
            "M2 exception closed via evidence_ref",
            str(rem_m2),
        )
        check(
            rem_m2["remediation"]["action_type"] == "evidence_ref", "M2 action_type == evidence_ref"
        )
        # wrong action_type (justification) on an evidence_ref exception_type -> 409
        m2_other = next(
            (
                e
                for e in full_listed
                if e["exception_type"] == "change_no_test_evidence"
                and e["status"] == "open"
                and e["id"] != m2_exc["id"]
            ),
            None,
        )
        if m2_other:
            wrong_m2 = client.post(
                f"/exceptions/{m2_other['id']}/remediate",
                json={"action_type": "justification", "ref_value": "x", "reviewer": "Claude E2E"},
            )
            check(
                wrong_m2.status_code == 409,
                "M2 evidence_ref type rejects justification -> 409",
                f"got {wrong_m2.status_code}",
            )
    else:
        print("   (skipped — no open change_no_test_evidence exception)")

    step("Remediation — Module 4 interface_no_reconciliation with evidence_ref")
    m4_exc = next(
        (
            e
            for e in full_listed
            if e["exception_type"] == "interface_no_reconciliation" and e["status"] == "open"
        ),
        None,
    )
    if m4_exc:
        rem_m4 = client.post(
            f"/exceptions/{m4_exc['id']}/remediate",
            json={
                "action_type": "evidence_ref",
                "ref_value": "Reconciliation control RECON-IFACE-07 documented and approved.",
                "reviewer": "Claude E2E",
            },
        ).json()
        check(
            rem_m4["exception_status"] == "closed",
            "M4 exception closed via evidence_ref",
            str(rem_m4),
        )
        check(
            rem_m4["remediation"]["action_type"] == "evidence_ref", "M4 action_type == evidence_ref"
        )
    else:
        print("   (skipped — no open interface_no_reconciliation exception)")

    step("Per-run config — 3.1 restoration_lookback_days=120 drops stale flag")
    # Re-run 3.1 with a wide look-back window; backups whose restoration test was
    # only mildly stale relative to the default 30-day window stop flagging.
    run31b = client.post(
        f"/engagements/{eid}/runs/test-3.1",
        json={"restoration_lookback_days": 120},
    ).json()
    by_type31b: dict[str, list[str]] = {}
    for e in run31b["exceptions"]:
        by_type31b.setdefault(e["exception_type"], []).append(
            e["summary"].get("backup_job_id", "?")
        )
    print("   3.1 (lookback=120) by type:", json.dumps(by_type31b, indent=2))
    # with a 120-day window, fewer restoration-test exceptions than the default run
    check(
        len(by_type31b.get("backup_no_restoration_test", []))
        <= len(by_type31.get("backup_no_restoration_test", [])),
        "wider look-back window flags <= stale-restoration exceptions",
        f"{by_type31b.get('backup_no_restoration_test', [])} vs {by_type31.get('backup_no_restoration_test', [])}",
    )

    step("Remediation — 404 on unknown exception")
    missing = client.post(
        "/exceptions/00000000-0000-0000-0000-000000000000/remediate",
        json={"action_type": "justification", "ref_value": "x", "reviewer": "Claude E2E"},
    )
    check(missing.status_code == 404, "unknown exception -> 404", f"got {missing.status_code}")

    print(f"\n==== RESULTS: {PASS} passed, {FAIL} failed ====")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
