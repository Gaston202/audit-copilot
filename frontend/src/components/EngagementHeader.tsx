"use client";

import { motion } from "framer-motion";
import { Copy, FileDown, Trash2, ChevronDown } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import type { Engagement } from "@/lib/types";
import {
  downloadExceptionsCsv,
  downloadFindingsCsv,
  downloadFindingsJson,
  downloadReportPdf,
  purgeEngagement,
} from "@/lib/api";
import { useAuth } from "@/providers/AuthContext";
import { useOverlay } from "@/providers/OverlayProvider";
import { useToast } from "@/components/ToastProvider";
import { Badge } from "./ui/Badge";
import { Button } from "./ui/Button";

function ExportMenu({ engagementId }: { engagementId: string }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  const toast = useToast();

  useEffect(() => {
    if (!open) return;
    function onClick(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, [open]);

  async function run(kind: string, fn: () => Promise<void>) {
    setBusy(kind);
    try {
      await fn();
    } catch (e) {
      toast.push({
        tone: "error",
        title: "Export failed",
        message: e instanceof Error ? e.message : "Could not download the export.",
      });
    } finally {
      setBusy(null);
      setOpen(false);
    }
  }

  const items: { label: string; kind: string; fn: () => Promise<void> }[] = [
    { label: "Audit report (PDF)", kind: "pdf", fn: () => downloadReportPdf(engagementId) },
    { label: "Findings (JSON)", kind: "json", fn: () => downloadFindingsJson(engagementId) },
    { label: "Findings (CSV)", kind: "fcsv", fn: () => downloadFindingsCsv(engagementId) },
    { label: "Exceptions (CSV)", kind: "ecsv", fn: () => downloadExceptionsCsv(engagementId) },
  ];

  return (
    <div className="relative" ref={ref}>
      <Button
        variant="secondary"
        size="sm"
        icon={<FileDown size={14} />}
        iconRight={<ChevronDown size={13} />}
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="menu"
        aria-expanded={open}
      >
        Export
      </Button>
      {open && (
        <div
          role="menu"
          className="absolute right-0 mt-1 w-56 rounded-md border border-border bg-surface shadow-md py-1 z-50"
        >
          {items.map((it) => (
            <button
              key={it.kind}
              type="button"
              role="menuitem"
              disabled={busy !== null}
              onClick={() => run(it.kind, it.fn)}
              className="flex w-full items-center gap-2 px-3 py-2 text-sm text-text-muted hover:bg-surface-2 hover:text-text disabled:opacity-50"
            >
              {busy === it.kind ? "Preparing…" : it.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export function EngagementHeader({ engagement }: { engagement: Engagement | null }) {
  const [copied, setCopied] = useState(false);
  const { user } = useAuth();
  const { confirm } = useOverlay();
  const toast = useToast();
  const router = useRouter();
  const [purging, setPurging] = useState(false);

  if (!engagement) {
    return (
      <div className="px-6 lg:px-10 pt-12 pb-8">
        <div className="text-xs font-medium uppercase tracking-wide text-text-subtle">
          No engagement open
        </div>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-text">
          Open a case file to begin testing.
        </h1>
        <p className="mt-2 max-w-xl text-sm text-text-muted leading-relaxed">
          Create or select an engagement from the sidebar. Each engagement is a
          self-contained working-paper file: uploads, mappings, test runs and
          findings stay scoped to it.
        </p>
      </div>
    );
  }

  const created = new Date(engagement.created_at).toLocaleDateString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });

  function copyRef() {
    navigator.clipboard?.writeText(engagement!.id).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1400);
    });
  }

  async function onPurge() {
    const ok = await confirm({
      title: "Purge engagement permanently?",
      message:
        "This irreversibly deletes the engagement and ALL of its evidence — uploads, exceptions, findings and remediations. The action is recorded in the audit trail. This cannot be undone.",
      confirmLabel: "Purge",
      tone: "danger",
    });
    if (!ok) return;
    setPurging(true);
    try {
      await purgeEngagement(engagement!.id);
      toast.push({ tone: "success", title: "Engagement purged", message: "All evidence was deleted." });
      router.replace("/");
    } catch (e) {
      toast.push({
        tone: "error",
        title: "Purge failed",
        message: e instanceof Error ? e.message : "Could not purge the engagement.",
      });
    } finally {
      setPurging(false);
    }
  }

  const isAdmin = user?.role === "admin";

  return (
    <motion.div
      initial={{ opacity: 0, y: -4 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25 }}
      className="px-6 lg:px-10 pt-8 pb-6 border-b border-border"
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium uppercase tracking-wide text-text-subtle">
          Engagement
        </span>
        <Badge tone="success" dot>Filed</Badge>
      </div>
      <div className="mt-2 flex flex-wrap items-start justify-between gap-4">
        <h1 className="text-3xl font-semibold tracking-tight text-text">
          {engagement.client_label}
        </h1>
        <div className="flex items-center gap-2">
          <ExportMenu engagementId={engagement.id} />
          {isAdmin && (
            <Button
              variant="danger"
              size="sm"
              icon={<Trash2 size={14} />}
              onClick={onPurge}
              loading={purging}
            >
              Purge
            </Button>
          )}
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-1.5 text-xs text-text-muted">
        {engagement.period && <span>Period · {engagement.period}</span>}
        {engagement.auditor && <span>Auditor · {engagement.auditor}</span>}
        <span>Filed · {created}</span>
        <button
          type="button"
          onClick={copyRef}
          className="inline-flex items-center gap-1 font-mono text-text-subtle hover:text-text"
          title="Copy engagement reference"
        >
          Ref · {engagement.id.slice(0, 8)}
          <Copy size={12} />
          {copied && <span className="text-success">copied</span>}
        </button>
      </div>
    </motion.div>
  );
}