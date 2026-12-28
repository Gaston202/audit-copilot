"use client";

import { Plus } from "lucide-react";
import { useOverlay } from "@/providers/OverlayProvider";
import { Button } from "@/components/ui/Button";
import { HealthBadge } from "./HealthBadge";
import { NewEngagementDialog } from "./NewEngagementDialog";
import { SidebarContent } from "./SidebarContent";

// Desktop sidebar — `hidden lg:flex`. The nav body lives in <SidebarContent> so
// the mobile drawer can reuse it verbatim. The footer (command menu, health
// badge, new-engagement) is desktop-only here; the drawer ships its own.
export function Sidebar() {
  const { setPaletteOpen } = useOverlay();

  return (
    <aside className="hidden lg:flex w-60 shrink-0 flex-col border-r border-border bg-surface">
      {/* Wordmark */}
      <div className="flex items-center gap-2 px-4 h-14 border-b border-border">
        <span aria-hidden className="h-4 w-4 rounded-[3px] bg-accent" />
        <span className="text-base font-semibold tracking-tight text-text">ITGC</span>
        <span className="text-2xs font-mono uppercase tracking-widest text-text-subtle">Case File</span>
      </div>

      <SidebarContent />

      {/* Footer */}
      <div className="border-t border-border px-3 py-2.5 space-y-2">
        <button
          type="button"
          onClick={() => setPaletteOpen(true)}
          className="flex w-full items-center justify-between rounded-md border border-border px-2.5 py-1.5 text-2xs text-text-muted hover:bg-surface-2 hover:text-text transition-colors duration-fast"
        >
          <span className="inline-flex items-center gap-1.5">
            Command menu
          </span>
          <span className="kbd">⌘K</span>
        </button>
        <HealthBadge />
        <NewEngagementDialog
          trigger={
            <Button variant="secondary" size="sm" icon={<Plus size={14} />} className="w-full">
              New engagement
            </Button>
          }
        />
      </div>
    </aside>
  );
}