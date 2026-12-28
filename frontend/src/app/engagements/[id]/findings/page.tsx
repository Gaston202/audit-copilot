"use client";

import { useAppData } from "@/providers/AppDataContext";
import { FindingsView } from "@/components/FindingsView";
import { SkeletonRow } from "@/components/ui/Skeleton";
import { SectionHeader } from "@/components/ui/SectionHeader";

export default function FindingsPage() {
  const { currentEngagement, findings, exceptions, findingsByException, health } = useAppData();
  if (!currentEngagement) return null;
  // Findings list loads with the engagement-scoped refresh; show skeletons
  // until the first fetch resolves (no findings yet AND not loaded).
  const loading = findings.length === 0 && exceptions.length === 0 && !health;
  if (loading) {
    return (
      <div className="px-6 lg:px-10 py-8 max-w-[80rem] mx-auto">
        <SectionHeader label="Findings" description="All drafted findings across this engagement." className="mb-4" />
        <div className="rounded-lg border border-border bg-surface overflow-hidden">
          <SkeletonRow cols={5} />
          <SkeletonRow cols={5} />
          <SkeletonRow cols={5} />
          <SkeletonRow cols={5} />
        </div>
      </div>
    );
  }
  return (
    <FindingsView
      engagementId={currentEngagement.id}
      findings={findings}
      exceptions={exceptions}
      findingsByException={findingsByException}
    />
  );
}