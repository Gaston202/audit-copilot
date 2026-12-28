// Per-test result visualizations. Each widget derives its numbers client-side
// from a control's exception register (exception_type, severity, summary dict)
// — no backend metrics extension required (only T-3.1 also receives `metrics`
// for its per-system backup-completeness grid). Every widget returns null when
// there are no exceptions, so an un-run test shows no empty-state noise.

import type { ExceptionRow, Severity } from "@/lib/types";
import { EXCEPTION_LABELS } from "@/lib/tests";
import { Card } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { StatCard } from "@/components/ui/StatCard";
import { BreakdownBars } from "./BreakdownBars";
import { useBreakdown } from "./useBreakdown";

// StatCard supports default|success|warning|danger; map severity to that.
const sevTone = (s: Severity): "default" | "warning" | "danger" =>
  s === "High" ? "danger" : s === "Medium" ? "warning" : "default";

/** Card shell with a title row — the shared frame for every widget. */
function WidgetShell({
  title,
  total,
  children,
}: {
  title: string;
  total: number;
  children: React.ReactNode;
}) {
  return (
    <Card className="px-5 py-4">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-semibold text-text">{title}</h3>
        <Badge tone="muted">{total} exception{total === 1 ? "" : "s"}</Badge>
      </div>
      {children}
    </Card>
  );
}

/** Count exceptions by a single exception_type. */
function countByType(exceptions: ExceptionRow[], type: string): number {
  return exceptions.filter((e) => e.exception_type === type).length;
}

// ── T-1.1 — single exception type, single summary number ──────────────────
export function Results1_1({ exceptions }: { exceptions: ExceptionRow[] }) {
  if (exceptions.length === 0) return null;
  const n = exceptions.length;
  return (
    <WidgetShell title="New accounts without an Access Request form" total={n}>
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
        <StatCard label="Flagged accounts" value={n} tone="warning" />
      </div>
    </WidgetShell>
  );
}

// ── T-1.2 — three exception types, severity-toned stat cards ───────────────
export function Results1_2({ exceptions }: { exceptions: ExceptionRow[] }) {
  if (exceptions.length === 0) return null;
  const types: { type: ExceptionTypeish; severity: Severity }[] = [
    { type: "active_account", severity: "Medium" },
    { type: "login_after_termination", severity: "High" },
    { type: "unmatched", severity: "Low" },
  ];
  return (
    <WidgetShell title="Terminated employees with active accounts" total={exceptions.length}>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        {types.map(({ type, severity }) => (
          <StatCard
            key={type}
            label={EXCEPTION_LABELS[type] ?? type}
            value={countByType(exceptions, type)}
            tone={sevTone(severity)}
          />
        ))}
      </div>
    </WidgetShell>
  );
}

// ── T-1.3 — breakdown by privileged role ───────────────────────────────────
export function Results1_3({ exceptions }: { exceptions: ExceptionRow[] }) {
  const byRole = useBreakdown(exceptions, (e) => {
    const r = e.summary?.privileged_role;
    return typeof r === "string" && r ? r : "(unmapped role)";
  });
  if (exceptions.length === 0) return null;
  return (
    <WidgetShell title="Super Users without business justification" total={exceptions.length}>
      <BreakdownBars entries={byRole} emptyLabel="No privileged accounts flagged" />
    </WidgetShell>
  );
}

// ── T-1.4 — breakdown by failed password dimension ─────────────────────────
const PWD_DIM_LABELS: Record<string, string> = {
  min_length: "Min length",
  complexity: "Complexity",
  max_age: "Max age",
  reuse: "Reuse history",
};

export function Results1_4({ exceptions }: { exceptions: ExceptionRow[] }) {
  const byDim = useBreakdown(exceptions, (e) => {
    const dims = e.summary?.failed_dimensions;
    return Array.isArray(dims) ? (dims as string[]) : null;
  });
  if (exceptions.length === 0) return null;
  return (
    <WidgetShell title="Passwords not meeting policy" total={exceptions.length}>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div>
          <BreakdownBars entries={byDim} labelMap={PWD_DIM_LABELS} emptyLabel="No failing dimensions" />
        </div>
        <div className="grid grid-cols-1 gap-3">
          <StatCard label="Users non-compliant" value={exceptions.length} tone="warning" />
        </div>
      </div>
    </WidgetShell>
  );
}

// ── T-1.5 — two exception types ────────────────────────────────────────────
export function Results1_5({ exceptions }: { exceptions: ExceptionRow[] }) {
  if (exceptions.length === 0) return null;
  return (
    <WidgetShell title="Access rights outside the role matrix" total={exceptions.length}>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <StatCard
          label={EXCEPTION_LABELS.access_outside_role_matrix}
          value={countByType(exceptions, "access_outside_role_matrix")}
          tone="danger"
        />
        <StatCard
          label={EXCEPTION_LABELS.access_without_justification}
          value={countByType(exceptions, "access_without_justification")}
          tone="warning"
        />
      </div>
    </WidgetShell>
  );
}

// ── T-2.1 — two exception dimensions (a change can fail both) ─────────────
export function Results2_1({ exceptions }: { exceptions: ExceptionRow[] }) {
  if (exceptions.length === 0) return null;
  return (
    <WidgetShell title="Changes missing test evidence or approval" total={exceptions.length}>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <StatCard
          label={EXCEPTION_LABELS.change_no_test_evidence}
          value={countByType(exceptions, "change_no_test_evidence")}
          tone="warning"
        />
        <StatCard
          label={EXCEPTION_LABELS.change_no_approval}
          value={countByType(exceptions, "change_no_approval")}
          tone="danger"
        />
      </div>
      <p className="mt-3 text-2xs text-text-subtle">
        A change failing both dimensions is counted in each — so the two counts can exceed the number of distinct changes.
      </p>
    </WidgetShell>
  );
}

