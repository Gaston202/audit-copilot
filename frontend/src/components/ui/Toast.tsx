"use client";

import { motion } from "framer-motion";
import { X } from "lucide-react";
import { Alert, type AlertTone } from "./Alert";

export interface ToastAction {
  label: string;
  onClick: () => void;
}

export interface ToastMessage {
  id: string;
  tone: AlertTone;
  title?: string;
  message: string;
  action?: ToastAction;
}

interface ToastProps {
  toast: ToastMessage;
  onDismiss: (id: string) => void;
}

export function Toast({ toast, onDismiss }: ToastProps) {
  return (
    <motion.div
      initial={{ opacity: 0, y: -8, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, x: 24, scale: 0.98 }}
      transition={{ duration: 0.18 }}
      className="w-[min(92vw,380px)]"
    >
      <div className="rounded-lg border border-border bg-surface shadow-lg">
        <Alert tone={toast.tone} title={toast.title}>
          <div className="flex items-start justify-between gap-3">
            <span className="leading-5">{toast.message}</span>
            <button
              type="button"
              onClick={() => onDismiss(toast.id)}
              className="text-text-subtle hover:text-text shrink-0"
              aria-label="Dismiss notification"
            >
              <X size={14} />
            </button>
          </div>
          {toast.action && (
            <button
              type="button"
              onClick={() => {
                toast.action?.onClick();
                onDismiss(toast.id);
              }}
              className="mt-2 text-2xs font-semibold uppercase tracking-wide text-text hover:text-text-muted"
            >
              {toast.action.label} →
            </button>
          )}
        </Alert>
      </div>
    </motion.div>
  );
}