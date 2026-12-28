"use client";

import { useRef, useState, useMemo } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { UploadCloud, FileCheck2, Loader2 } from "lucide-react";
import type { ExtractRequirement } from "@/lib/tests";
import type { ExtractPreview as Preview, Extract } from "@/lib/types";
import { uploadExtract, saveMapping } from "@/lib/api";
import { useOverlay } from "@/providers/OverlayProvider";
import { useToast } from "@/components/ToastProvider";
import { Button } from "./ui/Button";
import { Card, CardHeader, CardBody } from "./ui/Card";
import { Badge } from "./ui/Badge";
import { Alert } from "./ui/Alert";

type ExistingExtract = Extract | null;

interface Props {
  engagementId: string;
  requirement: ExtractRequirement;
  index: number;
  existing: ExistingExtract;
  requiredCanonical: string[];
  onChanged: () => void;
}

export function ExtractUploader({
  engagementId,
  requirement,
  index,
  existing,
  requiredCanonical,
  onChanged,
}: Props) {
  const toast = useToast();
  const { confirm } = useOverlay();
  const [preview, setPreview] = useState<Preview | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [uploading, setUploading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const mapped = existing?.is_mapped ?? false;
  const showEvidence = mapped && !preview;
  const showMapper = preview !== null;
  const showEmpty = !showEvidence && !showMapper;

  const requiredMissing = useMemo(() => {
    if (!preview) return [];
    return requiredCanonical.filter((c) => !mapping[c]);
  }, [preview, requiredCanonical, mapping]);

  async function handleFile(file: File) {
    setError(null);
    setUploading(true);
    try {
      const p = await uploadExtract(
        engagementId,
        requirement.module,
        requirement.source_system,
        file,
      );
      setPreview(p);
      setMapping({});
      toast.push({
        tone: "success",
        title: "Extract uploaded",
        message: `${file.name} — ${p.row_count} rows read.`,
      });
    } catch (e) {
      const message = e instanceof Error ? e.message : "Upload failed";
      setError(message);
      toast.push({ tone: "error", title: "Upload failed", message });
    } finally {
      setUploading(false);
    }
  }

  function onDrop(e: React.DragEvent) {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer.files?.[0];
    if (file) handleFile(file);
  }

  async function saveMappingNow() {
    if (!preview) return;
    if (requiredMissing.length > 0) {
      setError(`Required columns not mapped: ${requiredMissing.join(", ")}`);
      return;
    }
    setError(null);
    setSaving(true);
    try {
      const cleaned: Record<string, string> = {};
      for (const [k, v] of Object.entries(mapping)) {
        if (v) cleaned[k] = v;
      }
      await saveMapping(preview.extract_id, cleaned);
      setPreview(null);
      onChanged();
      toast.push({
        tone: "success",
        title: "Mapping locked",
        message: `${requirement.label} is ready for testing.`,
      });
    } catch (e) {
      const message = e instanceof Error ? e.message : "Could not save mapping";
      setError(message);
      toast.push({ tone: "error", title: "Mapping failed", message });
    } finally {
      setSaving(false);
    }
  }

  async function resetToUpload() {
    if (mapped) {
      const ok = await confirm({
        title: "Replace extract?",
        message: "The current file and its mapping will be cleared.",
        confirmLabel: "Replace",
        tone: "danger",
      });
      if (!ok) return;
    }
    setPreview(null);
    setMapping({});
    setError(null);
  }

  const status = showEvidence ? "ready" : showMapper ? "mapping" : "empty";
  const statusBadge =
    status === "ready" ? (
      <Badge tone="success" dot>In evidence</Badge>
    ) : status === "mapping" ? (
      <Badge tone="warning" dot>Awaiting mapping</Badge>
    ) : (
      <Badge tone="muted">Not filed</Badge>
    );

  return (
    <Card className="overflow-hidden">
      <CardHeader action={statusBadge}>
        <div className="flex items-center gap-3">
          <span className="text-2xs font-mono font-medium uppercase tracking-wide text-text-subtle">
            Exhibit {String.fromCharCode(65 + index)}
          </span>
          <span className="text-sm text-text">{requirement.label}</span>
        </div>
      </CardHeader>

      <CardBody className="pt-4">
        <p className="text-sm text-text-muted leading-relaxed mb-4">{requirement.hint}</p>

        <AnimatePresence mode="wait">
          {showEmpty && (
            <motion.div key="empty" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
              <div
                role="button"
                tabIndex={0}
                aria-label={`File an extract for ${requirement.label}: drop a CSV or XLSX file, or activate to choose a file`}
                aria-busy={uploading}
                className={`flex flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed px-5 py-10 text-center cursor-pointer transition-colors duration-fast ${
                  dragOver
                    ? "border-accent bg-surface-2"
                    : "border-border bg-surface-2 hover:bg-surface-3 hover:border-text-subtle"
                } focus:outline-none focus-visible:ring-2 focus-visible:ring-ring`}
                onClick={() => inputRef.current?.click()}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    inputRef.current?.click();
                  }
                }}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOver(true);
                }}
                onDragLeave={() => setDragOver(false)}
                onDrop={onDrop}
              >
                {uploading ? (
                  <Loader2 size={20} className="animate-spin text-text-muted" />
                ) : (
                  <UploadCloud size={20} className="text-text-subtle" />
                )}
                <div className="text-sm font-medium text-text">
                  {uploading ? "Reading extract…" : "Drop CSV / XLSX or click to file"}
                </div>
                <div className="text-2xs text-text-subtle">Validated locally · SHA-256 hashed · sandboxed</div>
                <input
                  ref={inputRef}
                  type="file"
                  accept=".csv,.xlsx"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) handleFile(f);
                    e.target.value = "";
                  }}
                />
              </div>
            </motion.div>
          )}

          {showMapper && preview && (
            <motion.div key="mapper" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
              <PreviewMeta preview={preview} />
              <div className="h-px bg-border my-4" />
              <div className="text-xs font-semibold uppercase tracking-wide text-text-subtle mb-3">
                Map columns → canonical schema
              </div>

              {requiredMissing.length > 0 && (
                <div className="mb-3">
                  <Alert tone="warning">Required columns still unmapped: {requiredMissing.join(", ")}</Alert>
                </div>
              )}

              <div className="space-y-2.5">
                {Object.entries(preview.canonical_schema).map(([canonical, desc]) => {
                  const required = requiredCanonical.includes(canonical);
                  return (
                    <div
                      key={canonical}
                      className="grid grid-cols-1 sm:grid-cols-[1fr_1fr] gap-2 sm:gap-3 items-start sm:items-center"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-mono text-text">{canonical}</span>
                          {required && <Badge tone="danger">Required</Badge>}
                        </div>
                        <div className="text-2xs text-text-subtle truncate" title={desc}>{desc}</div>
                      </div>
                      <select
                        value={mapping[canonical] ?? ""}
                        onChange={(e) => setMapping((m) => ({ ...m, [canonical]: e.target.value }))}
                        className="field-input h-9"
                      >
                        <option value="">— unmapped —</option>
                        {preview.detected_columns.map((c) => (
                          <option key={c} value={c}>{c}</option>
                        ))}
                      </select>
                    </div>
                  );
                })}
              </div>
              <div className="mt-5 flex flex-wrap items-center gap-3">
                <Button onClick={saveMappingNow} disabled={saving || requiredMissing.length > 0} loading={saving}>
                  Lock mapping
                </Button>
                <Button variant="ghost" onClick={resetToUpload}>Replace file</Button>
              </div>
            </motion.div>
          )}

          {showEvidence && existing && (
            <motion.div key="evidence" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
              <EvidenceCard extract={existing} />
              <div className="mt-4 flex flex-wrap items-center gap-3">
                <Button variant="ghost" onClick={resetToUpload}>Replace extract</Button>
                <Badge tone="success" dot>
                  <span className="inline-flex items-center gap-1">
                    <FileCheck2 size={12} /> Ready for testing
                  </span>
                </Badge>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {error && (
          <div className="mt-4">
            <Alert tone="error" live="assertive">{error}</Alert>
          </div>
        )}
      </CardBody>
    </Card>
  );
}

function PreviewMeta({ preview }: { preview: Preview }) {
  return (
    <div className="flex flex-wrap gap-x-5 gap-y-1 text-2xs font-mono uppercase tracking-wide text-text-muted">
      <span className="text-text">{preview.filename}</span>
      <span>{preview.row_count} rows</span>
      <span className="text-text-subtle break-all">sha {preview.file_hash.slice(0, 14)}…</span>
    </div>
  );
}

function EvidenceCard({ extract }: { extract: Extract }) {
  const mapping = extract.column_mapping ?? {};
  const mappedCount = Object.values(mapping).filter(Boolean).length;
  return (
    <div className="rounded-md border border-border bg-surface-2 px-4 py-3">
      <div className="flex flex-wrap gap-x-5 gap-y-1 text-2xs font-mono uppercase tracking-wide text-text-muted mb-2">
        <span className="text-text">{extract.filename}</span>
        <span>{extract.row_count} rows</span>
        <span>{mappedCount} cols mapped</span>
      </div>
      <div className="text-2xs font-mono text-text-subtle break-all">sha-256 · {extract.file_hash}</div>
    </div>
  );
}