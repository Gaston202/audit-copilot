import { type ReactNode } from "react";
import { AlertTriangle, CheckCircle2, Info, XCircle } from "lucide-react";

export type AlertTone = "error" | "warning" | "success" | "info";

interface AlertProps {
  children: ReactNode;
  tone?: AlertTone;
  title?: string;
  className?: string;
  live?: "polite" | "assertive";
}

const toneMap: Record<AlertTone, string> = {
  error: "border-danger/30 text-danger bg-danger-subtle",
  warning: "border-warning/30 text-warning bg-warning-subtle",
  success: "border-success/30 text-success bg-success-subtle",
  info: "border-info/30 text-info bg-info-subtle",
};

const iconMap = {
  error: XCircle,
  warning: AlertTriangle,
  success: CheckCircle2,
  info: Info,
} as const;

export function Alert({
  children,
  tone = "info",
  title,
  className = "",
  live = "polite",
}: AlertProps) {
  const Icon = iconMap[tone];
  return (
    <div
      role="alert"
      aria-live={live}
      className={`rounded-lg border px-3.5 py-2.5 ${toneMap[tone]} ${className}`}
    >
      <div className="flex items-start gap-2.5">
        <Icon size={15} className="mt-0.5 shrink-0" aria-hidden="true" />
        <div className="flex-1 min-w-0">
          {title && <div className="text-sm font-medium mb-0.5">{title}</div>}
          <div className="text-sm leading-5">{children}</div>
        </div>
      </div>
    </div>
  );
}