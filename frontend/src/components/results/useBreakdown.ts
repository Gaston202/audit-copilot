import type { ExceptionRow, Severity } from "@/lib/types";

export interface BreakdownEntry {
  key: string;
  count: number;
  /** Optional severity to tint the row (e.g. when grouping by exception_type). */
  severity?: Severity;
}

/**
 * Group a control's exceptions by a key function and count them. Used by the
 * per-test result widgets to derive numbers client-side from the exception
 * register — no backend metrics needed.
 *
 * `keyFn` returns either a single string key, an array of keys (the exception
 * is counted once per key — used for array-valued summary fields like
 * `failed_dimensions`), or null/undefined to skip the exception.
 *
 * `severityFn` (optional) attaches a severity per key, so the rendered bars can
 * be tinted. When grouping by `exception_type`, pass `(e) => e.severity`.
 *
 * Results are sorted by count descending (ties broken alphabetically) so the
 * tallest bar is first.
 */
export function useBreakdown(
  exceptions: ExceptionRow[],
  keyFn: (e: ExceptionRow) => string | string[] | null | undefined,
  severityFn?: (e: ExceptionRow) => Severity | undefined,
): BreakdownEntry[] {
  const counts = new Map<string, number>();
  const sev = new Map<string, Severity>();
  for (const e of exceptions) {
    const k = keyFn(e);
    if (k == null) continue;
    const keys = Array.isArray(k) ? k : [k];
    const s = severityFn?.(e);
    for (const key of keys) {
      if (!key) continue;
      counts.set(key, (counts.get(key) ?? 0) + 1);
      if (s && !sev.has(key)) sev.set(key, s);
    }
  }
  return Array.from(counts.entries())
    .map(([key, count]) => ({ key, count, severity: sev.get(key) }))
    .sort((a, b) => b.count - a.count || a.key.localeCompare(b.key));
}