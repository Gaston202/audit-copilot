// Test definitions for Module 1 (Access Management).
// Each test declares which (module, source_system) extracts it needs; the
// canonical schema for mapping is returned dynamically by the upload endpoint.

import type { ConfigField, ExceptionType, RemediationActionType, Severity } from "./types";

export interface ExtractRequirement {
  module: string;
  source_system: string;
  label: string;
  hint: string;
  /** Optional extracts are skipped (not flagged) when absent — e.g. the SoD
   * matrix on T-2.2 and the SLA matrix on T-3.2. Drives the Required/Optional
   * badge in the per-test info panel. */
  optional?: boolean;
}

/** The exception types a control can raise, with the severity the rule engine
 * assigns each (mirrors `rule_engine._severities_for`). Drives the per-test
 * info panel so an auditor sees, before running, exactly what this test flags. */
export interface TestExceptionType {
  type: ExceptionType;
  severity: Severity;
}

export interface TestDef {
  controlId:
    | "1.1"
    | "1.2"
    | "1.3"
    | "1.4"
    | "1.5"
    | "2.1"
    | "2.2"
    | "3.1"
    | "3.2"
    | "4.3";
  code: string; // short ledger code, e.g. "T-1.1"
  title: string;
  control: string;
  summary: string;
  extracts: ExtractRequirement[];
  /** Optional per-run config fields surfaced in the run form (FR-0.4 / per-test
   * config FRs). Absent ⇒ the control has no tunable thresholds. */
  configFields?: ConfigField[];
  /** Exception types this control can emit, with severity. Surfaced in the
   * per-test info panel. */
  exceptionTypes: TestExceptionType[];
  /** One-line description of the control's fail-safe behavior (what gets flagged
   * when an expected column is unmapped/absent). Surfaced in the info panel. */
  failSafe?: string;
}

