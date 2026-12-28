"use client";

import { useEffect, useState } from "react";
import { Play, Plus, X } from "lucide-react";
import type { ConfigField, ExceptionRow, Finding, RunConfig, RunResult } from "@/lib/types";
import { TESTS, moduleIdentityForControl, type TestDef } from "@/lib/tests";
import { useAppData } from "@/providers/AppDataContext";
import { useToast } from "@/components/ToastProvider";
import { useOverlay } from "@/providers/OverlayProvider";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Alert } from "@/components/ui/Alert";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { ModuleIcon } from "@/components/ui/ModuleIcon";
import { ExceptionsTable } from "./ExceptionsTable";
import { TestInfoCard } from "./TestInfoCard";
import { TestResults } from "./results/TestResults";

interface RunPanelProps {
  controlId: TestDef["controlId"];
  allMapped: boolean;
  running: boolean;
  runError: string | null;
  lastRunCount: number | null;
  lastRunResult: RunResult | null;
  acceptedCount: number;
  exceptions: ExceptionRow[];
  findingsByException: Record<string, Finding>;
  onRun: (config?: RunConfig) => Promise<void>;
}

// Initial value for a config field (deep-ish clone so form state is mutable).
function initialFieldValue(field: ConfigField): number | string[][] | Record<string, number> {
  if (field.kind === "rolePairs") return (field.default as string[][]).map((p) => [...p]);
  if (field.kind === "slaMap") return { ...(field.default as Record<string, number>) };
  return field.default as number;
}

// Like `initialFieldValue` but overlays a saved override from the engagement
// (FR-0.4). The saved value shape matches the run-config body key for this
// field: number | string[][] | Record<string,number>. Falls back to the
// field default when the saved value is missing or the wrong shape.
function initialFieldValueFromSaved(
  field: ConfigField,
  saved: unknown,
): number | string[][] | Record<string, number> {
  if (field.kind === "rolePairs") {
    if (Array.isArray(saved)) {
      return (saved as unknown[])
        .filter((p): p is string[] => Array.isArray(p) && p.length >= 2)
        .map((p) => [String(p[0]), String(p[1])]);
    }
    return (field.default as string[][]).map((p) => [...p]);
  }
  if (field.kind === "slaMap") {
    if (saved && typeof saved === "object" && !Array.isArray(saved)) {
      const out: Record<string, number> = {};
      for (const [k, v] of Object.entries(saved as Record<string, unknown>)) {
        if (typeof v === "number" && Number.isFinite(v)) out[k] = v;
      }
      return out;
    }
    return { ...(field.default as Record<string, number>) };
  }
  if (typeof saved === "number" && Number.isFinite(saved)) return saved;
  return field.default as number;
}

// Assemble the JSON body from the form state. Only keys whose value differs from
// (or is non-empty for collection kinds) the default are sent, so untouched forms
// produce no body and the backend keeps its dataclass defaults.
function assembleConfig(
  fields: ConfigField[],
  values: Record<string, number | string[][] | Record<string, number>>,
): RunConfig | undefined {
  if (fields.length === 0) return undefined;
  const out: Record<string, unknown> = {};
  for (const f of fields) {
    const v = values[f.key];
    if (f.kind === "rolePairs") {
      const pairs = (v as string[][]).filter((p) => p[0]?.trim() && p[1]?.trim());
      if (pairs.length > 0) out[f.key] = pairs.map((p) => [p[0].trim(), p[1].trim()]);
    } else if (f.kind === "slaMap") {
      const map = v as Record<string, number>;
      const cleaned: Record<string, number> = {};
      for (const [k, val] of Object.entries(map)) {
        if (k.trim() && Number.isFinite(val)) cleaned[k.trim()] = val;
      }
      if (Object.keys(cleaned).length > 0) out[f.key] = cleaned;
    } else {
      if (typeof v === "number" && Number.isFinite(v)) out[f.key] = v;
    }
  }
  if (Object.keys(out).length === 0) return undefined;
  return out as RunConfig;
}

