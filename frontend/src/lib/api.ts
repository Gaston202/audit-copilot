// Typed client for the ITGC FastAPI backend.
import { authedFetch, downloadFile } from "./auth";
import type {
  AiAnalysis,
  AiAnalysisUpdate,
  DependencyDraft,
  DependencyKind,
  Engagement,
  ExceptionRow,
  Extract,
  ExtractPreview,
  Finding,
  FindingDraft,
  Health,
  RemediationAction,
  RemediationActionType,
  RemediationResponse,
  RunConfig,
  RunResult,
} from "./types";

// Same-origin /api/* — the route handler at app/api/[...path]/route.ts proxies
// to the FastAPI backend (BACKEND_URL, read at runtime by the Next.js server).
// This keeps the browser on one origin (no CORS preflight) and makes the backend
// URL a runtime env var instead of a build-time-baked NEXT_PUBLIC_* value.
const BASE = "/api";

export class ApiError extends Error {
  status: number;
  detail: string;
  constructor(status: number, detail: string) {
    super(`API ${status}: ${detail}`);
    this.status = status;
    this.detail = detail;
  }
}

async function asJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* keep default */
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

// ── Health ───────────────────────────────────────────────
export async function getHealth(): Promise<Health> {
  const r = await authedFetch(`${BASE}/health`, { cache: "no-store" });
  return asJson<Health>(r);
}

// ── Engagements ──────────────────────────────────────────
export async function listEngagements(): Promise<Engagement[]> {
  const r = await authedFetch(`${BASE}/engagements`, { cache: "no-store" });
  return asJson<Engagement[]>(r);
}

export async function createEngagement(input: {
  client_label: string;
  period?: string;
  auditor?: string;
}): Promise<Engagement> {
  const r = await authedFetch(`${BASE}/engagements`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  return asJson<Engagement>(r);
}

/** Persist a per-control run-config override on the engagement (FR-0.4).
 * An empty object clears the saved override. Returns the updated engagement. */
export async function saveRunConfig(
  engagementId: string,
  controlId: string,
  config: Record<string, unknown>,
): Promise<Engagement> {
  const r = await authedFetch(`${BASE}/engagements/${engagementId}/run-config/${controlId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ config }),
  });
  return asJson<Engagement>(r);
}

/** Same-origin URL for the PDF audit report download. The /api proxy streams the
 * binary response and forwards the Content-Disposition header, so a plain
 * anchor/link triggers a browser download with the right filename. */
export function reportPdfUrl(engagementId: string): string {
  return `${BASE}/engagements/${engagementId}/report.pdf`;
}

// ── Extracts ─────────────────────────────────────────────
export async function uploadExtract(
  engagementId: string,
  module: string,
  sourceSystem: string,
  file: File,
): Promise<ExtractPreview> {
  const form = new FormData();
  form.append("module", module);
  form.append("source_system", sourceSystem);
  form.append("file", file);
  const r = await authedFetch(`${BASE}/engagements/${engagementId}/extracts`, {
    method: "POST",
    body: form,
  });
  return asJson<ExtractPreview>(r);
}

export async function saveMapping(
  extractId: string,
  columnMapping: Record<string, string>,
): Promise<Extract> {
  const r = await authedFetch(`${BASE}/extracts/${extractId}/mapping`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ column_mapping: columnMapping }),
  });
  return asJson<Extract>(r);
}

export async function listExtracts(engagementId: string): Promise<Extract[]> {
  const r = await authedFetch(`${BASE}/engagements/${engagementId}/extracts`, {
    cache: "no-store",
  });
  return asJson<Extract[]>(r);
}

// ── Runs / Exceptions ────────────────────────────────────
export async function runTest(
  engagementId: string,
  controlId: string,
  config?: RunConfig,
): Promise<RunResult> {
  const r = await authedFetch(`${BASE}/engagements/${engagementId}/runs/test-${controlId}`, {
    method: "POST",
    headers: config ? { "Content-Type": "application/json" } : undefined,
    body: config ? JSON.stringify(config) : undefined,
  });
  return asJson<RunResult>(r);
}

export async function listExceptions(
  engagementId: string,
  opts?: { includeClosed?: boolean },
): Promise<ExceptionRow[]> {
  const qs = opts?.includeClosed ? "?include_closed=true" : "";
  const r = await authedFetch(`${BASE}/engagements/${engagementId}/exceptions${qs}`, {
    cache: "no-store",
  });
  return asJson<ExceptionRow[]>(r);
}

// ── Findings ─────────────────────────────────────────────
export async function generateNarrative(exceptionId: string): Promise<FindingDraft> {
  const r = await authedFetch(`${BASE}/exceptions/${exceptionId}/narrative`, { method: "POST" });
  return asJson<FindingDraft>(r);
}

export async function listFindings(engagementId: string): Promise<Finding[]> {
  const r = await authedFetch(`${BASE}/engagements/${engagementId}/findings`, {
    cache: "no-store",
  });
  return asJson<Finding[]>(r);
}

export async function updateFinding(
  findingId: string,
  patch: {
    observation?: string;
    risk?: string;
    root_cause?: string;
    recommendation?: string;
    status?: "draft" | "accepted" | "rejected";
    auditor?: string;
  },
): Promise<Finding> {
  const r = await authedFetch(`${BASE}/findings/${findingId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patch),
  });
  return asJson<Finding>(r);
}

