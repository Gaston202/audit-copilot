"use client";

// AppShell — auth-gated chrome wrapper (P1 #5). Renders the login route without
// chrome, redirects unauthenticated visitors to /login, and only mounts the
// data/overlay providers + app chrome (Sidebar / TopBar / overlays) once a user
// is signed in. Keeping AppDataProvider inside the authenticated branch means no
// engagement/extraction fetch fires before there's a bearer token to send.

import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { useAuth } from "@/providers/AuthContext";
import { AppDataProvider } from "@/providers/AppDataContext";
import { OverlayProvider } from "@/providers/OverlayProvider";
import { Sidebar } from "@/components/Sidebar";
import { MobileNav } from "@/components/MobileNav";
import { TopBar } from "@/components/TopBar";
import { CommandPalette } from "@/components/CommandPalette";
import { ShortcutsHelpDialog } from "@/components/ShortcutsHelpDialog";
import { GlobalShortcuts } from "@/components/GlobalShortcuts";
import { FindingDrawer } from "@/components/FindingDrawer";
import { Spinner } from "@/components/ui/Spinner";

export function AppShell({ children }: { children: ReactNode }) {
  const { user, ready } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const isLogin = pathname === "/login";

  // Unauthenticated + not on /login → bounce to /login once we know.
  useEffect(() => {
    if (ready && !user && !isLogin) router.replace("/login");
  }, [ready, user, isLogin, router]);

  // Login page renders standalone, no app chrome.
  if (isLogin) {
    return <div className="min-h-screen">{children}</div>;
  }

  // Still validating the stored token (or mid-redirect) → splash.
  if (!ready || !user) {
    return (
      <div className="min-h-screen flex items-center justify-center text-text-subtle">
        <Spinner />
      </div>
    );
  }

  return (
    <AppDataProvider>
      <OverlayProvider>
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-[100] focus:bg-accent focus:text-accent-fg focus:px-3 focus:py-2 focus:rounded-md focus:text-sm"
        >
          Skip to main content
        </a>
        <div className="flex min-h-screen">
          <Sidebar />
          <div className="flex-1 min-w-0 flex flex-col">
            <TopBar />
            <main id="main-content" tabIndex={-1} className="flex-1 min-w-0 focus:outline-none">
              {children}
            </main>
          </div>
        </div>
        <CommandPalette />
        <ShortcutsHelpDialog />
        <GlobalShortcuts />
        <MobileNav />
        <FindingDrawer />
      </OverlayProvider>
    </AppDataProvider>
  );
}