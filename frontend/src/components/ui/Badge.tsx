import type { Severity, FindingStatus } from "@/lib/types";

export type BadgeTone = "default" | "success" | "warning" | "danger" | "info" | "muted";

interface BadgeProps {
  children: React.ReactNode;
  tone?: BadgeTone;
  className?: string;
  dot?: boolean;
}

const toneMap: Record<BadgeTone, string> = {
  default: "border-border text-text bg-surface-2",
  success: "border-success/30 text-success bg-success-subtle",
  warning: "border-warning/30 text-warning bg-warning-subtle",
  danger: "border-danger/30 text-danger bg-danger-subtle",
  info: "border-info/30 text-info bg-info-subtle",
  muted: "border-border text-text-subtle bg-transparent",
};

const dotColor: Record<BadgeTone, string> = {
  default: "bg-text-muted",
  success: "bg-success",
  warning: "bg-warning",
  danger: "bg-danger",
  info: "bg-info",
  muted: "bg-text-subtle",
};

export function Badge({ children, tone = "default", className = "", dot = false }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md border text-2xs font-medium ${toneMap[tone]} ${className}`}
    >
      {dot && <span className={`h-1.5 w-1.5 rounded-full ${dotColor[tone]}`} aria-hidden="true" />}
      {children}
    </span>
  );
}

export function SeverityBadge({ severity }: { severity: Severity }) {
  const tone: BadgeTone =
    severity === "High" ? "danger" : severity === "Medium" ? "warning" : "info";
  return <Badge tone={tone} dot>{severity}</Badge>;
}

export function FindingStatusBadge({ status }: { status: FindingStatus }) {
  const tone: BadgeTone =
    status === "accepted" ? "success" : status === "rejected" ? "danger" : "muted";
  const label = status === "draft" ? "Draft" : status === "accepted" ? "Accepted" : "Rejected";
  return <Badge tone={tone} dot>{label}</Badge>;
}

// Status dot for health/online indicators. Colour alone never carries
// meaning: pair with a visible text label (the dot is then decorative).
export function StatusDot({ ok, label }: { ok: boolean; label?: string }) {
  return (
    <span
      className="inline-block h-2 w-2 rounded-full"
      style={{ background: ok ? "rgb(var(--success))" : "rgb(var(--danger))" }}
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      title={label}
    />
  );
}