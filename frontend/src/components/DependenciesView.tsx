"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { FileText, Sparkles, ShieldAlert, Check, X, Save } from "lucide-react";
import type { AiAnalysis, AiAnalysisStatus, DependencyDraft, DependencyKind } from "@/lib/types";
import { analyzeDependency, listDependencies, updateDependency } from "@/lib/api";
import { useToast } from "@/components/ToastProvider";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { EmptyState } from "@/components/ui/EmptyState";
import { SectionHeader } from "@/components/ui/SectionHeader";

const KIND_OPTIONS: { value: DependencyKind; label: string; hint: string }[] = [
  { value: "key_report", label: "Key Report config", hint: "Report logic & parameters" },
  { value: "calcul_auto", label: "Calcul auto", hint: "Automated calculation sheet" },
];

const SECTIONS: { key: keyof Pick<AiAnalysis, "observation" | "risk" | "root_cause" | "recommendation">; label: string; n: string; hint: string }[] = [
  { key: "observation", label: "Observation", n: "01", hint: "What was found?" },
  { key: "risk", label: "Risk", n: "02", hint: "Why does it matter?" },
  { key: "root_cause", label: "Root Cause", n: "03", hint: "What allowed it to happen?" },
  { key: "recommendation", label: "Recommendation", n: "04", hint: "What should management do?" },
];

function statusBadge(status: AiAnalysisStatus) {
  if (status === "accepted") return <Badge tone="success" dot>Accepted</Badge>;
  if (status === "rejected") return <Badge tone="danger" dot>Rejected</Badge>;
  return <Badge tone="muted" dot>Draft</Badge>;
}

interface DraftEditorState {
  observation: string;
  risk: string;
  root_cause: string;
  recommendation: string;
  auditor: string;
}

function editorFrom(a: AiAnalysis | null): DraftEditorState {
  return {
    observation: a?.observation ?? "",
    risk: a?.risk ?? "",
    root_cause: a?.root_cause ?? "",
    recommendation: a?.recommendation ?? "",
    auditor: a?.auditor ?? "",
  };
}

interface DependenciesViewProps {
  engagementId: string;
}

