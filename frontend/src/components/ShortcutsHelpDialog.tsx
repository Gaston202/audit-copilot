"use client";

import { useOverlay } from "@/providers/OverlayProvider";
import { Dialog } from "@/components/ui/Dialog";
import { Kbd } from "@/components/ui/Kbd";

const SHORTCUTS: { keys: string[]; label: string }[] = [
  { keys: ["⌘", "K"], label: "Open command palette" },
  { keys: ["?"], label: "Show this help" },
  { keys: ["G", "E"], label: "Go to Extracts" },
  { keys: ["G", "F"], label: "Go to Findings" },
  { keys: ["G", "R"], label: "Go to Run test" },
  { keys: ["Esc"], label: "Close dialog / drawer" },
  { keys: ["J"], label: "Next row in a table" },
  { keys: ["K"], label: "Previous row in a table" },
  { keys: ["Enter"], label: "Open focused row" },
];

export function ShortcutsHelpDialog() {
  const { shortcutsOpen, setShortcutsOpen } = useOverlay();
  return (
    <Dialog open={shortcutsOpen} onClose={() => setShortcutsOpen(false)} title="Keyboard shortcuts" size="md">
      <ul className="space-y-1.5">
        {SHORTCUTS.map((s) => (
          <li key={s.label} className="flex items-center justify-between gap-4 py-1">
            <span className="text-sm text-text-muted">{s.label}</span>
            <span className="flex items-center gap-1">
              {s.keys.map((k, i) => (
                <Kbd key={i}>{k}</Kbd>
              ))}
            </span>
          </li>
        ))}
      </ul>
    </Dialog>
  );
}