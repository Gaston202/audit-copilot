"use client";

import { Button } from "./Button";
import { Dialog } from "./Dialog";

export interface ConfirmOptions {
  title: string;
  message?: string;
  confirmLabel?: string;
  cancelLabel?: string;
  tone?: "default" | "danger";
  onConfirm?: () => void;
}

interface ConfirmDialogProps {
  options: ConfirmOptions | null;
  onDismiss: () => void;
}

export function ConfirmDialog({ options, onDismiss }: ConfirmDialogProps) {
  const open = options !== null;
  return (
    <Dialog
      open={open}
      onClose={onDismiss}
      title={options?.title}
      description={options?.message}
      size="sm"
      footer={
        options && (
          <>
            <Button variant="ghost" onClick={onDismiss}>
              {options.cancelLabel ?? "Cancel"}
            </Button>
            <Button
              variant={options.tone === "danger" ? "danger" : "primary"}
              onClick={() => {
                options.onConfirm?.();
                onDismiss();
              }}
            >
              {options.confirmLabel ?? "Confirm"}
            </Button>
          </>
        )
      }
    >
      {/* description is rendered by Dialog; body intentionally empty */}
      <div className="h-0" />
    </Dialog>
  );
}