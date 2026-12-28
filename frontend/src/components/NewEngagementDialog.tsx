"use client";

import { useState, type ReactNode } from "react";
import { useAppData } from "@/providers/AppDataContext";
import { useToast } from "@/components/ToastProvider";
import { Dialog } from "@/components/ui/Dialog";
import { Button } from "@/components/ui/Button";

interface NewEngagementDialogProps {
  trigger: ReactNode;
}

export function NewEngagementDialog({ trigger }: NewEngagementDialogProps) {
  const { createEngagement } = useAppData();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [clientLabel, setClientLabel] = useState("");
  const [period, setPeriod] = useState("");
  const [auditor, setAuditor] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  function reset() {
    setClientLabel("");
    setPeriod("");
    setAuditor("");
    setFormError(null);
  }

  function close() {
    setOpen(false);
    reset();
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!clientLabel.trim()) {
      setFormError("Client label is required.");
      return;
    }
    setSaving(true);
    try {
      const eng = await createEngagement({
        client_label: clientLabel.trim(),
        period: period.trim() || undefined,
        auditor: auditor.trim() || undefined,
      });
      toast.push({
        tone: "success",
        title: "Engagement created",
        message: `${eng?.client_label ?? clientLabel.trim()} is ready.`,
      });
      close();
    } catch (e) {
      toast.push({
        tone: "error",
        title: "Could not create engagement",
        message: e instanceof Error ? e.message : "Unknown error",
      });
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <div onClick={() => setOpen(true)}>{trigger}</div>
      <Dialog
        open={open}
        onClose={close}
        title="New engagement"
        description="An engagement is a self-contained working-paper file: uploads, mappings, runs and findings stay scoped to it."
        size="md"
        footer={
          <>
            <Button variant="ghost" onClick={close} disabled={saving}>
              Cancel
            </Button>
            <Button type="submit" form="new-engagement-form" loading={saving}>
              Create engagement
            </Button>
          </>
        }
      >
        <form id="new-engagement-form" onSubmit={submit} className="space-y-3">
          <Field label="Client label" required>
            <input
              type="text"
              required
              aria-required="true"
              autoComplete="organization"
              placeholder="e.g. Northwind Trading"
              value={clientLabel}
              onChange={(e) => {
                setClientLabel(e.target.value);
                if (formError) setFormError(null);
              }}
              className="field-input"
            />
          </Field>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Field label="Period">
              <input
                type="text"
                autoComplete="off"
                placeholder="FY2026 Q2"
                value={period}
                onChange={(e) => setPeriod(e.target.value)}
                className="field-input"
              />
            </Field>
            <Field label="Auditor">
              <input
                type="text"
                autoComplete="name"
                placeholder="Name of record"
                value={auditor}
                onChange={(e) => setAuditor(e.target.value)}
                className="field-input"
              />
            </Field>
          </div>
          {formError && <p className="text-sm text-danger">{formError}</p>}
        </form>
      </Dialog>
    </>
  );
}

function Field({ label, required, children }: { label: string; required?: boolean; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-xs font-medium text-text-muted">
        {label} {required && <span className="text-danger">*</span>}
      </span>
      {children}
    </label>
  );
}