export function DependenciesView({ engagementId }: DependenciesViewProps) {
  const toast = useToast();
  const [items, setItems] = useState<AiAnalysis[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  // upload form
  const [kind, setKind] = useState<DependencyKind>("key_report");
  const [file, setFile] = useState<File | null>(null);
  const [analyzing, setAnalyzing] = useState(false);

  // editor state for the selected review
  const [editor, setEditor] = useState<DraftEditorState>(editorFrom(null));
  const [saving, setSaving] = useState(false);

  const refresh = useCallback(async () => {
    const list = await listDependencies(engagementId);
    setItems(list);
    return list;
  }, [engagementId]);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    refresh()
      .then((list) => {
        if (!alive) return;
        if (list.length && !selectedId) setSelectedId(list[0].id);
      })
      .catch(() => toast.push({ tone: "error", message: "Could not load dependency reviews." }))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [engagementId]);

  const selected = useMemo(
    () => items.find((a) => a.id === selectedId) ?? null,
    [items, selectedId],
  );

  // sync editor when selection changes
  useEffect(() => {
    setEditor(editorFrom(selected));
  }, [selectedId, selected?.updated_at]); // eslint-disable-line react-hooks/exhaustive-deps

  const dirty =
    !!selected &&
    (editor.observation !== (selected.observation ?? "") ||
      editor.risk !== (selected.risk ?? "") ||
      editor.root_cause !== (selected.root_cause ?? "") ||
      editor.recommendation !== (selected.recommendation ?? "") ||
      editor.auditor !== (selected.auditor ?? ""));

  async function handleAnalyze() {
    if (!file) {
      toast.push({ tone: "warning", message: "Choose a document to analyze." });
      return;
    }
    setAnalyzing(true);
    try {
      const draft: DependencyDraft = await analyzeDependency(engagementId, kind, file);
      toast.push({
        tone: draft.source === "LLM" ? "success" : "info",
        title: draft.source === "LLM" ? "AI-assisted draft ready" : "Ollama unavailable — manual draft",
        message:
          draft.source === "LLM"
            ? "Review the four-part analysis and sign off."
            : draft.note ?? "Fields left blank for manual entry.",
      });
      const list = await refresh();
      const created = list.find((a) => a.id === draft.ai_analysis_id);
      if (created) setSelectedId(created.id);
      setFile(null);
    } catch (e) {
      toast.push({ tone: "error", title: "Analysis failed", message: e instanceof Error ? e.message : "Could not analyze document" });
    } finally {
      setAnalyzing(false);
    }
  }

  function patchEditor(field: keyof DraftEditorState, value: string) {
    setEditor((prev) => ({ ...prev, [field]: value }));
  }

  async function persist(status?: AiAnalysisStatus) {
    if (!selected) return;
    if ((status === "accepted" || status === "rejected") && !editor.auditor.trim()) {
      toast.push({ tone: "warning", message: "Auditor of record is required to sign off." });
      return;
    }
    setSaving(true);
    try {
      const updated = await updateDependency(selected.id, {
        observation: editor.observation,
        risk: editor.risk,
        root_cause: editor.root_cause,
        recommendation: editor.recommendation,
        auditor: editor.auditor || undefined,
        status,
      });
      setItems((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));
      setEditor(editorFrom(updated));
      toast.push({
        tone: status === "accepted" ? "success" : status === "rejected" ? "info" : "success",
        message:
          status === "accepted"
            ? "Dependency review accepted."
            : status === "rejected"
              ? "Dependency review rejected."
              : "Edits saved.",
      });
    } catch (e) {
      toast.push({ tone: "error", message: e instanceof Error ? e.message : "Could not save review" });
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="px-6 lg:px-10 py-8 max-w-[80rem] mx-auto">
      <SectionHeader
        label="IT Dependencies · AI-assisted review"
        description="Upload a Key Report configuration or an automated-calculation document. The local LLM flags undocumented logic, missing controls, and unvalidated inputs. The output is AI-assisted — it requires explicit auditor sign-off before it appears in the final report (FR-4.1/4.2/4.4)."
        className="mb-4"
      />

      {/* AI-assisted banner */}
      <div className="mb-5">
        <Alert tone="warning" title="AI-assisted analysis — requires auditor sign-off">
          The four-part draft below is generated by a language model and is <strong>not</strong> a
          deterministic test result. An auditor must review, edit if needed, and explicitly accept
          or reject it before it is included in the engagement report.
        </Alert>
      </div>

      {/* Upload form */}
      <Card className="px-5 py-4 mb-6">
        <div className="grid sm:grid-cols-[auto_1fr_auto] gap-3 items-end">
          <div>
            <div className="text-2xs font-medium uppercase tracking-wide text-text-subtle mb-1.5">Document type</div>
            <div className="flex gap-1.5">
              {KIND_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setKind(opt.value)}
                  title={opt.hint}
                  className={`rounded-md border px-3 py-1.5 text-sm transition-colors ${
                    kind === opt.value
                      ? "border-accent bg-accent text-accent-fg"
                      : "border-border bg-surface text-text-muted hover:bg-surface-2"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>
          <div>
            <div className="text-2xs font-medium uppercase tracking-wide text-text-subtle mb-1.5">Document</div>
            <input
              type="file"
              accept=".txt,.md,.pdf"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="field-input text-sm"
            />
            {file && (
              <div className="mt-1 text-2xs text-text-subtle truncate">
                {file.name} · {(file.size / 1024).toFixed(1)} KB
              </div>
            )}
          </div>
          <Button onClick={handleAnalyze} disabled={analyzing || !file} loading={analyzing} icon={<Sparkles size={14} />}>
            {analyzing ? "Analyzing…" : "Analyze document"}
          </Button>
        </div>
      </Card>

      <div className="grid lg:grid-cols-[16rem_1fr] gap-6">
        {/* List */}
        <div>
          <div className="text-xs font-semibold uppercase tracking-wide text-text-subtle mb-2">
            Reviews {loading ? "" : `(${items.length})`}
          </div>
          {items.length === 0 ? (
            !loading && (
              <EmptyState
                variant="card"
                icon={<FileText size={16} />}
                title="No reviews yet"
                message="Upload a dependency document to draft the first review."
              />
            )
          ) : (
            <ul className="space-y-1.5">
              {items.map((a) => (
                <li key={a.id}>
                  <button
                    type="button"
                    onClick={() => setSelectedId(a.id)}
                    className={`w-full text-left rounded-md border px-3 py-2 transition-colors ${
                      selectedId === a.id
                        ? "border-accent bg-surface-2"
                        : "border-border bg-surface hover:bg-surface-2"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm text-text truncate">{a.document_filename}</span>
                      {statusBadge(a.status)}
                    </div>
                    <div className="mt-1 text-2xs text-text-subtle">
                      {KIND_OPTIONS.find((o) => o.value === a.kind)?.label ?? a.kind} ·{" "}
                      {new Date(a.updated_at).toLocaleDateString("en-GB", { day: "2-digit", month: "short" })}
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Editor */}
        <div>
          {!selected ? (
            <EmptyState
              variant="card"
              icon={<ShieldAlert size={18} />}
              title="Select a review"
              message="Pick a document review on the left, or upload a new document to draft one."
            />
          ) : (
            <Card className="px-5 py-5">
              <div className="flex items-start justify-between gap-4 mb-4">
                <div className="min-w-0">
                  <div className="text-2xs font-mono uppercase tracking-wide text-text-subtle">
                    {KIND_OPTIONS.find((o) => o.value === selected.kind)?.label ?? selected.kind}
                  </div>
                  <h3 className="mt-0.5 text-base font-semibold text-text truncate">{selected.document_filename}</h3>
                  <div className="mt-2 flex items-center gap-2">
                    <Badge tone={selected.source === "LLM" ? "info" : "warning"}>
                      {selected.source === "LLM" ? "LLM draft" : "Manual"}
                    </Badge>
                    {selected.model && <span className="text-2xs text-text-subtle">{selected.model}</span>}
                    {statusBadge(selected.status)}
                  </div>
                </div>
              </div>

              {selected.source === "manual" && (
                <div className="mb-4">
                  <Alert tone="warning">Ollama unavailable — fields left blank for manual entry.</Alert>
                </div>
              )}

              <div className="space-y-4">
                {SECTIONS.map((s) => (
                  <div key={s.key}>
                    <div className="flex items-baseline gap-2 mb-1.5">
                      <span className="text-2xs font-mono text-text-subtle">{s.n}</span>
                      <span className="text-xs font-semibold uppercase tracking-wide text-text">{s.label}</span>
                      <span className="text-2xs text-text-subtle ml-auto">{s.hint}</span>
                    </div>
                    <textarea
                      className="field-input text-sm"
                      rows={3}
                      value={editor[s.key]}
                      onChange={(e) => patchEditor(s.key, e.target.value)}
                    />
                  </div>
                ))}
                <div>
                  <div className="text-xs font-semibold uppercase tracking-wide text-text-subtle mb-1.5">Auditor of record</div>
                  <input
                    className="field-input"
                    value={editor.auditor}
                    onChange={(e) => patchEditor("auditor", e.target.value)}
                    placeholder="Required to sign off"
                  />
                </div>
              </div>

              <div className="mt-5 flex flex-wrap items-center gap-2">
                <Button onClick={() => persist()} disabled={saving || !dirty} loading={saving} icon={<Save size={14} />}>
                  Save edits
                </Button>
                <Button
                  variant="secondary"
                  onClick={() => persist("accepted")}
                  disabled={saving}
                  icon={<Check size={14} />}
                  className="!text-success !border-success/40 hover:!bg-success-subtle"
                >
                  {dirty ? "Save & accept" : "Accept"}
                </Button>
                <Button
                  variant="ghost"
                  onClick={() => persist("rejected")}
                  disabled={saving}
                  icon={<X size={14} />}
                  className="!text-danger !border-danger/40 hover:!bg-danger-subtle"
                >
                  {dirty ? "Save & reject" : "Reject"}
                </Button>
              </div>
              {dirty && <div className="mt-3"><Alert tone="warning">Unsaved edits — save or use Save & Accept / Save & Reject.</Alert></div>}
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}