// ── Remediation ──────────────────────────────────────────
export async function remediate(
  exceptionId: string,
  body: {
    action_type: RemediationActionType;
    ref_value: string;
    reviewer: string;
    note?: string;
  },
): Promise<RemediationResponse> {
  const r = await authedFetch(`${BASE}/exceptions/${exceptionId}/remediate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return asJson<RemediationResponse>(r);
}

export async function listRemediations(exceptionId: string): Promise<RemediationAction[]> {
  const r = await authedFetch(`${BASE}/exceptions/${exceptionId}/remediations`, {
    cache: "no-store",
  });
  return asJson<RemediationAction[]>(r);
}

// ── Module 4 — IT Dependencies (AI-assisted document review) ────────────
export async function analyzeDependency(
  engagementId: string,
  kind: DependencyKind,
  file: File,
): Promise<DependencyDraft> {
  const form = new FormData();
  form.append("kind", kind);
  form.append("file", file);
  const r = await authedFetch(`${BASE}/engagements/${engagementId}/dependencies/analyze`, {
    method: "POST",
    body: form,
  });
  return asJson<DependencyDraft>(r);
}

export async function listDependencies(engagementId: string): Promise<AiAnalysis[]> {
  const r = await authedFetch(`${BASE}/engagements/${engagementId}/dependencies`, {
    cache: "no-store",
  });
  return asJson<AiAnalysis[]>(r);
}

export async function updateDependency(
  analysisId: string,
  patch: AiAnalysisUpdate,
): Promise<AiAnalysis> {
  const r = await authedFetch(`${BASE}/dependencies/${analysisId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patch),
  });
  return asJson<AiAnalysis>(r);
}

// ── Exports (FR-5.3) & audit trail (FR-7.3 / SEC-6) ──────────────────────
// Downloads (PDF / JSON / CSV) are protected — a plain <a href> can't attach the
// bearer token, so the UI calls these download helpers which fetch with the
// token and trigger a browser download from the blob.

export async function downloadReportPdf(engagementId: string): Promise<void> {
  await downloadFile(reportPdfUrl(engagementId));
}

export function findingsJsonUrl(engagementId: string): string {
  return `${BASE}/engagements/${engagementId}/findings.json`;
}
export function findingsCsvUrl(engagementId: string): string {
  return `${BASE}/engagements/${engagementId}/findings.csv`;
}
export function exceptionsCsvUrl(engagementId: string): string {
  return `${BASE}/engagements/${engagementId}/exceptions.csv`;
}

export async function downloadFindingsJson(engagementId: string): Promise<void> {
  await downloadFile(findingsJsonUrl(engagementId));
}
export async function downloadFindingsCsv(engagementId: string): Promise<void> {
  await downloadFile(findingsCsvUrl(engagementId));
}
export async function downloadExceptionsCsv(engagementId: string): Promise<void> {
  await downloadFile(exceptionsCsvUrl(engagementId));
}

export interface AuditEvent {
  id: string;
  engagement_id: string | null;
  actor: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  created_at: string;
  prev_hash: string | null;
  hash: string;
}

export interface AuditChainVerify {
  valid: boolean;
  broken_at: string | null;
  events_checked: number;
}

export async function listAuditTrail(engagementId: string): Promise<AuditEvent[]> {
  const r = await authedFetch(`${BASE}/engagements/${engagementId}/audit-trail`, {
    cache: "no-store",
  });
  return asJson<AuditEvent[]>(r);
}

export async function verifyAuditTrail(engagementId: string): Promise<AuditChainVerify> {
  const r = await authedFetch(`${BASE}/engagements/${engagementId}/audit-trail/verify`, {
    cache: "no-store",
  });
  return asJson<AuditChainVerify>(r);
}

// ── SEC-5 purge ──────────────────────────────────────────────────────────
/** Irreversibly delete an engagement and ALL of its evidence (admin only).
 * The body's `confirm: true` is the guard against accidental deletion. */
export async function purgeEngagement(engagementId: string): Promise<void> {
  const r = await authedFetch(`${BASE}/engagements/${engagementId}`, {
    method: "DELETE",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ confirm: true }),
  });
  if (!r.ok && r.status !== 204) {
    let detail = `${r.status} ${r.statusText}`;
    try {
      const body = await r.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* keep default */
    }
    throw new ApiError(r.status, detail);
  }
}