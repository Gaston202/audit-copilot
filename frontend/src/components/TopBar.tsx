"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Sun, Moon, Menu, ChevronRight, LogOut } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useAppData } from "@/providers/AppDataContext";
import { useAuth } from "@/providers/AuthContext";
import { useOverlay } from "@/providers/OverlayProvider";
import { useTheme } from "@/components/ThemeProvider";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { NewEngagementDialog } from "./NewEngagementDialog";

function UserMenu() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function onClick(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, [open]);

  if (!user) return null;
  const initials = user.full_name
    .split(" ")
    .map((p) => p[0])
    .filter(Boolean)
    .slice(0, 2)
    .join("")
    .toUpperCase();

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex items-center gap-2 rounded-md px-1.5 py-1 hover:bg-surface-2"
        aria-haspopup="menu"
        aria-expanded={open}
      >
        <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-accent text-accent-fg text-2xs font-semibold">
          {initials}
        </span>
        <span className="hidden sm:inline text-sm text-text-muted">{user.full_name}</span>
      </button>
      {open && (
        <div
          role="menu"
          className="absolute right-0 mt-1 w-56 rounded-md border border-border bg-surface shadow-md py-1 z-50"
        >
          <div className="px-3 py-2 border-b border-border">
            <div className="text-sm font-medium text-text">{user.full_name}</div>
            <div className="text-xs text-text-subtle truncate">{user.email}</div>
            <div className="mt-1.5">
              <Badge tone="muted" dot>
                {user.role}
              </Badge>
            </div>
          </div>
          <button
            type="button"
            role="menuitem"
            onClick={logout}
            className="flex w-full items-center gap-2 px-3 py-2 text-sm text-text-muted hover:bg-surface-2 hover:text-text"
          >
            <LogOut size={14} />
            Sign out
          </button>
        </div>
      )}
    </div>
  );
}

export function TopBar() {
  const pathname = usePathname();
  const { currentEngagement, allMappedForControl, selectedControl, runTestForControl, running } =
    useAppData();
  const { setPaletteOpen, setShortcutsOpen, setNavOpen } = useOverlay();
  const { theme, toggleTheme } = useTheme();

  const crumbs: { label: string; href?: string }[] = [{ label: "Engagements", href: "/" }];
  if (currentEngagement) {
    crumbs.push({ label: currentEngagement.client_label, href: `/engagements/${currentEngagement.id}` });
    if (pathname.includes("/extracts")) crumbs.push({ label: "Extracts" });
    else if (pathname.includes("/runs")) crumbs.push({ label: `Run · test ${selectedControl}` });
    else if (pathname.includes("/findings")) crumbs.push({ label: "Findings" });
  } else if (pathname !== "/") {
    crumbs.push({ label: "Overview" });
  }

  const showRun = !!currentEngagement && pathname.includes("/runs");
  const canRun = allMappedForControl(selectedControl);

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-border bg-surface/80 backdrop-blur px-4 sm:px-6">
      <button
        type="button"
        className="lg:hidden -ml-1 rounded-md p-1.5 text-text-muted hover:bg-surface-2 hover:text-text"
        aria-label="Open navigation"
        onClick={() => setNavOpen(true)}
      >
        <Menu size={18} />
      </button>

      {/* Breadcrumb */}
      <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-sm min-w-0">
        {crumbs.map((c, i) => (
          <span key={i} className="flex items-center gap-1.5 min-w-0">
            {i > 0 && <ChevronRight size={13} className="text-text-subtle shrink-0" />}
            {c.href ? (
              <Link href={c.href} className="text-text-muted hover:text-text truncate">
                {c.label}
              </Link>
            ) : (
              <span className="text-text font-medium truncate">{c.label}</span>
            )}
          </span>
        ))}
      </nav>

      <div className="ml-auto flex items-center gap-2">
        <button
          type="button"
          onClick={() => setPaletteOpen(true)}
          className="hidden sm:flex items-center gap-2 rounded-md border border-border px-2.5 py-1.5 text-2xs text-text-subtle hover:bg-surface-2 hover:text-text-muted transition-colors duration-fast"
        >
          Search
          <span className="kbd">⌘K</span>
        </button>

        {showRun && (
          <Button
            size="sm"
            onClick={() => runTestForControl(selectedControl)}
            disabled={!canRun || running}
            loading={running}
            title={canRun ? undefined : "Map all required extracts to enable the run"}
          >
            Run test
          </Button>
        )}

        <button
          type="button"
          onClick={() => setShortcutsOpen(true)}
          className="hidden sm:inline-flex h-9 items-center rounded-md px-2 text-text-muted hover:bg-surface-2 hover:text-text"
          aria-label="Keyboard shortcuts"
        >
          <span className="text-base">?</span>
        </button>

        <button
          type="button"
          onClick={toggleTheme}
          className="inline-flex h-9 w-9 items-center justify-center rounded-md text-text-muted hover:bg-surface-2 hover:text-text"
          aria-label={theme === "light" ? "Switch to dark theme" : "Switch to light theme"}
        >
          {theme === "light" ? <Moon size={16} /> : <Sun size={16} />}
        </button>

        <NewEngagementDialog
          trigger={
            <Button variant="primary" size="sm">
              New
            </Button>
          }
        />

        <UserMenu />
      </div>
    </header>
  );
}