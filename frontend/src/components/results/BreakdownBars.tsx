import { SUMMARY_LABELS } from "@/components/exceptionRender";
import type { BreakdownEntry } from "./useBreakdown";

const toneColor: Record<string, string> = {
  High: "rgb(var(--danger))",
  Medium: "rgb(var(--warning))",
  Low: "rgb(var(--info))",
};

/**
 * Horizontal bar list of grouped exception counts. Reused by several per-test
 * result widgets (1.3 by privileged role, 1.4 by failed dimension, 3.2 by
 * priority, 4.3 by source system). Labels come from SUMMARY_LABELS when the
 * key is a known summary key, else the raw key. Bars tint by severity when the
 * grouping carries one (e.g. by exception_type), else accent.
 */
export function BreakdownBars({
  entries,
  emptyLabel = "No exceptions",
  labelMap,
}: {
  entries: BreakdownEntry[];
  emptyLabel?: string;
  /** Per-key label override (takes precedence over SUMMARY_LABELS). Used for
   * grouping keys that aren't canonical summary fields — e.g. the
   * `failed_dimensions` values ("max_age", "min_length", "complexity"). */
  labelMap?: Record<string, string>;
}) {
  if (entries.length === 0) {
    return <p className="text-sm text-text-subtle">{emptyLabel}</p>;
  }
  const max = Math.max(...entries.map((e) => e.count), 1);
  return (
    <ul className="space-y-2.5">
      {entries.map((e) => {
        const pct = Math.max(4, Math.round((e.count / max) * 100));
        const color = e.severity ? toneColor[e.severity] : "rgb(var(--accent))";
        const label = labelMap?.[e.key] ?? SUMMARY_LABELS[e.key] ?? e.key;
        return (
          <li key={e.key}>
            <div className="flex items-baseline justify-between gap-3">
              <span className="truncate text-sm text-text">{label}</span>
              <span className="shrink-0 tabular-nums text-sm font-medium text-text-muted">
                {e.count}
              </span>
            </div>
            <div className="mt-1 h-1.5 rounded bg-surface-2 overflow-hidden">
              <div className="h-full rounded" style={{ width: `${pct}%`, background: color }} />
            </div>
          </li>
        );
      })}
    </ul>
  );
}