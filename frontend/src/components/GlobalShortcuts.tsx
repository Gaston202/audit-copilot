"use client";

import { useEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import { useOverlay } from "@/providers/OverlayProvider";
import { useAppData } from "@/providers/AppDataContext";

function isTypingTarget(el: EventTarget | null): boolean {
  if (!(el instanceof HTMLElement)) return false;
  const tag = el.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el.isContentEditable;
}

export function GlobalShortcuts() {
  const router = useRouter();
  const { setPaletteOpen, setShortcutsOpen } = useOverlay();
  const { currentEngagement, selectedControl } = useAppData();
  const gPending = useRef(false);
  const gTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      // ⌘K / Ctrl+K — palette (works even while typing)
      if ((e.metaKey || e.ctrlKey) && (e.key === "k" || e.key === "K")) {
        e.preventDefault();
        setPaletteOpen(true);
        return;
      }

      if (isTypingTarget(e.target)) return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;

      // g-prefix two-key navigation
      if (e.key === "g" && !gPending.current) {
        gPending.current = true;
        if (gTimer.current) clearTimeout(gTimer.current);
        gTimer.current = setTimeout(() => {
          gPending.current = false;
        }, 700);
        return;
      }
      if (gPending.current) {
        gPending.current = false;
        if (gTimer.current) clearTimeout(gTimer.current);
        if (!currentEngagement) return;
        const base = `/engagements/${currentEngagement.id}`;
        if (e.key === "e") {
          e.preventDefault();
          router.push(`${base}/extracts`);
        } else if (e.key === "f") {
          e.preventDefault();
          router.push(`${base}/findings`);
        } else if (e.key === "r") {
          e.preventDefault();
          router.push(`${base}/runs/${selectedControl}`);
        } else if (e.key === "o") {
          e.preventDefault();
          router.push(`${base}/`);
        }
        return;
      }

      if (e.key === "?") {
        e.preventDefault();
        setShortcutsOpen(true);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [router, setPaletteOpen, setShortcutsOpen, currentEngagement, selectedControl]);

  return null;
}