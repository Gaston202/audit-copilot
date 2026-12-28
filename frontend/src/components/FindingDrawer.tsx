"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Sparkles, RotateCw, ShieldCheck } from "lucide-react";
import type { ExceptionRow, Finding, RemediationActionType } from "@/lib/types";
import {
  EXCEPTION_CODES,
  EXCEPTION_LABELS,
  REMEDIABLE_EXCEPTION_TYPES,
} from "@/lib/tests";
import { useAppData } from "@/providers/AppDataContext";
import { useOverlay } from "@/providers/OverlayProvider";
import { useToast } from "@/components/ToastProvider";
import { Drawer } from "@/components/ui/Drawer";
import { Button } from "@/components/ui/Button";
import { Badge, SeverityBadge } from "@/components/ui/Badge";
import { Alert } from "@/components/ui/Alert";

const SECTIONS: {
  key: "observation" | "risk" | "root_cause" | "recommendation";
  label: string;
  n: string;
  hint: string;
}[] = [
  { key: "observation", label: "Observation", n: "01", hint: "What was found?" },
  { key: "risk", label: "Risk", n: "02", hint: "Why does it matter?" },
  { key: "root_cause", label: "Root Cause", n: "03", hint: "What allowed it to happen?" },
  { key: "recommendation", label: "Recommendation", n: "04", hint: "What should management do?" },
];

