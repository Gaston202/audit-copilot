"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { EmptyState } from "./EmptyState";
import { Inbox } from "lucide-react";

export interface Column<T> {
  key: string;
  header: ReactNode;
  render: (row: T, index: number) => ReactNode;
  width?: string;
  align?: "left" | "right" | "center";
  headerClassName?: string;
  cellClassName?: string;
}

interface DataTableProps<T> {
  columns: Column<T>[];
  rows: T[];
  getRowId: (row: T) => string;
  onRowClick?: (row: T) => void;
  onRowActivate?: (row: T) => void;
  onRowAction?: (row: T, actionId: string) => void;
  emptyState?: ReactNode;
  rowAriaLabel?: (row: T) => string;
  className?: string;
}

export function DataTable<T>({
  columns,
  rows,
  getRowId,
  onRowClick,
  onRowActivate,
  emptyState,
  rowAriaLabel,
  className = "",
}: DataTableProps<T>) {
  const [focusedIndex, setFocusedIndex] = useState(0);
  const rowRefs = useRef<Record<string, HTMLDivElement | null>>({});

  // Keep focused index in range when rows change.
  useEffect(() => {
    if (rows.length === 0) return;
    if (focusedIndex >= rows.length) setFocusedIndex(rows.length - 1);
    if (focusedIndex < 0) setFocusedIndex(0);
  }, [rows.length, focusedIndex]);

  // When the set of rows changes, refocus the current row element if it exists.
  useEffect(() => {
    const id = rows[focusedIndex] ? getRowId(rows[focusedIndex]) : null;
    if (id && rowRefs.current[id] && document.activeElement?.closest?.("[role=grid]") !== null) {
      // do not steal focus from elsewhere; only restore within grid
    }
  }, [rows, focusedIndex, getRowId]);

  function focusRow(idx: number) {
    const clamped = Math.max(0, Math.min(rows.length - 1, idx));
    setFocusedIndex(clamped);
    const id = rows[clamped] ? getRowId(rows[clamped]) : null;
    if (id) rowRefs.current[id]?.focus();
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (rows.length === 0) return;
    if (e.key === "ArrowDown" || e.key === "j") {
      e.preventDefault();
      focusRow(focusedIndex + 1);
    } else if (e.key === "ArrowUp" || e.key === "k") {
      e.preventDefault();
      focusRow(focusedIndex - 1);
    } else if (e.key === "Home") {
      e.preventDefault();
      focusRow(0);
    } else if (e.key === "End") {
      e.preventDefault();
      focusRow(rows.length - 1);
    } else if (e.key === "Enter" || e.key === "e") {
      e.preventDefault();
      const row = rows[focusedIndex];
      if (row) (onRowActivate ?? onRowClick)?.(row);
    }
  }

  if (rows.length === 0) {
    return (
      emptyState ?? (
        <EmptyState
          variant="card"
          icon={<Inbox size={18} />}
          title="No items"
          message="Nothing to show here yet."
        />
      )
    );
  }

  return (
    <div
      role="grid"
      aria-rowcount={rows.length}
      aria-colcount={columns.length}
      tabIndex={-1}
      onKeyDown={onKeyDown}
      className={`overflow-hidden rounded-lg border border-border bg-surface ${className}`}
    >
      {/* Header */}
      <div role="row" className="flex items-center border-b border-border bg-surface-2">
        {columns.map((c, i) => (
          <div
            key={c.key}
            role="columnheader"
            aria-colindex={i + 1}
            style={c.width ? { width: c.width, flex: "0 0 auto" } : undefined}
            className={`px-4 py-2.5 text-2xs font-semibold uppercase tracking-wide text-text-subtle ${
              c.align === "right" ? "text-right" : c.align === "center" ? "text-center" : "text-left"
            } ${c.headerClassName ?? ""}`}
          >
            {c.header}
          </div>
        ))}
      </div>
      {/* Body */}
      <div role="rowgroup">
        {rows.map((row, i) => {
          const id = getRowId(row);
          const focused = i === focusedIndex;
          return (
            <div
              key={id}
              ref={(el) => {
                rowRefs.current[id] = el;
              }}
              role="row"
              aria-rowindex={i + 1}
              tabIndex={focused ? 0 : -1}
              onClick={() => onRowClick?.(row)}
              aria-label={rowAriaLabel?.(row)}
              className={`flex items-center border-b border-border last:border-b-0 outline-none transition-colors duration-fast ${
                onRowClick ? "cursor-pointer hover:bg-surface-2" : ""
              } ${focused ? "ring-2 ring-inset ring-ring" : ""}`}
            >
              {columns.map((c, ci) => (
                <div
                  key={c.key}
                  role="gridcell"
                  aria-colindex={ci + 1}
                  style={c.width ? { width: c.width, flex: "0 0 auto" } : undefined}
                  className={`px-4 py-3 min-w-0 ${
                    c.align === "right" ? "text-right" : c.align === "center" ? "text-center" : "text-left"
                  } ${c.cellClassName ?? ""}`}
                >
                  {c.render(row, i)}
                </div>
              ))}
            </div>
          );
        })}
      </div>
    </div>
  );
}