"""Offline smoke check for Modules 2–4 — runs the rule engine DIRECTLY over the
shipped sample CSVs (no API, no database, no Ollama required) and asserts the
same expected exception counts/types/severities the live `e2e_workflow.py`
asserts over HTTP. The M4 AI-assisted dependency-review step calls the local
Ollama model; if Ollama is unreachable it SKIPs gracefully (the generator
degrades to a `manual` draft — SRS NFR-R3) so the script still exits 0.

This is a fast, dependency-free "did the new modules ship correctly?" verdict.
For the full engagement lifecycle (upload → map → run → persist → narrative →
remediate) against the running API, use `scripts/e2e_workflow.py` instead.

Run:  PYTHONPATH=. .venv/Scripts/python.exe scripts/smoke_m2_m4.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from app.config import settings
from app.services.narrative import get_narrative_generator
from app.services.redaction import Redactor
from app.services.rule_engine import (
    Test22Config,
    Test31Config,
    Test32Config,
    run_test_2_1,
    run_test_2_2,
    run_test_3_1,
    run_test_3_2,
    run_test_4_3,
)

SAMPLES = Path(__file__).resolve().parent.parent / "sample_data"

PASS, FAIL, SKIP = 0, 0, 0


def check(cond: bool, label: str, detail: object = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {label}")
    else:
        FAIL += 1
        print(f"  FAIL  {label}  {detail}")


def _load(name: str) -> pd.DataFrame:
    """Load a sample CSV as raw strings (mirrors the ingestion layer)."""
    return pd.read_csv(SAMPLES / name, dtype=str).fillna("")


def _by_type(rows, id_key: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for r in rows:
        out.setdefault(r.exception_type, []).append(r.summary.get(id_key, "?"))
    return {k: sorted(v) for k, v in out.items()}


def main() -> int:
    # ── Module 2 — Change Management ────────────────────────────────────────
    print("\n[Module 2] Change Management")

    chg_df = _load("change_log_sample.csv")
    chg_map = {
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

    # 2.1 — changes missing test evidence / approval
    print(" 2.1 — changes missing test evidence / approval")
    r21 = run_test_2_1(chg_df, chg_map, source_system="CHG")
    bt21 = _by_type(r21, "change_id")
    print("   by type:", bt21)
    check(len(r21) == 4, "2.1: exactly 4 exceptions (FR-2.1.3: 1004 double-counted)", bt21)
    check(
        bt21.get("change_no_test_evidence") == ["CHG-1002", "CHG-1004"],
        "2.1: no-test-evidence on 1002+1004",
        bt21,
    )
    check(
        bt21.get("change_no_approval") == ["CHG-1003", "CHG-1004"],
        "2.1: no-approval on 1003+1004",
        bt21,
    )
    check(all(e.control_id == "2.1" for e in r21), "2.1: all control_id == 2.1")
    no_app = next((e for e in r21 if e.exception_type == "change_no_approval"), None)
    no_evi = next((e for e in r21 if e.exception_type == "change_no_test_evidence"), None)
    check(no_app is not None and no_app.severity == "High", "2.1: no-approval => High")
    check(no_evi is not None and no_evi.severity == "Medium", "2.1: no-test-evidence => Medium")
    check(
        len([e for e in r21 if e.summary["change_id"] == "CHG-1004"]) == 2,
        "2.1: CHG-1004 has both sub-exceptions",
    )

    # 2.2 — SoD in change approval (with the SoD matrix)
    print(" 2.2 — segregation of duties in change approval")
    sod_df = _load("sod_matrix_sample.csv")
    sod_map = {"role_a": "role_a", "role_b": "role_b"}
    r22 = run_test_2_2(
        chg_df,
        chg_map,
        config=Test22Config(),
        sod_df=sod_df,
        sod_mapping=sod_map,
        chg_source_system="CHG",
        sod_source_system="SOD_MATRIX",
    )
    bt22 = _by_type(r22, "change_id")
    print("   by type:", bt22)
    check(len(r22) == 2, "2.2: exactly 2 SoD exceptions", bt22)
    check(
        bt22.get("change_sod_requester_approver") == ["CHG-1005"],
        "2.2: requester==approver on 1005",
        bt22,
    )
    check(
        bt22.get("change_incompatible_roles") == ["CHG-1006"],
        "2.2: incompatible roles on 1006",
        bt22,
    )
    check(
        all(e.control_id == "2.2" and e.severity == "High" for e in r22),
        "2.2: all High + control_id 2.2",
    )

    # ── Module 3 — Computer Operations ─────────────────────────────────────
    print("\n[Module 3] Computer Operations")

    # 3.1 — backup completeness + restoration evidence
    print(" 3.1 — backup completeness & restoration-test evidence")
    bk_df = _load("backup_log_sample.csv")
    bk_map = {
        "backup_job_id": "backup_job_id",
        "system": "system",
        "scheduled_time": "scheduled_time",
        "actual_time": "actual_time",
        "backup_status": "backup_status",
        "restoration_test_ref": "restoration_test_ref",
        "restoration_test_date": "restoration_test_date",
    }
    r31, m31 = run_test_3_1(bk_df, bk_map, config=Test31Config(), source_system="BACKUP")
    bt31 = _by_type(r31, "backup_job_id")
    print("   by type:", bt31)
    print("   metrics:", m31)
    check(len(r31) == 4, "3.1: exactly 4 backup exceptions", bt31)
    check(
        bt31.get("backup_failed_or_incomplete") == ["BK-003"], "3.1: failed backup on BK-003", bt31
    )
    check(
        bt31.get("backup_no_restoration_test") == ["BK-002", "BK-003", "BK-004"],
        "3.1: no-restoration on 002/003/004",
        bt31,
    )
    check(
        m31["completeness_pct"] == {"CRM": 50.0, "ERP-FIN": 100.0},
        "3.1: per-system completeness % (FR-3.1.3)",
        m31["completeness_pct"],
    )
    check(
        m31["total_jobs"] == 4 and m31["successful_jobs"] == 3,
        "3.1: backup totals",
        (m31["total_jobs"], m31["successful_jobs"]),
    )
    fail31 = next((e for e in r31 if e.exception_type == "backup_failed_or_incomplete"), None)
    check(fail31 is not None and fail31.severity == "High", "3.1: failed backup => High")
    check(all(e.control_id == "3.1" for e in r31), "3.1: all control_id == 3.1")

    # 3.2 — incident SLA tracking & breaches (with the SLA matrix)
    print(" 3.2 — incident SLA tracking & resolution breaches")
    sla_df = _load("sla_matrix_sample.csv")
    sla_map = {"priority": "priority", "sla_hours": "sla_hours"}
    inc_df = _load("incident_register_sample.csv")
    inc_map = {
        "incident_id": "incident_id",
        "open_date": "open_date",
        "close_date": "close_date",
        "priority": "priority",
        "resolution_status": "resolution_status",
    }
    r32 = run_test_3_2(
        inc_df,
        inc_map,
        config=Test32Config(),
        sla_df=sla_df,
        sla_mapping=sla_map,
        inc_source_system="INCIDENT",
        sla_source_system="SLA_MATRIX",
    )
    bt32 = _by_type(r32, "incident_id")
    print("   by type:", bt32)
    check(len(r32) == 4, "3.2: exactly 4 incident exceptions", bt32)
    check(
        bt32.get("incident_sla_breach") == ["INC-002", "INC-004"],
        "3.2: SLA breaches on 002+004",
        bt32,
    )
    check(
        bt32.get("incident_no_sla_category") == ["INC-005", "INC-006"],
        "3.2: no-SLA-category on 005+006",
        bt32,
    )
    breach = next(
        (
            e
            for e in r32
            if e.exception_type == "incident_sla_breach" and e.summary["incident_id"] == "INC-002"
        ),
        None,
    )
    check(breach is not None and breach.severity == "High", "3.2: SLA breach => High")
    check(
        breach is not None and breach.summary.get("breach_hours") == 8.0,
        "3.2: breach_hours reported (FR-3.2.4)",
        breach.summary if breach else None,
    )
    check(all(e.control_id == "3.2" for e in r32), "3.2: all control_id == 3.2")

    # ── Module 4 — IT Dependencies ───────────────────────────────────────────
    print("\n[Module 4] IT Dependencies")

    # 4.3 — interfaces with no reconciliation control
    print(" 4.3 — interfaces with no reconciliation control")
    ifc_df = _load("interfaces_sample.csv")
    ifc_map = {
        "source_system": "source_system",
        "source_field": "source_field",
        "target_system": "target_system",
        "target_field": "target_field",
        "reconciliation_control": "reconciliation_control",
    }
    r43 = run_test_4_3(ifc_df, ifc_map, source_system="INTERFACE")
    print("   exceptions:", [e.summary for e in r43])
    check(len(r43) == 3, "4.3: exactly 3 unreconciled interfaces", len(r43))
    check(
        all(e.exception_type == "interface_no_reconciliation" for e in r43),
        "4.3: all type == interface_no_reconciliation",
    )
    check(
        all(e.control_id == "4.3" and e.severity == "Medium" for e in r43),
        "4.3: control_id 4.3 + Medium",
    )

    # M4 — AI-assisted dependency document review (FR-4.1/4.2/4.4). Ollama optional.
    print(" M4 — AI-assisted dependency document review (Ollama optional)")
    global SKIP
    doc_path = SAMPLES / "key_report_config_sample.md"
    if not doc_path.exists():
        print("   SKIP  key_report_config_sample.md not found")
        SKIP += 1
    else:
        document_text = doc_path.read_text(encoding="utf-8", errors="replace")
        redactor = Redactor(enabled=settings.redact_pii)
        gen = get_narrative_generator()
        draft, record = gen.generate_dependency_analysis(document_text, "key_report", redactor)
        print(
            f"   source={draft.source} | model={draft.model} | success={record.success} | note={draft.note}"
        )
        check(
            draft.source in ("LLM", "manual"),
            "M4: dependency draft source is LLM or manual-degraded",
            draft.source,
        )
        if draft.source == "LLM":
            check(bool(draft.observation), "M4: observation non-empty")
            check(bool(draft.risk), "M4: risk non-empty")
            check(bool(draft.recommendation), "M4: recommendation non-empty")
        else:
            # Graceful degradation — Ollama unreachable. Not a failure.
            SKIP += 1
            print("   SKIP  Ollama unreachable — manual degradation (NFR-R3) is acceptable")

    print(f"\n==== M2–M4 SMOKE: {PASS} passed, {FAIL} failed, {SKIP} skipped ====")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
