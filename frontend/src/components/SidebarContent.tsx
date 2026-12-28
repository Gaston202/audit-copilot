"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  LayoutDashboard,
  FileInput,
  Play,
  ClipboardList,
  Network,
} from "lucide-react";
import { useAppData } from "@/providers/AppDataContext";
import { MODULES, MODULE_IDENTITY, TESTS, type TestDef } from "@/lib/tests";
import { Badge } from "@/components/ui/Badge";
import { ModuleIcon } from "@/components/ui/ModuleIcon";

// The shared nav body used by both the desktop <Sidebar> and the mobile drawer.
// Each consumer passes an optional `onNavigate` so the mobile drawer can close
// itself after a link/button is tapped.

function SidebarLink({
  href,
  active,
  icon,
  label,
  onNavigate,
}: {
  href: string;
  active: boolean;
  icon: React.ReactNode;
  label: string;
  onNavigate?: () => void;
}) {
  return (
    <li>
      <Link
        href={href}
        onClick={onNavigate}
        aria-current={active ? "page" : undefined}
        className={`flex items-center gap-2 rounded-md px-2.5 py-1.5 text-sm transition-colors duration-fast ${
          active ? "bg-surface-2 text-text font-medium" : "text-text-muted hover:text-text hover:bg-surface-2"
        }`}
      >
        {icon} {label}
      </Link>
    </li>
  );
}

export function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const router = useRouter();
  const { currentEngagement, selectedControl, setSelectedControl } = useAppData();

  const eng = currentEngagement;
  const base = eng ? `/engagements/${eng.id}` : null;

  function isActive(href: string) {
    if (href === "/") return pathname === "/";
    return pathname === href || pathname.startsWith(href + "/");
  }

  function goRun(controlId: TestDef["controlId"]) {
    setSelectedControl(controlId);
    if (eng) router.push(`/engagements/${eng.id}/runs/${controlId}`);
    onNavigate?.();
  }

  return (
    <nav className="flex-1 overflow-y-auto px-2 py-3" aria-label="Primary">
      <Link
        href="/"
        onClick={onNavigate}
        aria-current={isActive("/") ? "page" : undefined}
        className={`flex items-center gap-2 rounded-md px-2.5 py-1.5 text-sm transition-colors duration-fast ${
          isActive("/") ? "bg-surface-2 text-text font-medium" : "text-text-muted hover:text-text hover:bg-surface-2"
        }`}
      >
        <LayoutDashboard size={15} /> Engagements
      </Link>

      {eng && (
        <div className="mt-4">
          <div className="px-2.5 mb-1.5">
            <div className="text-2xs font-semibold uppercase tracking-wide text-text-subtle">
              Engagement
            </div>
            <div className="text-sm font-medium text-text truncate" title={eng.client_label}>
              {eng.client_label}
            </div>
            {eng.period && <div className="text-2xs text-text-subtle truncate">{eng.period}</div>}
          </div>

          <ul className="space-y-0.5">
            <SidebarLink href={`${base}/`} active={pathname === base} icon={<LayoutDashboard size={15} />} label="Overview" onNavigate={onNavigate} />
            <SidebarLink href={`${base}/extracts`} active={isActive(`${base}/extracts`)} icon={<FileInput size={15} />} label="Extracts" onNavigate={onNavigate} />
            <SidebarLink href={`${base}/runs/${selectedControl}`} active={isActive(`${base}/runs`)} icon={<Play size={15} />} label="Run test" onNavigate={onNavigate} />
            <SidebarLink href={`${base}/findings`} active={pathname === `${base}/findings`} icon={<ClipboardList size={15} />} label="Findings" onNavigate={onNavigate} />
            <SidebarLink href={`${base}/dependencies`} active={pathname === `${base}/dependencies`} icon={<Network size={15} />} label="Dependencies" onNavigate={onNavigate} />
          </ul>
        </div>
      )}

      {/* Modules */}
      <div className="mt-5">
        <div className="px-2.5 mb-1.5 text-2xs font-semibold uppercase tracking-wide text-text-subtle">
          Modules
        </div>
        <ul className="space-y-3">
          {MODULES.map((m) => {
            const identity = MODULE_IDENTITY[m.id];
            return (
              <li key={m.id}>
                <div className="flex items-center justify-between px-2.5">
                  <div className="flex items-center gap-2 min-w-0">
                    {identity && <ModuleIcon identity={identity} size={14} />}
                    <div className="min-w-0">
                      <div className="text-sm text-text truncate">{m.sub}</div>
                      {!m.available && <Badge tone="muted" className="mt-0.5">Pending</Badge>}
                    </div>
                  </div>
                </div>
                {m.available && (
                  <ul className="mt-1 ml-2 border-l border-border">
                    {TESTS.filter((t) => t.extracts.some((e) => e.module === m.id)).map((t) => {
                      const active = eng && pathname === `${base}/runs/${t.controlId}`;
                      const tIdentity = MODULE_IDENTITY[t.extracts[0]?.module];
                      return (
                        <li key={t.controlId}>
                          <button
                            type="button"
                            disabled={!eng}
                            onClick={() => goRun(t.controlId)}
                            aria-current={active ? "page" : undefined}
                            style={active && tIdentity ? { borderColor: `rgb(var(${tIdentity.accent}))` } : undefined}
                            className={`group w-full text-left pl-2.5 -ml-px border-l-2 py-1.5 pr-2 text-sm transition-colors duration-fast ${
                              active
                                ? "text-text font-medium"
                                : "border-transparent text-text-muted hover:text-text"
                            } disabled:opacity-50 disabled:cursor-not-allowed`}
                          >
                            <span className="text-2xs font-mono text-text-subtle">{t.code}</span>
                            <span className="block truncate">{t.title}</span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </li>
            );
          })}
        </ul>
      </div>
    </nav>
  );
}