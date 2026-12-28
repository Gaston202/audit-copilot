"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  LayoutDashboard,
  FileInput,
  Play,
  ClipboardList,
  Plus,
  Moon,
  Sun,
  Search,
} from "lucide-react";
import { useOverlay } from "@/providers/OverlayProvider";
import { useAppData } from "@/providers/AppDataContext";
import { useTheme } from "@/components/ThemeProvider";
import { Dialog } from "@/components/ui/Dialog";

interface Command {
  id: string;
  label: string;
  group: string;
  icon?: React.ReactNode;
  hint?: string;
  run: () => void;
}

export function CommandPalette() {
  const { paletteOpen, setPaletteOpen } = useOverlay();
  const { engagements, currentEngagement, selectedControl, runTestForControl } =
    useAppData();
  const { theme, toggleTheme } = useTheme();
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);

  const eng = currentEngagement;
  const base = eng ? `/engagements/${eng.id}` : null;

  const commands = useMemo<Command[]>(() => {
    const list: Command[] = [
      {
        id: "go-engagements",
        label: "Go to engagements",
        group: "Navigate",
        icon: <LayoutDashboard size={15} />,
        run: () => router.push("/"),
      },
    ];
    if (eng) {
      list.push(
        {
          id: "go-overview",
          label: "Overview",
          group: "Navigate",
          icon: <LayoutDashboard size={15} />,
          run: () => router.push(`${base}/`),
        },
        {
          id: "go-extracts",
          label: "Extracts",
          group: "Navigate",
          icon: <FileInput size={15} />,
          run: () => router.push(`${base}/extracts`),
        },
        {
          id: "go-run",
          label: `Run test ${selectedControl}`,
          group: "Navigate",
          icon: <Play size={15} />,
          run: () => router.push(`${base}/runs/${selectedControl}`),
        },
        {
          id: "go-findings",
          label: "Findings",
          group: "Navigate",
          icon: <ClipboardList size={15} />,
          run: () => router.push(`${base}/findings`),
        },
        {
          id: "action-run",
          label: "Run test (current control)",
          group: "Actions",
          icon: <Play size={15} />,
          run: () => {
            router.push(`${base}/runs/${selectedControl}`);
            runTestForControl(selectedControl).catch(() => {});
          },
        },
      );
    }
    list.push({
      id: "toggle-theme",
      label: theme === "light" ? "Switch to dark theme" : "Switch to light theme",
      group: "Actions",
      icon: theme === "light" ? <Moon size={15} /> : <Sun size={15} />,
      run: toggleTheme,
    });
    // recent engagements
    engagements.slice(0, 8).forEach((e) =>
      list.push({
        id: `eng-${e.id}`,
        label: e.client_label,
        group: "Engagements",
        icon: <Plus size={15} />,
        run: () => router.push(`/engagements/${e.id}`),
      }),
    );
    return list;
  }, [eng, base, selectedControl, theme, toggleTheme, router, engagements, runTestForControl]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return commands;
    return commands.filter((c) => c.label.toLowerCase().includes(q) || c.group.toLowerCase().includes(q));
  }, [commands, query]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query, paletteOpen]);

  useEffect(() => {
    if (!paletteOpen) setQuery("");
  }, [paletteOpen]);

  function execute(cmd: Command) {
    setPaletteOpen(false);
    cmd.run();
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIndex((i) => Math.min(i + 1, filtered.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIndex((i) => Math.max(i - 1, 0));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const cmd = filtered[activeIndex];
      if (cmd) execute(cmd);
    }
  }

  return (
    <Dialog
      open={paletteOpen}
      onClose={() => setPaletteOpen(false)}
      size="lg"
      closeOnBackdrop
    >
      <div className="-mx-5 -mb-3 -mt-1">
        <div className="flex items-center gap-2.5 border-b border-border px-4 py-3">
          <Search size={15} className="text-text-subtle" />
          <input
            autoFocus
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder="Type a command or search engagements…"
            aria-label="Command palette"
            className="flex-1 bg-transparent text-sm outline-none placeholder:text-text-subtle"
          />
          <span className="kbd">Esc</span>
        </div>
        <div className="max-h-72 overflow-y-auto py-1.5">
          {filtered.length === 0 ? (
            <div className="px-4 py-6 text-center text-sm text-text-subtle">No matches</div>
          ) : (
            filtered.map((c, i) => (
              <button
                key={c.id}
                type="button"
                onMouseEnter={() => setActiveIndex(i)}
                onClick={() => execute(c)}
                className={`flex w-full items-center gap-2.5 px-4 py-2 text-left text-sm transition-colors duration-fast ${
                  i === activeIndex ? "bg-surface-2 text-text" : "text-text-muted"
                }`}
              >
                <span className="text-text-subtle">{c.icon}</span>
                <span className="flex-1 truncate">{c.label}</span>
                <span className="text-2xs text-text-subtle">{c.group}</span>
              </button>
            ))
          )}
        </div>
      </div>
    </Dialog>
  );
}