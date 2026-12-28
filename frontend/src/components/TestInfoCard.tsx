import type { ConfigField } from "@/lib/types";
import type { TestDef } from "@/lib/tests";
import { EXCEPTION_LABELS } from "@/lib/tests";
import { Card } from "@/components/ui/Card";
import { Badge, SeverityBadge } from "@/components/ui/Badge";
import { Alert } from "@/components/ui/Alert";

// Compact, data-driven "what this test checks" panel. Rendered above the run
// form on each test's run page. No controlId branching — everything comes from
// the TestDef metadata (exceptionTypes / extracts / configFields / failSafe).
export function TestInfoCard({ testDef }: { testDef: TestDef }) {
  const hasConfig = (testDef.configFields ?? []).length > 0;
  return (
    <Card className="mb-6">
      <div className="px-5 py-4 space-y-5">
        {/* Flags — exception types this control can raise, with severity */}
        <section>
          <SectionTitle>Flags</SectionTitle>
          <ul className="mt-2 space-y-1.5">
            {testDef.exceptionTypes.map((e) => (
              <li key={e.type} className="flex items-center gap-2.5">
                <SeverityBadge severity={e.severity} />
                <span className="text-sm text-text">
                  {EXCEPTION_LABELS[e.type] ?? e.type}
                </span>
              </li>
            ))}
          </ul>
        </section>

        {/* Inputs — required vs optional extracts */}
        <section className="border-t border-border pt-4">
          <SectionTitle>Inputs</SectionTitle>
          <ul className="mt-2 space-y-2.5">
            {testDef.extracts.map((x) => (
              <li key={`${x.module}/${x.source_system}`} className="flex flex-col gap-1">
                <div className="flex items-center gap-2 flex-wrap">
                  <Badge tone="default" className="font-mono">{x.source_system}</Badge>
                  <span className="text-sm text-text">{x.label}</span>
                  <Badge tone={x.optional ? "muted" : "info"}>
                    {x.optional ? "Optional" : "Required"}
                  </Badge>
                </div>
                <p className="text-2xs text-text-subtle leading-relaxed">{x.hint}</p>
              </li>
            ))}
          </ul>
        </section>

        {/* Configuration — only for the 3 tests that have tunable thresholds */}
        {hasConfig && (
          <section className="border-t border-border pt-4">
            <SectionTitle>Configuration</SectionTitle>
            <ul className="mt-2 space-y-2">
              {(testDef.configFields as ConfigField[]).map((f) => (
                <li key={f.key} className="flex flex-col gap-0.5">
                  <div className="text-sm text-text">
                    {f.label}
                    <span className="ml-2 text-2xs font-mono text-text-subtle">
                      default: {formatDefault(f)}
                    </span>
                  </div>
                  {f.hint && <p className="text-2xs text-text-subtle">{f.hint}</p>}
                </li>
              ))}
            </ul>
          </section>
        )}

        {/* Fail-safe — what gets flagged when an expected column is missing */}
        {testDef.failSafe && (
          <Alert tone="info" title="Fail-safe">{testDef.failSafe}</Alert>
        )}
      </div>
    </Card>
  );
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return (
    <h3 className="text-2xs font-semibold uppercase tracking-wide text-text-subtle">
      {children}
    </h3>
  );
}

function formatDefault(f: ConfigField): string {
  if (f.kind === "rolePairs") {
    const pairs = f.default as string[][];
    return pairs.length ? `${pairs.length} pair${pairs.length === 1 ? "" : "s"}` : "none";
  }
  if (f.kind === "slaMap") {
    const map = f.default as Record<string, number>;
    return Object.entries(map)
      .map(([k, v]) => `${k}=${v}h`)
      .join(" · ");
  }
  return String(f.default);
}