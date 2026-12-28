"use client";

import { type ReactNode } from "react";
import { Search, X } from "lucide-react";

export interface FilterChipGroup {
  id: string;
  label: string;
  options: { value: string; label: string }[];
  selected: string[];
  onToggle: (value: string) => void;
}

interface FilterBarProps {
  query: string;
  onQueryChange: (q: string) => void;
  searchPlaceholder?: string;
  chipGroups?: FilterChipGroup[];
  sort?: { value: string; onChange: (v: string) => void; options: { value: string; label: string }[] };
  right?: ReactNode;
  hasFilters: boolean;
  onClear: () => void;
  className?: string;
}

export function FilterBar({
  query,
  onQueryChange,
  searchPlaceholder = "Search…",
  chipGroups = [],
  sort,
  right,
  hasFilters,
  onClear,
  className = "",
}: FilterBarProps) {
  return (
    <div className={`flex flex-wrap items-center gap-2 ${className}`}>
      {/* Search */}
      <div className="relative flex-1 min-w-[180px]">
        <Search size={15} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-text-subtle" aria-hidden="true" />
        <input
          type="search"
          value={query}
          onChange={(e) => onQueryChange(e.target.value)}
          placeholder={searchPlaceholder}
          aria-label="Filter items"
          className="h-9 w-full rounded-md border border-border bg-surface pl-8 pr-3 text-sm placeholder:text-text-subtle focus:outline-none focus:border-text-muted focus:ring-2 focus:ring-ring/30"
        />
      </div>

      {/* Chip groups */}
      {chipGroups.map((group) =>
        group.options.map((opt) => {
          const active = group.selected.includes(opt.value);
          return (
            <button
              key={`${group.id}-${opt.value}`}
              type="button"
              aria-pressed={active}
              onClick={() => group.onToggle(opt.value)}
              className={`h-9 rounded-md border px-2.5 text-xs font-medium transition-colors duration-fast ${
                active
                  ? "border-accent bg-accent text-accent-fg"
                  : "border-border bg-surface text-text-muted hover:bg-surface-2 hover:text-text"
              }`}
            >
              {opt.label}
            </button>
          );
        }),
      )}

      {/* Sort */}
      {sort && (
        <label className="flex items-center gap-1.5 text-xs text-text-muted">
          <span className="sr-only">Sort by</span>
          <select
            value={sort.value}
            onChange={(e) => sort.onChange(e.target.value)}
            className="h-9 rounded-md border border-border bg-surface px-2 text-sm text-text focus:outline-none focus:border-text-muted"
          >
            {sort.options.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </label>
      )}

      {right}

      {hasFilters && (
        <button
          type="button"
          onClick={onClear}
          className="inline-flex items-center gap-1 h-9 px-2 text-xs font-medium text-text-muted hover:text-text"
        >
          <X size={13} /> Clear
        </button>
      )}
    </div>
  );
}