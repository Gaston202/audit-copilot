import { type ReactNode } from "react";

interface SectionHeaderProps {
  number?: string;
  label: string;
  description?: string;
  action?: ReactNode;
  className?: string;
}

export function SectionHeader({ number, label, description, action, className = "" }: SectionHeaderProps) {
  return (
    <div className={`flex items-start justify-between gap-4 mb-3 ${className}`}>
      <div className="min-w-0">
        <div className="flex items-center gap-2">
          {number && (
            <span className="text-2xs font-mono font-medium text-text-subtle tabular-nums">{number}</span>
          )}
          <h3 className="text-sm font-semibold text-text">{label}</h3>
        </div>
        {description && <p className="mt-1 text-sm text-text-muted leading-relaxed">{description}</p>}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}