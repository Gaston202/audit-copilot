export const SUMMARY_LABELS: Record<string, string> = {
  employee_id: "Employee ID",
  name: "Name",
  full_name: "Name",
  display_name: "Display name",
  account_name: "Account",
  termination_date: "Terminated",
  created_date: "Created",
  last_logon: "Last logon",
  days_since_termination: "Days since term.",
  days_since_creation: "Days since creation",
  ad_enabled: "AD enabled",
  enabled: "Enabled",
  has_access_request: "Access request",
  access_request_ref: "ARF ref",
  // Module 1 — controls 1.3 / 1.4 / 1.5
  privileged_role: "Privileged role",
  has_justification: "Justification",
  justification: "Justification",
  pwd_last_set: "Password last set",
  days_since_pwd_set: "Days since pwd set",
  failed_dimensions: "Failed dimensions",
  pwd_length: "Password length",
  has_upper: "Upper-case",
  has_lower: "Lower-case",
  has_digit: "Digit",
  has_special: "Special char",
  pwd_history_count: "Reuse history",
  access_right: "Access right",
  assignment_date: "Assigned",
  in_role_matrix: "In role matrix",
  // Module 2 — Change Management (controls 2.1 / 2.2)
  change_id: "Change ID",
  description: "Description",
  requester: "Requester",
  approver: "Approver",
  approval_date: "Approved",
  change_date: "Change date",
  has_test_evidence: "Test evidence",
  has_approval: "Approval",
  requester_role: "Requester role",
  approver_role: "Approver role",
  violation: "SoD violation",
  // Module 3 — Computer Operations (controls 3.1 / 3.2)
  backup_job_id: "Backup job",
  system: "System",
  backup_status: "Backup status",
  scheduled_time: "Scheduled",
  actual_time: "Actual",
  has_restoration_test: "Restoration test",
  restoration_test_date: "Restoration tested",
  restoration_stale: "Restoration stale",
  completeness_pct: "Completeness",
  incident_id: "Incident ID",
  priority: "Priority",
  open_date: "Opened",
  close_date: "Closed",
  resolution_status: "Resolution",
  sla_hours: "SLA (h)",
  resolution_hours: "Resolution (h)",
  breach_hours: "Breach (h)",
  // Module 4 — IT Dependencies (control 4.3)
  source_system: "Source system",
  source_field: "Source field",
  target_system: "Target system",
  target_field: "Target field",
  has_reconciliation_control: "Reconciliation control",
};

export const SUMMARY_ORDER = [
  "employee_id",
  "name",
  "full_name",
  "display_name",
  "account_name",
  "privileged_role",
  "access_right",
  "assignment_date",
  "change_id",
  "description",
  "requester",
  "approver",
  "requester_role",
  "approver_role",
  "violation",
  "backup_job_id",
  "system",
  "backup_status",
  "incident_id",
  "priority",
  "source_system",
  "source_field",
  "target_system",
  "target_field",
  "termination_date",
  "created_date",
  "approval_date",
  "change_date",
  "open_date",
  "close_date",
  "scheduled_time",
  "actual_time",
  "pwd_last_set",
  "last_logon",
  "restoration_test_date",
  "resolution_status",
  "sla_hours",
  "resolution_hours",
  "breach_hours",
  "days_since_termination",
  "days_since_creation",
  "days_since_pwd_set",
  "failed_dimensions",
  "pwd_length",
  "has_upper",
  "has_lower",
  "has_digit",
  "has_special",
  "pwd_history_count",
  "in_role_matrix",
  "has_access_request",
  "has_test_evidence",
  "has_approval",
  "has_restoration_test",
  "has_reconciliation_control",
  "has_justification",
  "justification",
  "access_request_ref",
  "ad_enabled",
  "enabled",
];

export function renderValue(key: string, value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (Array.isArray(value)) {
    return value.length ? value.join(", ") : "—";
  }
  if (typeof value === "boolean") {
    if (key === "has_access_request") return value ? "present" : "missing";
    if (key === "has_justification") return value ? "documented" : "missing";
    if (key === "in_role_matrix") return value ? "in matrix" : "out of matrix";
    if (key === "enabled" || key === "ad_enabled") return value ? "enabled" : "disabled";
    if (key === "has_test_evidence") return value ? "present" : "missing";
    if (key === "has_approval") return value ? "signed" : "missing";
    if (key === "has_restoration_test") return value ? "tested" : "not tested";
    if (key === "has_reconciliation_control") return value ? "in place" : "none";
    if (key === "restoration_stale") return value ? "stale" : "fresh";
    if (key.startsWith("has_")) return value ? "yes" : "no";
    return value ? "true" : "false";
  }
  return String(value);
}