interface StatCardProps {
  label: string;
  value: string | number;
  tone?: "default" | "success" | "warning" | "danger";
  hint?: string;
}

const toneMap = {
  default: "text-text",
  success: "text-success",
  warning: "text-warning",
  danger: "text-danger",
};

export function StatCard({ label, value, tone = "default", hint }: StatCardProps) {
  return (
    <div className="rounded-lg border border-border bg-surface px-4 py-3.5 shadow-xs">
      <div className="text-xs font-medium text-text-muted">{label}</div>
      <div className={`mt-1 text-2xl font-semibold tracking-tight tabular-nums ${toneMap[tone]}`}>
        {value}
      </div>
      {hint && <div className="mt-0.5 text-2xs text-text-subtle">{hint}</div>}
    </div>
  );
}