export function FindingDrawer() {
  const {
    exceptions,
    findingsByException,
    drafting,
    draftFinding,
    updateFindingPatch,
    remediateException,
  } = useAppData();
  const { drawerExceptionId, closeException, setDrawerDirty, confirm } = useOverlay();
  const toast = useToast();

  const exception = useMemo(
    () => exceptions.find((e) => e.id === drawerExceptionId) ?? null,
    [exceptions, drawerExceptionId],
  );
  const finding = exception ? findingsByException[exception.id] ?? null : null;

  const [obs, setObs] = useState("");
  const [risk, setRisk] = useState("");
  const [root, setRoot] = useState("");
  const [rec, setRec] = useState("");
  const [aud, setAud] = useState("");
  const [saving, setSaving] = useState(false);
  const [savedFlash, setSavedFlash] = useState(false);
  const dirtyRef = useRef(false);

  useEffect(() => {
    setObs(finding?.observation ?? "");
    setRisk(finding?.risk ?? "");
    setRoot(finding?.root_cause ?? "");
    setRec(finding?.recommendation ?? "");
    setAud(finding?.auditor ?? "");
  }, [finding]);

  const dirty =
    finding &&
    (obs !== (finding.observation ?? "") ||
      risk !== (finding.risk ?? "") ||
      root !== (finding.root_cause ?? "") ||
      rec !== (finding.recommendation ?? "") ||
      aud !== (finding.auditor ?? ""));
  dirtyRef.current = Boolean(dirty);
  useEffect(() => {
    setDrawerDirty(Boolean(dirty));
  }, [dirty, setDrawerDirty]);

  async function requestClose() {
    if (dirtyRef.current) {
      const ok = await confirm({
        title: "Discard unsaved edits?",
        message: "Your changes to this finding will be lost.",
        confirmLabel: "Discard",
        tone: "danger",
      });
      if (!ok) return;
    }
    closeException();
  }

  async function save() {
    if (!finding) return;
    setSaving(true);
    try {
      await updateFindingPatch(finding.id, {
        observation: obs,
        risk,
        root_cause: root,
        recommendation: rec,
        auditor: aud || undefined,
      });
      setSavedFlash(true);
      setTimeout(() => setSavedFlash(false), 1400);
      toast.push({ tone: "success", message: "Finding saved." });
    } finally {
      setSaving(false);
    }
  }

  async function setStatus(status: "accepted" | "rejected") {
    if (!finding) return;
    setSaving(true);
    try {
      await updateFindingPatch(finding.id, {
        observation: obs,
        risk,
        root_cause: root,
        recommendation: rec,
        auditor: aud || undefined,
        status,
      });
      toast.push({
        tone: status === "accepted" ? "success" : "info",
        message: status === "accepted" ? "Finding accepted." : "Finding rejected.",
      });
    } finally {
      setSaving(false);
    }
  }

  async function handleDraft() {
    if (!exception) return;
    try {
      await draftFinding(exception.id);
      toast.push({ tone: "success", message: "Finding drafted by LLM." });
    } catch (e) {
      toast.push({ tone: "error", title: "Draft failed", message: e instanceof Error ? e.message : "Could not generate narrative" });
    }
  }

  // ── Remediation ──────────────────────────────────────────
  const remediationActionType = exception
    ? REMEDIABLE_EXCEPTION_TYPES[exception.exception_type] ?? null
    : null;
  const isRemediable = remediationActionType !== null;
  const remediationLabel =
    remediationActionType === "access_request_ref"
      ? "Access Request form reference"
      : remediationActionType === "justification"
        ? "Business justification"
        : remediationActionType === "evidence_ref"
          ? "Evidence / approval reference"
          : "";
  const remediationPlaceholder =
    remediationActionType === "access_request_ref"
      ? "e.g. ARF-2026-0888"
      : remediationActionType === "evidence_ref"
        ? "e.g. test run TR-1234 / approval ticket CHG-APP-56 / restoration log RT-2026-05-12"
        : "Document the business justification for this access…";

  const [remRef, setRemRef] = useState("");
  const [remReviewer, setRemReviewer] = useState("");
  const [remNote, setRemNote] = useState("");
  const [remediating, setRemediating] = useState(false);

  useEffect(() => {
    setRemRef("");
    setRemReviewer("");
    setRemNote("");
  }, [drawerExceptionId]);

  async function handleRemediate() {
    if (!exception || !remediationActionType) return;
    if (!remRef.trim() || !remReviewer.trim()) {
      toast.push({ tone: "warning", message: "A reference and reviewer are required." });
      return;
    }
    setRemediating(true);
    try {
      await remediateException(exception.id, {
        action_type: remediationActionType as RemediationActionType,
        ref_value: remRef.trim(),
        reviewer: remReviewer.trim(),
        note: remNote.trim() || undefined,
      });
      toast.push({ tone: "success", message: "Exception closed — remediation recorded." });
      closeException();
    } catch (e) {
      toast.push({
        tone: "error",
        title: "Remediation failed",
        message: e instanceof Error ? e.message : "Could not remediate exception",
      });
    } finally {
      setRemediating(false);
    }
  }

  if (!exception) {
    return null;
  }

  const code = EXCEPTION_CODES[exception.exception_type] ?? exception.exception_type;
  const label = EXCEPTION_LABELS[exception.exception_type] ?? exception.exception_type;

  return (
    <Drawer
      open
      onClose={requestClose}
      labelledBy="finding-drawer-title"
      width={480}
      closeOnBackdrop
    >
      {/* Header */}
      <div className="px-6 pt-6 pb-4 border-b border-border">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="text-2xs font-medium uppercase tracking-wide text-text-subtle">
              Control {exception.control_id} · Exception
            </div>
            <div className="text-2xs font-mono uppercase tracking-wide text-text mt-0.5">EXC · {code}</div>
            <h2 id="finding-drawer-title" className="mt-1 text-lg font-semibold tracking-tight text-text leading-tight">
              {label}
            </h2>
            <div className="mt-2">
              <SeverityBadge severity={exception.severity} />
            </div>
          </div>
          <Button variant="ghost" size="sm" onClick={requestClose}>Close</Button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto">
        {/* Evidence */}
        <div className="px-6 py-5 border-b border-border">
          <div className="text-xs font-semibold uppercase tracking-wide text-text-subtle mb-3">Evidence of record</div>
          <div className="space-y-3">
            {Object.entries(exception.evidence_rows).map(([source, row]) => {
              const ref = exception.evidence_refs.find((r) => r.source_system === source);
              return (
                <div key={source} className="rounded-md border border-border bg-surface-2 px-3 py-2.5">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-2xs font-mono uppercase tracking-wide text-text-subtle">Source · {source}</span>
                    {ref && <Badge tone="muted">Row {ref.row_index}</Badge>}
                  </div>
                  <div className="space-y-0.5">
                    {Object.entries(row).map(([k, v]) => (
                      <div key={k} className="grid grid-cols-[110px_1fr] gap-2">
                        <span className="text-2xs font-mono uppercase tracking-wide text-text-subtle truncate" title={k}>{k}</span>
                        <span className="text-xs font-mono text-text truncate" title={v === "" || v === null ? "—" : String(v)}>
                          {v === "" || v === null ? "—" : String(v)}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Finding */}
        <div className="px-6 py-5">
          <div className="flex items-center justify-between mb-4">
            <div className="text-xs font-semibold uppercase tracking-wide text-text-subtle">Finding · four-part</div>
            {finding && (
              <Badge
                tone={finding.status === "accepted" ? "success" : finding.status === "rejected" ? "danger" : "muted"}
                dot
              >
                {finding.status === "draft" ? "Draft" : finding.status === "accepted" ? "Accepted" : "Rejected"}
              </Badge>
            )}
          </div>

          {!finding && (
            <div className="text-center py-8 rounded-md border border-dashed border-border bg-surface-2">
              <p className="text-sm text-text-muted max-w-xs mx-auto">
                No finding drafted yet. Generate a four-part finding with the local LLM, or fill it in manually.
              </p>
              <Button onClick={handleDraft} disabled={drafting} loading={drafting} icon={<Sparkles size={14} />} className="mt-5">
                Draft with LLM
              </Button>
            </div>
          )}

          {finding && (
            <>
              <div className="flex items-center gap-2 mb-4">
                <Badge tone={finding.source === "LLM" ? "info" : "warning"}>
                  {finding.source === "LLM" ? "LLM draft" : "Manual"}
                </Badge>
                {finding.model && <span className="text-2xs text-text-subtle">{finding.model}</span>}
                <button
                  type="button"
                  onClick={handleDraft}
                  disabled={drafting}
                  className="ml-auto inline-flex items-center gap-1 text-2xs font-medium uppercase tracking-wide text-text-subtle hover:text-text disabled:opacity-50"
                >
                  <RotateCw size={11} /> {drafting ? "Drafting…" : "Re-draft"}
                </button>
              </div>

              {finding.source === "manual" && (
                <div className="mb-4">
                  <Alert tone="warning">Ollama unavailable — fields left blank for manual entry.</Alert>
                </div>
              )}

              <div className="space-y-4">
                {SECTIONS.map((s) => {
                  const value = s.key === "observation" ? obs : s.key === "risk" ? risk : s.key === "root_cause" ? root : rec;
                  const setter = s.key === "observation" ? setObs : s.key === "risk" ? setRisk : s.key === "root_cause" ? setRoot : setRec;
                  return (
                    <div key={s.key}>
                      <div className="flex items-baseline gap-2 mb-1.5">
                        <span className="text-2xs font-mono text-text-subtle">{s.n}</span>
                        <span className="text-xs font-semibold uppercase tracking-wide text-text">{s.label}</span>
                        <span className="text-2xs text-text-subtle ml-auto">{s.hint}</span>
                      </div>
                      <textarea
                        className="field-input text-sm"
                        rows={3}
                        value={value}
                        onChange={(e) => setter(e.target.value)}
                      />
                    </div>
                  );
                })}

                <div>
                  <div className="text-xs font-semibold uppercase tracking-wide text-text-subtle mb-1.5">Auditor of record</div>
                  <input className="field-input" value={aud} onChange={(e) => setAud(e.target.value)} placeholder="Name" />
                </div>
              </div>
            </>
          )}
        </div>

        {/* Remediation */}
        <div className="px-6 py-5 border-t border-border">
          <div className="flex items-center justify-between mb-3">
            <div className="text-xs font-semibold uppercase tracking-wide text-text-subtle flex items-center gap-1.5">
              <ShieldCheck size={13} /> Remediation · close exception
            </div>
            {exception.status === "closed" && (
              <Badge tone="success" dot>Closed</Badge>
            )}
          </div>

          {/* Audit trail (always shown if entries exist) */}
          {exception.remediations && exception.remediations.length > 0 && (
            <div className="mb-4 space-y-2">
              {exception.remediations.map((r) => (
                <div key={r.id} className="rounded-md border border-border bg-surface-2 px-3 py-2.5">
                  <div className="flex items-center justify-between mb-1">
                    <Badge
                      tone={
                        r.action_type === "access_request_ref"
                          ? "info"
                          : r.action_type === "evidence_ref"
                            ? "warning"
                            : "muted"
                      }
                    >
                      {r.action_type === "access_request_ref"
                        ? "ARF ref"
                        : r.action_type === "evidence_ref"
                          ? "Evidence ref"
                          : "Justification"}
                    </Badge>
                    <span className="text-2xs text-text-subtle">
                      {new Date(r.created_at).toLocaleString()} · {r.reviewer}
                    </span>
                  </div>
                  <div className="text-xs text-text font-mono break-words">{r.ref_value}</div>
                  {r.note && <div className="text-2xs text-text-muted mt-1">{r.note}</div>}
                </div>
              ))}
            </div>
          )}

          {exception.status === "closed" ? (
            <p className="text-sm text-text-muted">
              This exception has been closed with a documented remediation. The original evidence is retained on the record.
            </p>
          ) : !isRemediable ? (
            <Alert tone="info">
              This exception type ({label}) is not remediable via the after-the-fact flow — correct the source system and re-run the test.
            </Alert>
          ) : (
            <div className="space-y-3">
              <div>
                <div className="text-2xs font-medium uppercase tracking-wide text-text-subtle mb-1">
                  {remediationLabel}
                </div>
                {remediationActionType === "justification" ? (
                  <textarea
                    className="field-input text-sm"
                    rows={3}
                    value={remRef}
                    onChange={(e) => setRemRef(e.target.value)}
                    placeholder={remediationPlaceholder}
                  />
                ) : (
                  <input
                    className="field-input"
                    value={remRef}
                    onChange={(e) => setRemRef(e.target.value)}
                    placeholder={remediationPlaceholder}
                  />
                )}
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <div className="text-2xs font-medium uppercase tracking-wide text-text-subtle mb-1">Reviewer</div>
                  <input
                    className="field-input"
                    value={remReviewer}
                    onChange={(e) => setRemReviewer(e.target.value)}
                    placeholder="Name"
                  />
                </div>
                <div>
                  <div className="text-2xs font-medium uppercase tracking-wide text-text-subtle mb-1">Note (optional)</div>
                  <input
                    className="field-input"
                    value={remNote}
                    onChange={(e) => setRemNote(e.target.value)}
                    placeholder="Context"
                  />
                </div>
              </div>
              <Button
                variant="secondary"
                onClick={handleRemediate}
                disabled={remediating}
                loading={remediating}
                icon={<ShieldCheck size={14} />}
                className="!text-success !border-success/40 hover:!bg-success-subtle"
              >
                Close exception & record
              </Button>
            </div>
          )}
        </div>
      </div>

      {/* Sticky footer */}
      {finding && (
        <div className="border-t border-border px-6 py-4 bg-surface space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <Button onClick={save} disabled={saving || !dirty} loading={saving}>
              {savedFlash ? "Saved ✓" : "Save edits"}
            </Button>
            <Button
              variant="secondary"
              onClick={() => setStatus("accepted")}
              disabled={saving}
              className="!text-success !border-success/40 hover:!bg-success-subtle"
            >
              {dirty ? "Save & accept" : "Accept"}
            </Button>
            <Button
              variant="ghost"
              onClick={() => setStatus("rejected")}
              disabled={saving}
              className="!text-danger !border-danger/40 hover:!bg-danger-subtle"
            >
              {dirty ? "Save & reject" : "Reject"}
            </Button>
          </div>
          {dirty && <Alert tone="warning">Unsaved edits — save or use Save & Accept / Save & Reject.</Alert>}
          <div className="live-region" aria-live="polite" role="status">
            {savedFlash ? "Finding saved." : ""}
          </div>
        </div>
      )}
    </Drawer>
  );
}