export const TESTS: TestDef[] = [
  {
    controlId: "1.1",
    code: "T-1.1",
    title: "New accounts without an Access Request form",
    control: "Access provisioning",
    summary:
      "Accounts created within a 90-day look-back window that carry no documented Access Request form reference. Status (enabled/disabled) is treated as evidence, not a filter.",
    extracts: [
      {
        module: "access_management",
        source_system: "AD",
        label: "AD / System user extract",
        hint: "CSV or XLSX with account creation date and an optional Access Request form reference.",
      },
    ],
    exceptionTypes: [{ type: "no_access_request", severity: "Medium" }],
    failSafe:
      "An unmapped Access Request column flags every new account in the look-back window.",
  },
  {
    controlId: "1.2",
    code: "T-1.2",
    title: "Terminated employees with active accounts",
    control: "Access termination",
    summary:
      "Reconciliation of an HR termination extract against an AD user extract on a mapped identity key. Flags accounts still enabled after termination, logins after termination, and unmatched leavers.",
    extracts: [
      {
        module: "access_management",
        source_system: "AD",
        label: "AD / System user extract",
        hint: "CSV or XLSX with account identity, enabled flag and last logon date.",
      },
      {
        module: "access_management",
        source_system: "HR",
        label: "HR termination extract",
        hint: "CSV or XLSX with employee identity, termination date and employment status.",
      },
    ],
    exceptionTypes: [
      { type: "active_account", severity: "Medium" },
      { type: "login_after_termination", severity: "High" },
      { type: "unmatched", severity: "Low" },
    ],
    failSafe:
      "An unmapped identity key flags unmatched leavers; logins-after-termination are never suppressed.",
  },
  {
    controlId: "1.3",
    code: "T-1.3",
    title: "Super Users without business justification",
    control: "Privileged access",
    summary:
      "Privileged-account holders (members of a configurable privileged-role set, or an explicit user-id override list) without a documented business justification. Fail-safe: a missing justification column flags every privileged row.",
    extracts: [
      {
        module: "access_management",
        source_system: "AD_PRIV",
        label: "AD privileged groups extract",
        hint: "CSV or XLSX with account identity, privileged role/group and an optional business justification.",
      },
    ],
    exceptionTypes: [{ type: "super_user_no_justification", severity: "High" }],
    failSafe: "An unmapped justification column flags every privileged account.",
  },
  {
    controlId: "1.4",
    code: "T-1.4",
    title: "Passwords not meeting policy",
    control: "Password policy",
    summary:
      "Per-account password metadata checked against a configurable policy (min length, complexity, max age, reuse history). Actual password values are never processed. Missing optional metadata is skipped, not flagged.",
    extracts: [
      {
        module: "access_management",
        source_system: "PWD",
        label: "Password policy metadata extract",
        hint: "CSV or XLSX with account identity, pwd_last_set date, optional length and complexity flags. MUST NOT contain password values.",
      },
    ],
    exceptionTypes: [{ type: "password_policy_noncompliance", severity: "Medium" }],
    failSafe:
      "Missing optional metadata is skipped, not flagged. Password VALUES are never processed.",
  },
  {
    controlId: "1.5",
    code: "T-1.5",
    title: "Access rights outside the role matrix",
    control: "Role-matrix legitimacy",
    summary:
      "User-to-access-right assignments checked against the auditor's role matrix. Flags rights not present in the matrix (High), and in-matrix rights without a documented justification (Medium).",
    extracts: [
      {
        module: "access_management",
        source_system: "UAR",
        label: "User access rights extract",
        hint: "CSV or XLSX with account identity, access right, assignment date and an optional justification.",
      },
      {
        module: "access_management",
        source_system: "ROLE_MATRIX",
        label: "Role matrix (auditor reference)",
        hint: "CSV or XLSX mapping each role to its authorized access rights.",
      },
    ],
    exceptionTypes: [
      { type: "access_outside_role_matrix", severity: "High" },
      { type: "access_without_justification", severity: "Medium" },
    ],
    failSafe: "An unmapped justification column flags every in-matrix assignment.",
  },
  {
    controlId: "2.1",
    code: "T-2.1",
    title: "Changes missing test evidence or approval",
    control: "Change deployment evidence",
    summary:
      "Each production change must carry documented test evidence and an approver signature. Emits separate exceptions for missing test evidence (Medium) and missing approval (High); a change failing both is double-counted (FR-2.1.3). Fail-safe: an unmapped evidence/approver column flags every change.",
    extracts: [
      {
        module: "change_mgmt",
        source_system: "CHG",
        label: "Change log extract",
        hint: "CSV or XLSX with change id, requester, approver, approval date, test evidence reference and change date.",
      },
    ],
    exceptionTypes: [
      { type: "change_no_test_evidence", severity: "Medium" },
      { type: "change_no_approval", severity: "High" },
    ],
    failSafe:
      "An unmapped evidence or approver column flags every change on that dimension.",
  },
  {
    controlId: "2.2",
    code: "T-2.2",
    title: "Segregation of duties in change approval",
    control: "SoD in change approval",
    summary:
      "Flags changes where the requester is also the approver (High), and changes where the requester's and approver's roles are an incompatible pair per the SoD matrix (High). Role-matrix matching is optional — skipped, not flagged, when role columns are not mapped.",
    extracts: [
      {
        module: "change_mgmt",
        source_system: "CHG",
        label: "Change log extract",
        hint: "Same change log as 2.1, ideally with requester_role / approver_role columns for matrix matching.",
      },
      {
        module: "change_mgmt",
        source_system: "SOD_MATRIX",
        label: "SoD matrix (optional)",
        hint: "CSV with role_a, role_b — pairs of roles that must never approve each other's changes. Optional; omit to test only requester==approver.",
        optional: true,
      },
    ],
    exceptionTypes: [
      { type: "change_sod_requester_approver", severity: "High" },
      { type: "change_incompatible_roles", severity: "High" },
    ],
    failSafe:
      "Role-matrix matching is skipped (not flagged) when role columns are not mapped.",
    configFields: [
      {
        key: "incompatible_roles",
        label: "Extra incompatible role pairs",
        kind: "rolePairs",
        default: [],
        hint: "Additional (requester, approver) role pairs to flag beyond requester==approver and any uploaded SoD matrix.",
      },
    ],
  },
  {
    controlId: "3.1",
    code: "T-3.1",
    title: "Backup completeness & restoration-test evidence",
    control: "Backup integrity",
    summary:
      "Flags failed or incomplete backups (High) and backups lacking recent restoration-test evidence (Medium — stale beyond a configurable look-back window). Reports per-system completeness as a percentage of successful jobs (FR-3.1.3).",
    extracts: [
      {
        module: "computer_ops",
        source_system: "BACKUP",
        label: "Backup log extract",
        hint: "CSV or XLSX with backup job id, system, scheduled/actual time, backup status and restoration-test reference + date.",
      },
    ],
    exceptionTypes: [
      { type: "backup_failed_or_incomplete", severity: "High" },
      { type: "backup_no_restoration_test", severity: "Medium" },
    ],
    failSafe:
      "An unmapped restoration-reference column flags every backup as untested.",
    configFields: [
      {
        key: "restoration_lookback_days",
        label: "Restoration look-back (days)",
        kind: "number",
        default: 30,
        hint: "A restoration test older than this many days flags as stale (default 30).",
      },
    ],
  },
  {
    controlId: "3.2",
    code: "T-3.2",
    title: "Incident SLA tracking & resolution breaches",
    control: "Incident management",
    summary:
      "Flags incidents with no SLA category (empty or unconfigured priority — Medium) and incidents whose resolution time exceeds the SLA threshold for their priority (High, with breach hours). The SLA matrix is optional and overrides the default thresholds when present.",
    extracts: [
      {
        module: "computer_ops",
        source_system: "INCIDENT",
        label: "Incident register extract",
        hint: "CSV or XLSX with incident id, open/close date, priority and resolution status.",
      },
      {
        module: "computer_ops",
        source_system: "SLA_MATRIX",
        label: "SLA matrix (optional)",
        hint: "CSV with priority, sla_hours — overrides the default P1=4h / P2=24h / P3=72h thresholds. Optional.",
        optional: true,
      },
    ],
    exceptionTypes: [
      { type: "incident_no_sla_category", severity: "Medium" },
      { type: "incident_sla_breach", severity: "High" },
    ],
    failSafe:
      "An unmapped or unconfigured priority flags as no-SLA-category, then skips the breach check.",
    configFields: [
      {
        key: "sla_thresholds",
        label: "SLA thresholds (hours by priority)",
        kind: "slaMap",
        default: { P1: 4, P2: 24, P3: 72 },
        hint: "Per-priority SLA hours. An uploaded SLA matrix overrides these per-priority values.",
      },
    ],
  },
  {
    controlId: "4.3",
    code: "T-4.3",
    title: "Interfaces with no reconciliation control",
    control: "Interface reconciliation",
    summary:
      "Flags interface mappings between source and target systems that do not carry a documented reconciliation control (Y/N). Fail-safe: an unmapped reconciliation column flags every interface, since an unreconciled interface is exactly the control gap.",
    extracts: [
      {
        module: "it_deps",
        source_system: "INTERFACE",
        label: "Interface mapping extract",
        hint: "CSV or XLSX with source system/field, target system/field and a reconciliation-control flag (Y/N).",
      },
    ],
    exceptionTypes: [{ type: "interface_no_reconciliation", severity: "Medium" }],
    failSafe: "An unmapped reconciliation column flags every interface.",
  },
];

