"use client";

import { useAppData } from "@/providers/AppDataContext";
import { ExtractsView } from "@/components/ExtractsView";
import { SkeletonCard } from "@/components/ui/Skeleton";

export default function ExtractsPage() {
  const { currentEngagement, selectedControl, slotsForControl, refreshAll, engagementId } = useAppData();
  if (!currentEngagement) {
    // Engagement known to the list but currentEngagement not set yet — show
    // content skeletons instead of a blank page flash.
    return (
      <div className="px-6 lg:px-10 py-8 max-w-[80rem] mx-auto space-y-4">
        <SkeletonCard lines={2} />
        <SkeletonCard lines={3} />
      </div>
    );
  }
  const slots = slotsForControl(selectedControl);
  return (
    <ExtractsView
      engagementId={currentEngagement.id}
      controlId={selectedControl}
      slots={slots}
      onChanged={() => {
        if (engagementId) refreshAll(engagementId);
      }}
    />
  );
}