// ── T-2.2 — two SoD exception types (both High) ────────────────────────────
export function Results2_2({ exceptions }: { exceptions: ExceptionRow[] }) {
  if (exceptions.length === 0) return null;
  return (
    <WidgetShell title="Segregation of duties in change approval" total={exceptions.length}>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <StatCard
          label={EXCEPTION_LABELS.change_sod_requester_approver}
          value={countByType(exceptions, "change_sod_requester_approver")}
          tone="danger"
        />
        <StatCard
          label={EXCEPTION_LABELS.change_incompatible_roles}
          value={countByType(exceptions, "change_incompatible_roles")}
          tone="danger"
        />
      </div>
    </WidgetShell>
  );
}

// ── T-3.1 — per-system backup completeness (from metrics) + 2 type cards ────
function completenessTone(pct: number): "success" | "warning" | "danger" {
  if (pct >= 95) return "success";
  if (pct >= 80) return "warning";
  return "danger";
}

export function Results3_1({
  exceptions,
  metrics,
}: {
  exceptions: ExceptionRow[];
  metrics?: Record<string, unknown>;
}) {
  if (exceptions.length === 0) return null;
  const m = metrics as
    | {
        completeness_pct?: Record<string, number>;
        total_jobs?: number;
        successful_jobs?: number;
        per_system?: Record<string, { successful_jobs?: number; total_jobs?: number }>;
      }
    | undefined;
  const pct = m?.completeness_pct;
  const perSystem = m?.per_system ?? {};
  return (
    <WidgetShell title="Backup completeness & restoration-test evidence" total={exceptions.length}>
      <div className="space-y-5">
        {pct && (
          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="text-2xs font-semibold uppercase tracking-wide text-text-subtle">
                Completeness per system
              </span>
              <Badge tone="muted">
                {m?.total_jobs ?? "—"} jobs · {m?.successful_jobs ?? "—"} successful
              </Badge>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">
              {Object.entries(pct)
                .sort(([a], [b]) => a.localeCompare(b))
                .map(([system, value]) => (
                  <StatCard
                    key={system}
                    label={system}
                    value={`${value.toFixed(0)}%`}
                    tone={completenessTone(value)}
                    hint={
                      perSystem[system]
                        ? `${perSystem[system].successful_jobs ?? "—"}/${perSystem[system].total_jobs ?? "—"} successful`
                        : undefined
                    }
                  />
                ))}
            </div>
          </div>
        )}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <StatCard
            label={EXCEPTION_LABELS.backup_failed_or_incomplete}
            value={countByType(exceptions, "backup_failed_or_incomplete")}
            tone="danger"
          />
          <StatCard
            label={EXCEPTION_LABELS.backup_no_restoration_test}
            value={countByType(exceptions, "backup_no_restoration_test")}
            tone="warning"
          />
        </div>
      </div>
    </WidgetShell>
  );
}

// ── T-3.2 — SLA breaches by priority + no-SLA-category count ───────────────
export function Results3_2({ exceptions }: { exceptions: ExceptionRow[] }) {
  const breaches = exceptions.filter((e) => e.exception_type === "incident_sla_breach");
  const byPriority = useBreakdown(breaches, (e) => {
    const p = e.summary?.priority;
    return typeof p === "string" && p ? p : "(no priority)";
  });
  if (exceptions.length === 0) return null;
  const maxBreach = breaches.reduce((max, e) => {
    const v = Number(e.summary?.breach_hours);
    return Number.isFinite(v) && v > max ? v : max;
  }, 0);
  return (
    <WidgetShell title="Incident SLA tracking & resolution breaches" total={exceptions.length}>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div>
          <span className="text-2xs font-semibold uppercase tracking-wide text-text-subtle">
            Breaches by priority
          </span>
          <div className="mt-2">
            <BreakdownBars entries={byPriority} emptyLabel="No SLA breaches" />
          </div>
        </div>
        <div className="grid grid-cols-1 gap-3">
          <StatCard
            label={EXCEPTION_LABELS.incident_sla_breach}
            value={breaches.length}
            tone="danger"
            hint={maxBreach > 0 ? `Max breach ${maxBreach.toFixed(1)}h` : undefined}
          />
          <StatCard
            label={EXCEPTION_LABELS.incident_no_sla_category}
            value={countByType(exceptions, "incident_no_sla_category")}
            tone="warning"
          />
        </div>
      </div>
    </WidgetShell>
  );
}

// ── T-4.3 — unreconciled interfaces by source system ───────────────────────
export function Results4_3({ exceptions }: { exceptions: ExceptionRow[] }) {
  const bySource = useBreakdown(exceptions, (e) => {
    const s = e.summary?.source_system;
    return typeof s === "string" && s ? s : "(unmapped source)";
  });
  if (exceptions.length === 0) return null;
  return (
    <WidgetShell title="Interfaces with no reconciliation control" total={exceptions.length}>
      <BreakdownBars entries={bySource} emptyLabel="No unreconciled interfaces" />
    </WidgetShell>
  );
}

// Reuse the backend's ExceptionType union without re-importing the whole type —
// the 1.2 widget lists a subset by name, so a narrower alias keeps it readable.
type ExceptionTypeish = (typeof EXCEPTION_LABELS) extends Record<infer K, string> ? K : string;