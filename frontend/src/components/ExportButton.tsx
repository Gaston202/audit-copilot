"use client";

import { Printer } from "lucide-react";
import type { ExceptionRow, Finding } from "@/lib/types";
import { EXCEPTION_CODES, EXCEPTION_LABELS } from "@/lib/tests";
import { Button } from "@/components/ui/Button";

interface ExportButtonProps {
  findings: Finding[];
  exceptionsById: Record<string, ExceptionRow>;
}

export function ExportButton({ findings, exceptionsById }: ExportButtonProps) {
  function print() {
    window.print();
  }

  return (
    <>
      <Button variant="secondary" size="sm" icon={<Printer size={14} />} onClick={print} className="no-print">
        Export
      </Button>
      <div className="print-only">
        <h1>ITGC Findings Report</h1>
        <p>Generated {new Date().toLocaleString()}</p>
        {findings.map((f) => {
          const exc = exceptionsById[f.exception_id];
          const code = exc ? (EXCEPTION_CODES[exc.exception_type] ?? exc.exception_type) : "—";
          const label = exc ? (EXCEPTION_LABELS[exc.exception_type] ?? exc.exception_type) : "—";
          return (
            <section key={f.id} style={{ marginBottom: "1.5rem", pageBreakInside: "avoid" }}>
              <h2>{label} — {code}</h2>
              <p><strong>Status:</strong> {f.status} · <strong>Auditor:</strong> {f.auditor ?? "—"} · <strong>Source:</strong> {f.source}</p>
              <h3>Observation</h3>
              <p>{f.observation}</p>
              <h3>Risk</h3>
              <p>{f.risk}</p>
              <h3>Root Cause</h3>
              <p>{f.root_cause}</p>
              <h3>Recommendation</h3>
              <p>{f.recommendation}</p>
            </section>
          );
        })}
      </div>
    </>
  );
}