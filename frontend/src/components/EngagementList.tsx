"use client";

import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { FolderPlus, Search } from "lucide-react";
import type { Engagement } from "@/lib/types";
import { useAppData } from "@/providers/AppDataContext";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { Skeleton } from "@/components/ui/Skeleton";
import { NewEngagementDialog } from "./NewEngagementDialog";

export function EngagementList({
  engagements,
  loading = false,
}: {
  engagements: Engagement[];
  loading?: boolean;
}) {
  const { setEngagementId } = useAppData();
  const router = useRouter();
  const [query, setQuery] = useState("");

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return engagements;
    return engagements.filter(
      (e) =>
        e.client_label.toLowerCase().includes(q) ||
        (e.auditor ?? "").toLowerCase().includes(q) ||
        (e.period ?? "").toLowerCase().includes(q),
    );
  }, [engagements, query]);

  function open(eng: Engagement) {
    setEngagementId(eng.id);
    router.push(`/engagements/${eng.id}`);
  }

  if (loading) {
    return (
      <div className="overflow-hidden rounded-lg border border-border bg-surface">
        <div className="flex items-center border-b border-border bg-surface-2 px-4 py-2.5">
          <div className="flex-1 text-2xs font-semibold uppercase tracking-wide text-text-subtle">Client</div>
          <div className="w-28 text-2xs font-semibold uppercase tracking-wide text-text-subtle">Period</div>
          <div className="w-40 text-2xs font-semibold uppercase tracking-wide text-text-subtle">Auditor</div>
          <div className="w-28 text-right text-2xs font-semibold uppercase tracking-wide text-text-subtle">Filed</div>
        </div>
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="flex items-center border-b border-border last:border-b-0 px-4 py-3">
            <div className="flex-1 min-w-0 space-y-1.5">
              <Skeleton className="h-4 w-40" />
              <Skeleton className="h-3 w-24" />
            </div>
            <div className="w-28"><Skeleton className="h-4 w-16" /></div>
            <div className="w-40"><Skeleton className="h-4 w-28" /></div>
            <div className="w-28 flex justify-end"><Skeleton className="h-4 w-16" /></div>
          </div>
        ))}
      </div>
    );
  }

  if (engagements.length === 0) {
    return (
      <EmptyState
        variant="page"
        icon={<FolderPlus size={20} />}
        title="No engagements yet"
        message="Create your first engagement to start uploading extracts, running ITGC tests and drafting findings."
      />
    );
  }

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div className="relative flex-1 min-w-[220px] max-w-md">
          <Search size={15} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-text-subtle" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search engagements…"
            aria-label="Search engagements"
            className="h-9 w-full rounded-md border border-border bg-surface pl-8 pr-3 text-sm placeholder:text-text-subtle focus:outline-none focus:border-text-muted focus:ring-2 focus:ring-ring/30"
          />
        </div>
        <NewEngagementDialog trigger={<Button size="sm">New engagement</Button>} />
      </div>

      <div className="overflow-hidden rounded-lg border border-border bg-surface">
        <div className="flex items-center border-b border-border bg-surface-2 px-4 py-2.5">
          <div className="flex-1 text-2xs font-semibold uppercase tracking-wide text-text-subtle">Client</div>
          <div className="w-28 text-2xs font-semibold uppercase tracking-wide text-text-subtle">Period</div>
          <div className="w-40 text-2xs font-semibold uppercase tracking-wide text-text-subtle">Auditor</div>
          <div className="w-28 text-right text-2xs font-semibold uppercase tracking-wide text-text-subtle">Filed</div>
        </div>
        {filtered.length === 0 ? (
          <div className="px-4 py-10 text-center text-sm text-text-subtle">No matches</div>
        ) : (
          filtered.map((eng) => {
            const created = new Date(eng.created_at).toLocaleDateString("en-GB", {
              day: "2-digit",
              month: "short",
              year: "numeric",
            });
            return (
              <button
                key={eng.id}
                type="button"
                onClick={() => open(eng)}
                className="flex w-full items-center border-b border-border last:border-b-0 px-4 py-3 text-left transition-colors duration-fast hover:bg-surface-2 focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
              >
                <div className="flex-1 min-w-0">
                  <div className="text-sm font-medium text-text truncate">{eng.client_label}</div>
                  <div className="text-2xs font-mono text-text-subtle truncate">{eng.id}</div>
                </div>
                <div className="w-28 text-sm text-text-muted truncate">{eng.period ?? "—"}</div>
                <div className="w-40 text-sm text-text-muted truncate">{eng.auditor ?? "—"}</div>
                <div className="w-28 text-right text-sm text-text-muted">{created}</div>
              </button>
            );
          })
        )}
      </div>
    </div>
  );
}