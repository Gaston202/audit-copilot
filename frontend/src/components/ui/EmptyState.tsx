import { type ReactNode } from "react";
import { Button, type ButtonProps } from "./Button";

interface EmptyStateProps {
  title: string;
  message?: string;
  icon?: ReactNode;
  action?: {
    label: string;
    onClick: ButtonProps["onClick"];
    loading?: boolean;
    variant?: ButtonProps["variant"];
  };
  variant?: "card" | "page";
  className?: string;
}

export function EmptyState({ title, message, icon, action, variant = "card", className = "" }: EmptyStateProps) {
  const base =
    variant === "page"
      ? "rounded-lg border border-dashed border-border bg-surface px-6 py-14 text-center"
      : "rounded-lg border border-dashed border-border bg-surface-2 px-6 py-10 text-center";
  return (
    <div className={`${base} ${className}`} role="status">
      {icon && (
        <div className="mx-auto mb-3 flex h-10 w-10 items-center justify-center rounded-lg bg-surface-3 text-text-muted">
          {icon}
        </div>
      )}
      <p className="text-base font-medium text-text">{title}</p>
      {message && <p className="mt-1.5 text-sm text-text-muted max-w-md mx-auto leading-relaxed">{message}</p>}
      {action && (
        <Button
          onClick={action.onClick}
          loading={action.loading}
          variant={action.variant ?? "secondary"}
          className="mt-5"
        >
          {action.label}
        </Button>
      )}
    </div>
  );
}