function RunConfigForm({
  fields,
  values,
  setValues,
}: {
  fields: ConfigField[];
  values: Record<string, number | string[][] | Record<string, number>>;
  setValues: (
    next: Record<string, number | string[][] | Record<string, number>>,
  ) => void;
}) {
  return (
    <div className="space-y-4">
      {fields.map((f) => {
        if (f.kind === "number") {
          return (
            <div key={f.key}>
              <label className="block text-2xs font-medium uppercase tracking-wide text-text-subtle mb-1">
                {f.label}
              </label>
              <input
                type="number"
                min={1}
                value={String(values[f.key] ?? "")}
                onChange={(e) => {
                  const n = e.target.value === "" ? NaN : Number(e.target.value);
                  setValues({ ...values, [f.key]: n });
                }}
                className="w-32 rounded border border-line bg-surface px-2 py-1.5 text-sm text-text focus:border-accent focus:outline-none"
              />
              {f.hint && <p className="mt-1 text-2xs text-text-subtle">{f.hint}</p>}
            </div>
          );
        }
        if (f.kind === "rolePairs") {
          const pairs = (values[f.key] as string[][]) ?? [];
          return (
            <div key={f.key}>
              <label className="block text-2xs font-medium uppercase tracking-wide text-text-subtle mb-1">
                {f.label}
              </label>
              <div className="space-y-1.5">
                {pairs.map((p, i) => (
                  <div key={i} className="flex items-center gap-2">
                    <input
                      type="text"
                      placeholder="Requester role"
                      value={p[0] ?? ""}
                      onChange={(e) => {
                        const next = pairs.map((q, j) => (j === i ? [e.target.value, q[1] ?? ""] : q));
                        setValues({ ...values, [f.key]: next });
                      }}
                      className="flex-1 rounded border border-line bg-surface px-2 py-1.5 text-sm text-text focus:border-accent focus:outline-none"
                    />
                    <span className="text-text-subtle text-sm">→</span>
                    <input
                      type="text"
                      placeholder="Approver role"
                      value={p[1] ?? ""}
                      onChange={(e) => {
                        const next = pairs.map((q, j) => (j === i ? [q[0] ?? "", e.target.value] : q));
                        setValues({ ...values, [f.key]: next });
                      }}
                      className="flex-1 rounded border border-line bg-surface px-2 py-1.5 text-sm text-text focus:border-accent focus:outline-none"
                    />
                    <button
                      type="button"
                      onClick={() => setValues({ ...values, [f.key]: pairs.filter((_, j) => j !== i) })}
                      className="text-text-subtle hover:text-text"
                      aria-label="Remove pair"
                    >
                      <X size={14} />
                    </button>
                  </div>
                ))}
                <button
                  type="button"
                  onClick={() => setValues({ ...values, [f.key]: [...pairs, ["", ""]] })}
                  className="inline-flex items-center gap-1 text-2xs font-medium uppercase tracking-wide text-accent hover:underline"
                >
                  <Plus size={12} /> Add pair
                </button>
              </div>
              {f.hint && <p className="mt-1 text-2xs text-text-subtle">{f.hint}</p>}
            </div>
          );
        }
        // slaMap
        const map = (values[f.key] as Record<string, number>) ?? {};
        const entries = Object.entries(map);
        return (
          <div key={f.key}>
            <label className="block text-2xs font-medium uppercase tracking-wide text-text-subtle mb-1">
              {f.label}
            </label>
            <div className="space-y-1.5">
              {entries.map(([k, val], i) => (
                <div key={i} className="flex items-center gap-2">
                  <input
                    type="text"
                    placeholder="Priority"
                    value={k}
                    onChange={(e) => {
                      const next: Record<string, number> = {};
                      entries.forEach(([ek, ev], j) => {
                        if (j === i) next[e.target.value] = ev;
                        else next[ek] = ev;
                      });
                      setValues({ ...values, [f.key]: next });
                    }}
                    className="w-28 rounded border border-line bg-surface px-2 py-1.5 text-sm text-text focus:border-accent focus:outline-none"
                  />
                  <span className="text-text-subtle text-sm">→</span>
                  <input
                    type="number"
                    min={0}
                    placeholder="Hours"
                    value={Number.isFinite(val) ? String(val) : ""}
                    onChange={(e) => {
                      const n = e.target.value === "" ? NaN : Number(e.target.value);
                      const next: Record<string, number> = {};
                      entries.forEach(([ek, ev], j) => {
                        next[ek] = j === i ? n : ev;
                      });
                      setValues({ ...values, [f.key]: next });
                    }}
                    className="w-24 rounded border border-line bg-surface px-2 py-1.5 text-sm text-text focus:border-accent focus:outline-none"
                  />
                  <span className="text-text-subtle text-xs">hrs</span>
                  <button
                    type="button"
                    onClick={() => {
                      const next: Record<string, number> = {};
                      entries.forEach(([ek], j) => {
                        if (j !== i) next[ek] = map[ek];
                      });
                      setValues({ ...values, [f.key]: next });
                    }}
                    className="text-text-subtle hover:text-text"
                    aria-label="Remove threshold"
                  >
                    <X size={14} />
                  </button>
                </div>
              ))}
              <button
                type="button"
                onClick={() => setValues({ ...values, [f.key]: { ...map, "": 0 } })}
                className="inline-flex items-center gap-1 text-2xs font-medium uppercase tracking-wide text-accent hover:underline"
              >
                <Plus size={12} /> Add priority
              </button>
            </div>
            {f.hint && <p className="mt-1 text-2xs text-text-subtle">{f.hint}</p>}
          </div>
        );
      })}
    </div>
  );
}

