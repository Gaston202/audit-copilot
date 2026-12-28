"use client";

import Link from "next/link";
import { useMemo } from "react";
import { useAppData } from "@/providers/AppDataContext";
import { TESTS, moduleIdentityForControl } from "@/lib/tests";
import { EngagementHeader } from "@/components/EngagementHeader";
import { StatsBar } from "@/components/StatsBar";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { ModuleIcon } from "@/components/ui/ModuleIcon";

export default function EngagementOverview() {
  const {
    currentEngagement,
    engagementId,
    selectedControl,
    extracts,
    slotsForControl,
    allMappedForControl,
    exceptionsForControl,
    acceptedCountForControl,
    lastRunCount,
  } = useAppData();

  const eng = currentEngagement;

  const slots = slotsForControl(selectedControl);
  const allMapped = allMappedForControl(selectedControl);
  const extractsFiled = slots.filter((s) => s.extract !== null).length;
  const extractsMapped = slots.filter((s) => s.extract?.is_mapped).length;
  const exceptionsCount = exceptionsForControl(selectedControl).length;
  const acceptedCount = acceptedCountForControl(selectedControl);

  const steps = useMemo(
    () => [
      { n: "01", label: "Ingest", done: slots.every((s) => s.extract !== null), href: "extracts" },
      { n: "02", label: "Map", done: allMapped, href: "extracts" },
      { n: "03", label: "Test", done: lastRunCount !== null, href: `runs/${selectedControl}` },
      { n: "04", label: "Findings", done: acceptedCount > 0, href: "findings" },
    ],
    [slots, allMapped, lastRunCount, acceptedCount, selectedControl],
  );

  const activeStepIndex = steps.findIndex((s) => !s.done);
  const activeStep = activeStepIndex < 0 ? steps[steps.length - 1] : steps[activeStepIndex];

  if (!eng || !engagementId) return null;

  const testDef = TESTS.find((t) => t.controlId === selectedControl)!;
  const identity = moduleIdentityForControl(selectedControl);

  return (
    <div>
      <EngagementHeader engagement={eng} />

      <div className="px-6 lg:px-10 py-8 max-w-[80rem] mx-auto">
        {/* Current test */}
        <div
          className="mb-6 rounded-lg border border-border p-4"
          style={identity ? { background: `rgb(var(${identity.accent}-subtle))`, borderColor: `rgb(var(${identity.accent}) / 0.25)` } : undefined}
        >
          <div className="flex items-center gap-2">
            {identity && <ModuleIcon identity={identity} size={16} />}
            <div className="text-xs font-medium uppercase tracking-wide text-text-subtle">
              Current test · {testDef.code}
            </div>
          </div>
          <h2 className="mt-1 text-xl font-semibold tracking-tight text-text">{testDef.title}</h2>
          <p className="mt-1.5 max-w-2xl text-sm text-text-muted leading-relaxed">{testDef.summary}</p>
        </div>

        <div className="mb-8">
          <StatsBar
            extractsFiled={extractsFiled}
            extractsMapped={extractsMapped}
            exceptionsCount={exceptionsCount}
            acceptedFindings={acceptedCount}
          />
        </div>

        {/* Progress steps */}
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 mb-8 border-y border-border py-3">
          {steps.map((s, i) => (
            <Link
              key={s.n}
              href={`/engagements/${engagementId}/${s.href}`}
              className="flex items-center gap-2 text-sm group"
            >
              <span
                className={`flex h-5 w-5 items-center justify-center rounded-full text-2xs font-mono font-medium ${
                  s.done
                    ? "bg-success-subtle text-success"
                    : i === activeStepIndex
                      ? "bg-accent text-accent-fg"
                      : "bg-surface-2 text-text-subtle"
                }`}
              >
                {s.done ? "✓" : s.n}
              </span>
              <span
                className={
                  s.done
                    ? "text-text-muted line-through decoration-success/40"
                    : i === activeStepIndex
                      ? "text-text font-medium"
                      : "text-text-subtle group-hover:text-text-muted"
                }
              >
                {s.label}
              </span>
              {i < steps.length - 1 && <span className="text-border">/</span>}
            </Link>
          ))}
        </div>

        {/* Next-step CTA */}
        <Card className="p-5">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="min-w-0">
              <div className="text-xs font-medium uppercase tracking-wide text-text-subtle">
                Next step · {activeStep.n}
              </div>
              <div className="mt-1 text-base font-medium text-text">
                {activeStepIndex < 0
                  ? "All steps complete — review findings or run another test."
                  : activeStep.label === "Ingest"
                    ? "File the required extracts for this test."
                    : activeStep.label === "Map"
                      ? "Map detected columns to the canonical schema."
                      : activeStep.label === "Test"
                        ? "Run the rule engine against the filed extracts."
                        : "Review and accept the drafted findings."}
              </div>
            </div>
            <Link href={`/engagements/${engagementId}/${activeStep.href}`}>
              <Button>
                {activeStepIndex < 0
                  ? "Review findings"
                  : activeStep.label === "Ingest"
                    ? "Go to extracts"
                    : activeStep.label === "Map"
                      ? "Map columns"
                      : activeStep.label === "Test"
                        ? "Run test"
                        : "Review findings"}
              </Button>
            </Link>
          </div>
        </Card>

        <p className="mt-4 text-2xs text-text-subtle">
          {extracts.length} extract(s) filed for this engagement · deterministic rule engine · LLM narrative drafted per finding
        </p>
      </div>
    </div>
  );
}