// Per-module visual identity: an icon name (lucide) and an accent CSS var.
// `accent` is the RGB-triple token defined in globals.css (e.g. "--mod-access").
// Applied to the sidebar module headers, the run-page header and the overview.
export interface ModuleIdentity {
  icon: "KeyRound" | "GitPullRequestArrow" | "DatabaseBackup" | "Network";
  accent: string; // CSS var name, e.g. "--mod-access"
}

export const MODULE_IDENTITY: Record<string, ModuleIdentity> = {
  access_management: { icon: "KeyRound", accent: "--mod-access" },
  change_mgmt: { icon: "GitPullRequestArrow", accent: "--mod-change" },
  computer_ops: { icon: "DatabaseBackup", accent: "--mod-ops" },
  it_deps: { icon: "Network", accent: "--mod-deps" },
};

export const MODULES = [
  {
    id: "access_management",
    label: "Gestion des Accès",
    sub: "Access Management",
    available: true,
  },
  { id: "change_mgmt", label: "Gestion des Changements", sub: "Change Management", available: true },
  { id: "computer_ops", label: "Computer Operations", sub: "Operations", available: true },
  { id: "it_deps", label: "IT Dependencies", sub: "AI-assisted · bonus", available: true },
] as const;

// Map a backend control_id to its run endpoint path.
export function runEndpoint(controlId: string): string {
  return `/engagements/{engagement_id}/runs/test-${controlId}`;
}

