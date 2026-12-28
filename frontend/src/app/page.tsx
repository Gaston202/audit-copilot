"use client";

import { useAppData } from "@/providers/AppDataContext";
import { EngagementList } from "@/components/EngagementList";

export default function Page() {
  const { engagements, healthDown, health } = useAppData();
  // Loading until the first engagement list fetch resolves (and not a hard
  // backend-down — that surfaces its own empty state).
  const loading = engagements.length === 0 && !healthDown && !health;
  return (
    <div className="px-6 lg:px-10 py-8 max-w-[80rem] mx-auto">
      <div className="mb-6">
        <h1 className="text-2xl font-semibold tracking-tight text-text">Engagements</h1>
        <p className="mt-1 text-sm text-text-muted">
          Each engagement is a self-contained working-paper file scoped to one client and audit period.
        </p>
      </div>
      <EngagementList engagements={engagements} loading={loading} />
    </div>
  );
}