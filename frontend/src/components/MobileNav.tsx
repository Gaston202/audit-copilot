"use client";

import { useEffect } from "react";
import { X, Plus } from "lucide-react";
import { useOverlay } from "@/providers/OverlayProvider";
import { Button } from "@/components/ui/Button";
import { NewEngagementDialog } from "./NewEngagementDialog";
import { HealthBadge } from "./HealthBadge";
import { SidebarContent } from "./SidebarContent";

// Slide-in navigation drawer for <lg screens. The desktop <Sidebar> is hidden
// below lg, so this drawer (toggled from the TopBar hamburger) is the only nav
// on mobile. Reuses <SidebarContent> so the two stay in sync.
export function MobileNav() {
  const { navOpen, setNavOpen } = useOverlay();

  // Lock body scroll while open + close on Escape.
  useEffect(() => {
    if (!navOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setNavOpen(false);
    };
    document.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [navOpen, setNavOpen]);

  if (!navOpen) return null;

  return (
    <div className="lg:hidden fixed inset-0 z-50" role="dialog" aria-modal="true" aria-label="Navigation">
      {/* Scrim */}
      <button
        type="button"
        aria-label="Close navigation"
        className="absolute inset-0 bg-black/40 animate-fade-in"
        onClick={() => setNavOpen(false)}
      />
      {/* Panel */}
      <div className="absolute left-0 top-0 h-full w-72 max-w-[85vw] flex flex-col bg-surface border-r border-border shadow-lg animate-slide-in-left">
        <div className="flex items-center justify-between px-4 h-14 border-b border-border">
          <div className="flex items-center gap-2">
            <span aria-hidden className="h-4 w-4 rounded-[3px] bg-accent" />
            <span className="text-base font-semibold tracking-tight text-text">ITGC</span>
            <span className="text-2xs font-mono uppercase tracking-widest text-text-subtle">Case File</span>
          </div>
          <button
            type="button"
            onClick={() => setNavOpen(false)}
            className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 hover:text-text"
            aria-label="Close navigation"
          >
            <X size={18} />
          </button>
        </div>

        <SidebarContent onNavigate={() => setNavOpen(false)} />

        <div className="border-t border-border px-3 py-2.5 space-y-2">
          <HealthBadge />
          <NewEngagementDialog
            trigger={
              <Button variant="secondary" size="sm" icon={<Plus size={14} />} className="w-full">
                New engagement
              </Button>
            }
          />
        </div>
      </div>
    </div>
  );
}