/** Resolve the module id that owns a control (from its first extract). */
export function moduleForControl(controlId: string): string | undefined {
  const t = TESTS.find((x) => x.controlId === controlId);
  return t?.extracts[0]?.module;
}

/** Resolve the visual identity (icon + accent) for a control's module. */
export function moduleIdentityForControl(controlId: string): ModuleIdentity | undefined {
  const m = moduleForControl(controlId);
  return m ? MODULE_IDENTITY[m] : undefined;
}

// Human label for an exception_type code.
export const EXCEPTION_LABELS: Record<string, string> = {
  active_account: "Active account after termination",
  login_after_termination: "Login after termination",
  unmatched: "Leaver with no system account",
  no_access_request: "New account · no Access Request form",
  super_user_no_justification: "Super User · no business justification",
  password_policy_noncompliance: "Password not meeting policy",
  access_outside_role_matrix: "Access right outside role matrix",
  access_without_justification: "In-matrix access · no justification",
  // Module 2 — Change Management
  change_no_test_evidence: "Change · no test evidence",
  change_no_approval: "Change · no approval",
  change_sod_requester_approver: "Change · requester == approver (SoD)",
  change_incompatible_roles: "Change · incompatible roles (SoD)",
  // Module 3 — Computer Operations
  backup_failed_or_incomplete: "Backup failed or incomplete",
  backup_no_restoration_test: "Backup · no restoration test",
  incident_no_sla_category: "Incident · no SLA category",
  incident_sla_breach: "Incident · SLA breach",
  // Module 4 — IT Dependencies
  interface_no_reconciliation: "Interface · no reconciliation control",
};

// Short ledger code for an exception_type.
export const EXCEPTION_CODES: Record<string, string> = {
  active_account: "ACTIVE_ACCT",
  login_after_termination: "LOGIN_POST_TERM",
  unmatched: "UNMATCHED",
  no_access_request: "NO_ARF",
  super_user_no_justification: "SU_NO_JUST",
  password_policy_noncompliance: "PWD_POLICY",
  access_outside_role_matrix: "ACCESS_OOB",
  access_without_justification: "ACCESS_NO_JUST",
  // Module 2 — Change Management
  change_no_test_evidence: "CHG_NO_TEST",
  change_no_approval: "CHG_NO_APPROVAL",
  change_sod_requester_approver: "CHG_SOD_SELF",
  change_incompatible_roles: "CHG_SOD_ROLES",
  // Module 3 — Computer Operations
  backup_failed_or_incomplete: "BK_FAIL",
  backup_no_restoration_test: "BK_NO_RESTORE",
  incident_no_sla_category: "INC_NO_SLA",
  incident_sla_breach: "INC_SLA_BREACH",
  // Module 4 — IT Dependencies
  interface_no_reconciliation: "IFACE_NO_RECON",
};

// Which exception types are remediable, and with which action type. Keyed by
// exception_type (not control_id) so two exception types sharing a control can
// take different remediation actions (e.g. 3.1's restoration test vs backup
// failure). Mirrors backend `remediations.py::_REMEDIABLE`.
export const REMEDIABLE_EXCEPTION_TYPES: Record<
  string,
  RemediationActionType
> = {
  // Module 1 — Access Management
  no_access_request: "access_request_ref",
  super_user_no_justification: "justification",
  access_outside_role_matrix: "justification",
  access_without_justification: "justification",
  // Module 2 — Change Management
  change_no_test_evidence: "evidence_ref",
  change_no_approval: "evidence_ref",
  change_sod_requester_approver: "justification",
  change_incompatible_roles: "justification",
  // Module 3 — Computer Operations
  backup_no_restoration_test: "evidence_ref",
  backup_failed_or_incomplete: "justification",
  incident_no_sla_category: "justification",
  incident_sla_breach: "justification",
  // Module 4 — IT Dependencies
  interface_no_reconciliation: "evidence_ref",
};