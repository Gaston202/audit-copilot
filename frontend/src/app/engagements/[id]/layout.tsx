"use client";

import { useEffect } from "react";
import { useParams } from "next/navigation";
import { useAppData } from "@/providers/AppDataContext";
import { Skeleton } from "@/components/ui/Skeleton";

export default function EngagementLayout({ children }: { children: React.ReactNode }) {
  const params = useParams<{ id: string }>();
  const { setEngagementId, engagements } = useAppData();

  useEffect(() => {
    if (params?.id) setEngagementId(params.id);
  }, [params?.id, setEngagementId]);

  const exists = engagements.some((e) => e.id === params?.id);
  const loading = engagements.length === 0;

  if (!exists) {
    if (loading) {
      return (
        <div className="px-6 lg:px-10 pt-8 pb-6">
          <Skeleton className="h-7 w-48 mb-3" />
          <Skeleton className="h-9 w-64 mb-2" />
          <div className="flex gap-4">
            <Skeleton className="h-4 w-24" />
            <Skeleton className="h-4 w-32" />
          </div>
        </div>
      );
    }
    return (
      <div className="px-6 lg:px-10 py-12">
        <p className="text-sm text-text-muted">
          Engagement not found. It may have been removed.
        </p>
      </div>
    );
  }

  // While the engagement-scoped data (extracts/exceptions/findings) is still
  // loading after the engagement is known, show content skeletons so the page
  // doesn't pop blank-then-full.
  return <>{children}</>;
}