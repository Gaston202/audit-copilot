"use client";

import { useEffect, useRef, type ReactNode } from "react";

export interface TabItem {
  id: string;
  label: string;
  icon?: ReactNode;
  count?: number;
}

interface TabsProps {
  items: TabItem[];
  value: string;
  onChange: (id: string) => void;
  className?: string;
}

export function Tabs({ items, value, onChange, className = "" }: TabsProps) {
  const refs = useRef<Record<string, HTMLButtonElement | null>>({});

  function onKeyDown(e: React.KeyboardEvent, id: string) {
    const idx = items.findIndex((t) => t.id === id);
    if (e.key === "ArrowRight" || e.key === "ArrowDown") {
      e.preventDefault();
      const next = items[(idx + 1) % items.length];
      onChange(next.id);
      refs.current[next.id]?.focus();
    } else if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
      e.preventDefault();
      const prev = items[(idx - 1 + items.length) % items.length];
      onChange(prev.id);
      refs.current[prev.id]?.focus();
    }
  }

  return (
    <div className={`flex items-center gap-1 border-b border-border ${className}`} role="tablist">
      {items.map((t) => {
        const active = t.id === value;
        return (
          <button
            key={t.id}
            ref={(el) => {
              refs.current[t.id] = el;
            }}
            type="button"
            role="tab"
            aria-selected={active}
            tabIndex={active ? 0 : -1}
            onClick={() => onChange(t.id)}
            onKeyDown={(e) => onKeyDown(e, t.id)}
            className={`group relative inline-flex items-center gap-2 px-3 py-2 text-sm font-medium transition-colors duration-fast ${
              active ? "text-text" : "text-text-muted hover:text-text"
            }`}
          >
            {t.icon}
            {t.label}
            {t.count !== undefined && (
              <span
                className={`rounded-full px-1.5 text-2xs tabular-nums ${
                  active ? "bg-surface-3 text-text" : "bg-surface-2 text-text-subtle"
                }`}
              >
                {t.count}
              </span>
            )}
            {active && <span className="absolute inset-x-0 -bottom-px h-0.5 bg-accent rounded-full" />}
          </button>
        );
      })}
    </div>
  );
}