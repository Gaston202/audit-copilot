// Types mirroring the FastAPI backend schemas (backend/app/schemas.py + models.py).

export type Severity = "Low" | "Medium" | "High";

export type ExceptionType =
  | "active_account"
  | "login_after_termination"
  | "unmatched"
  | "no_access_request"
  // Module 1 — controls 1.3 / 1.4 / 1.5
  | "super_user_no_justification"
  | "password_policy_noncompliance"
  | "access_outside_role_matrix"
  | "access_without_justification"
  // Module 2 — Change Management (controls 2.1 / 2.2)
  | "change_no_test_evidence"
  | "change_no_approval"
  | "change_sod_requester_approver"
  | "change_incompatible_roles"
  // Module 3 — Computer Operations (controls 3.1 / 3.2)
  | "backup_failed_or_incomplete"
  | "backup_no_restoration_test"
  | "incident_no_sla_category"
  | "incident_sla_breach"
  // Module 4 — IT Dependencies (control 4.3)
  | "interface_no_reconciliation";

export type ExceptionStatus = "open" | "accepted" | "rejected" | "closed";
export type FindingStatus = "draft" | "accepted" | "rejected";
export type FindingSource = "LLM" | "manual";

// Module 4 — IT Dependencies (AI-assisted document review, controls 4.1 / 4.2)
export type DependencyKind = "key_report" | "calcul_auto";
export type AiAnalysisStatus = "draft" | "accepted" | "rejected";

export type RemediationActionType = "access_request_ref" | "justification" | "evidence_ref";

// ---- Authentication (P1 #5 — local JWT) ----

export type Role = "auditor" | "reviewer" | "admin";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: Role;
}

export interface RemediationAction {
  id: string;
  exception_id: string;
  action_type: RemediationActionType;
  ref_value: string;
  reviewer: string;
  note: string | null;
  created_at: string;
}

export interface RemediationResponse {
  remediation: RemediationAction;
  exception_status: ExceptionStatus;
}

export interface Engagement {
  id: string;
  client_label: string;
  period: string | null;
  auditor: string | null;
  /** Per-control saved run-config overrides (FR-0.4). Map of control_id -> the
   * config body the run endpoint accepts (e.g. {restoration_lookback_days: 14}). */
  run_configs: Record<string, Record<string, unknown>>;
  created_at: string;
  updated_at: string;
}

export interface Extract {
  id: string;
  engagement_id: string;
  module: string;
  source_system: string;
  filename: string;
  file_hash: string;
  row_count: number;
  column_mapping: Record<string, string> | null;
  is_mapped: boolean;
  uploaded_at: string;
}

export interface ExtractPreview {
  extract_id: string;
  filename: string;
  file_hash: string;
  row_count: number;
  detected_columns: string[];
  preview_rows: Record<string, unknown>[];
  canonical_schema: Record<string, string>; // canonical_name -> description
}

export interface EvidenceRef {
  source_system: string;
  row_index: number;
}

export interface ExceptionRow {
  id: string;
  engagement_id: string;
  control_id: string;
  rule_id: string;
  exception_type: ExceptionType;
  severity: Severity;
  status: ExceptionStatus;
  evidence_rows: Record<string, Record<string, unknown>>;
  evidence_refs: EvidenceRef[];
  summary: Record<string, unknown>;
  created_at: string;
  remediations?: RemediationAction[];
}

export interface RunResult {
  engagement_id: string;
  control_id: string;
  exceptions_created: number;
  exceptions: ExceptionRow[];
  /** Optional deterministic metrics surfaced by a control — e.g. Test 3.1
   * per-system backup completeness percentage (FR-3.1.3). Empty otherwise. */
  metrics?: Record<string, unknown>;
}

// ---- Per-run config overrides (FR-0.4 / per-test config FRs) ----
// Optional JSON body accepted by the run endpoints of tests that have tunable
// thresholds. Omitted fields keep the backend defaults.

/** JSON body sent to a run endpoint when the auditor tunes a control. */
export type RunConfig =
  | { restoration_lookback_days: number } // Test 3.1
  | { sla_thresholds: Record<string, number> } // Test 3.2
  | { incompatible_roles: string[][] }; // Test 2.2

export type ConfigFieldKind = "number" | "rolePairs" | "slaMap";

/** UI descriptor for one configurable field on a control's run form. */
export interface ConfigField {
  /** JSON body key the value is sent under. */
  key: string;
  label: string;
  kind: ConfigFieldKind;
  /** Default value shown in the form (matches the backend dataclass default). */
  default: number | string[][] | Record<string, number>;
  hint?: string;
}

export interface Finding {
  id: string;
  exception_id: string;
  observation: string;
  risk: string;
  root_cause: string;
  recommendation: string;
  source: FindingSource;
  model: string | null;
  status: FindingStatus;
  auditor: string | null;
  created_at: string;
  updated_at: string;
}

export interface FindingDraft {
  observation: string;
  risk: string;
  root_cause: string;
  recommendation: string;
  source: FindingSource;
  model: string | null;
  note: string | null;
}

export interface Health {
  status: string;
  database: string;
  ollama_base_url: string;
  ollama_model: string;
  /** Whether the configured Ollama provider answered a reachability probe
   * (NFR-R3). False => narratives fall back to blank manual drafts. */
  model_reachable: boolean;
  /** "local" (keyless Ollama runtime) or "ollama-cloud" (hosted). */
  model_provider: string;
}

// ---- Module 4 — IT Dependencies (AI-assisted document review) ----

/** Inline draft returned by the analyze endpoint (also persisted as AiAnalysis). */
export interface DependencyDraft {
  observation: string;
  risk: string;
  root_cause: string;
  recommendation: string;
  source: FindingSource;
  model: string | null;
  note: string | null;
  ai_analysis_id: string | null;
}

/** Patch for editing / signing off a dependency review (FR-4.4). */
export interface AiAnalysisUpdate {
  observation?: string;
  risk?: string;
  root_cause?: string;
  recommendation?: string;
  status?: AiAnalysisStatus;
  auditor?: string;
}

export interface AiAnalysis {
  id: string;
  engagement_id: string;
  kind: DependencyKind;
  document_filename: string;
  observation: string;
  risk: string;
  root_cause: string;
  recommendation: string;
  source: FindingSource;
  model: string | null;
  status: AiAnalysisStatus;
  auditor: string | null;
  created_at: string;
  updated_at: string;
}