export function RunPanel({
  controlId,
  allMapped,
  running,
  runError,
  lastRunCount,
  lastRunResult,
  acceptedCount,
  exceptions,
  findingsByException,
  onRun,
}: RunPanelProps) {
  const toast = useToast();
  const { openException } = useOverlay();
  const { savedRunConfig, saveRunConfig } = useAppData();
  const testDef = TESTS.find((t) => t.controlId === controlId)!;
  const identity = moduleIdentityForControl(controlId);

  // Per-run config form state. Reset to defaults (overlaid with the engagement's
  // saved override for this control) whenever the control changes, so stale
  // thresholds from another test don't leak across controls and the auditor's
  // saved tuning pre-fills (FR-0.4).
  const [configValues, setConfigValues] = useState<
    Record<string, number | string[][] | Record<string, number>>
  >({});
  const saved = savedRunConfig(controlId);
  useEffect(() => {
    const init: Record<string, number | string[][] | Record<string, number>> = {};
    for (const f of testDef.configFields ?? []) {
      init[f.key] = initialFieldValueFromSaved(f, saved?.[f.key]);
    }
    setConfigValues(init);
  }, [controlId, testDef.configFields, saved]);

  async function handleRun() {
    const config = assembleConfig(testDef.configFields ?? [], configValues);
    // Persist the effective run config (FR-0.4) so the next run pre-fills with
    // the same tuning. An unchanged form yields undefined -> save empty (clears
    // any prior override, reverting to dataclass defaults).
    if ((testDef.configFields ?? []).length > 0) {
      saveRunConfig(controlId, (config ?? {}) as Record<string, unknown>).catch(() => {
        /* non-fatal: the run already used the per-run body */
      });
    }
    try {
      await onRun(config);
      // success toast with review action
      toast.push({
        tone: "success",
        title: "Test complete",
        message: `${lastRunCount ?? 0} exception${(lastRunCount ?? 0) === 1 ? "" : "s"} flagged.`,
        action: {
          label: "Review exceptions",
          onClick: () => {
            const first = exceptions[0];
            if (first) openException(first.id);
          },
        },
      });
    } catch {
      // error handled by runError state; show toast
      toast.push({ tone: "error", title: "Test run failed", message: runError ?? "Run failed" });
    }
  }

  return (
    <div className="px-6 lg:px-10 py-8 max-w-[80rem] mx-auto">
      <div
        className="mb-6 rounded-lg border border-border p-4"
        style={identity ? { background: `rgb(var(${identity.accent}-subtle))`, borderColor: `rgb(var(${identity.accent}) / 0.25)` } : undefined}
      >
        <div className="flex items-center gap-2">
          {identity && <ModuleIcon identity={identity} size={16} />}
          <div className="text-xs font-medium uppercase tracking-wide text-text-subtle">
            {testDef.code} · {testDef.control}
          </div>
        </div>
        <h2 className="mt-1 text-xl font-semibold tracking-tight text-text">{testDef.title}</h2>
        <p className="mt-1.5 max-w-2xl text-sm text-text-muted leading-relaxed">{testDef.summary}</p>
      </div>

      <TestInfoCard testDef={testDef} />

      <SectionHeader number="03" label="Execute rule" className="mb-3" />
      <Card className="px-5 py-4 mb-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <p className="text-sm text-text">
            Deterministic, reproducible run. LLM narrative is drafted per finding.
          </p>
          <Button onClick={handleRun} disabled={!allMapped || running} loading={running} icon={<Play size={14} />}>
            {running ? "Running…" : "Run test"}
          </Button>
        </div>
        {(testDef.configFields ?? []).length > 0 && (
          <div className="mt-4 pt-4 border-t border-line">
            <RunConfigForm fields={testDef.configFields!} values={configValues} setValues={setConfigValues} />
          </div>
        )}
      </Card>

      {!allMapped && (
        <p className="mb-4 text-2xs uppercase tracking-wide text-text-subtle">
          Map all required extracts to enable the run.
        </p>
      )}

      {runError && (
        <div className="mb-4">
          <Alert tone="error" live="assertive">{runError}</Alert>
        </div>
      )}

      {lastRunCount !== null && !runError && (
        <div className="mb-6">
          <Alert tone={lastRunCount > 0 ? "warning" : "success"}>
            Last run flagged {lastRunCount} exception(s). {acceptedCount} finding{acceptedCount === 1 ? "" : "s"} accepted.
          </Alert>
        </div>
      )}

      {/* Per-test result visualization — tailored to this control, derived
          client-side from the exception register (T-3.1 also uses run metrics
          for its per-system backup-completeness grid). Returns null before a
          run / when there are no exceptions. */}
      <TestResults
        controlId={controlId}
        exceptions={exceptions}
        metrics={lastRunResult?.metrics}
      />

      <SectionHeader
        number="04"
        label="Exception register"
        action={
          <span className="text-2xs uppercase tracking-wide text-text-subtle">
            {exceptions.length} item{exceptions.length === 1 ? "" : "s"}
          </span>
        }
        className="mt-8 mb-3"
      />
      <ExceptionsTable exceptions={exceptions} findingsByException={findingsByException} running={running} />
    </div>
  );
}