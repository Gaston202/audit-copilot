import { StatCard } from "@/components/ui/StatCard";

interface StatsBarProps {
  extractsFiled: number;
  extractsMapped: number;
  exceptionsCount: number;
  acceptedFindings: number;
}

export function StatsBar({
  extractsFiled,
  extractsMapped,
  exceptionsCount,
  acceptedFindings,
}: StatsBarProps) {
  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
      <StatCard
        label="Extracts filed"
        value={String(extractsFiled).padStart(2, "0")}
        tone={extractsFiled > 0 ? "success" : "default"}
      />
      <StatCard
        label="Mapped"
        value={`${extractsMapped} / ${extractsFiled}`}
        tone={extractsFiled > 0 && extractsMapped === extractsFiled ? "success" : "warning"}
      />
      <StatCard
        label="Exceptions"
        value={String(exceptionsCount).padStart(2, "0")}
        tone={exceptionsCount > 0 ? "danger" : "default"}
      />
      <StatCard
        label="Accepted findings"
        value={String(acceptedFindings).padStart(2, "0")}
        tone={acceptedFindings > 0 ? "success" : "default"}
      />
    </div>
  );
}