"use client";

import { useMemo, useState } from "react";
import { useSearchParams, useRouter, usePathname } from "next/navigation";
import { Inbox } from "lucide-react";
import type { ExceptionRow, Finding } from "@/lib/types";
import { EXCEPTION_CODES, EXCEPTION_LABELS } from "@/lib/tests";
import { useOverlay } from "@/providers/OverlayProvider";
import { useAppData } from "@/providers/AppDataContext";
import { DataTable, type Column } from "@/components/ui/DataTable";
import { FilterBar, type FilterChipGroup } from "@/components/ui/FilterBar";
import { Badge, SeverityBadge, FindingStatusBadge } from "@/components/ui/Badge";
import { EmptyState } from "@/components/ui/EmptyState";
import { Button } from "@/components/ui/Button";
import { renderValue, SUMMARY_LABELS, SUMMARY_ORDER } from "./exceptionRender";

interface Props {
  exceptions: ExceptionRow[];
  findingsByException: Record<string, Finding>;
  running: boolean;
}

type SortKey = "severity" | "newest" | "status";
const SEVERITY_RANK: Record<string, number> = { High: 0, Medium: 1, Low: 2 };

export function ExceptionsTable({ exceptions, findingsByException, running }: Props) {
  const { openException } = useOverlay();
  const { includeClosed, setIncludeClosed } = useAppData();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const query = searchParams.get("q") ?? "";
  const severityParam = searchParams.get("severity") ?? "";
  const statusParam = searchParams.get("status") ?? "";
  const sort = (searchParams.get("sort") as SortKey) ?? "newest";

  const severities = severityParam ? severityParam.split(",").filter(Boolean) : [];
  const statuses = statusParam ? statusParam.split(",").filter(Boolean) : [];
  const hasFilters = query !== "" || severities.length > 0 || statuses.length > 0 || sort !== "newest";

  function setParams(next: Record<string, string | undefined>) {
    const sp = new URLSearchParams(searchParams.toString());
    for (const [k, v] of Object.entries(next)) {
      if (v === undefined || v === "") sp.delete(k);
      else sp.set(k, v);
    }
    router.replace(`${pathname}?${sp.toString()}`, { scroll: false });
  }

  function toggle(list: string[], value: string) {
    return list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
  }

  const chipGroups: FilterChipGroup[] = [
    {
      id: "severity",
      label: "Severity",
      selected: severities,
      onToggle: (v) => setParams({ severity: toggle(severities, v).join(",") }),
      options: [
        { value: "High", label: "High" },
        { value: "Medium", label: "Medium" },
        { value: "Low", label: "Low" },
      ],
    },
    {
      id: "status",
      label: "Finding",
      selected: statuses,
      onToggle: (v) => setParams({ status: toggle(statuses, v).join(",") }),
      options: [
        { value: "none", label: "None" },
        { value: "draft", label: "Draft" },
        { value: "accepted", label: "Accepted" },
        { value: "rejected", label: "Rejected" },
      ],
    },
  ];

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    let rows = exceptions.filter((e) => {
      if (severities.length > 0 && !severities.includes(e.severity)) return false;
      if (statuses.length > 0) {
        const st = findingsByException[e.id]?.status ?? "none";
        if (!statuses.includes(st)) return false;
      }
      if (q) {
        const label = (EXCEPTION_LABELS[e.exception_type] ?? "").toLowerCase();
        const code = (EXCEPTION_CODES[e.exception_type] ?? "").toLowerCase();
        const summaryText = Object.values(e.summary).map((v) => String(v ?? "")).join(" ").toLowerCase();
        if (!label.includes(q) && !code.includes(q) && !summaryText.includes(q)) return false;
      }
      return true;
    });
    rows = [...rows].sort((a, b) => {
      if (sort === "severity") return (SEVERITY_RANK[a.severity] ?? 3) - (SEVERITY_RANK[b.severity] ?? 3);
      if (sort === "status") {
        const sa = findingsByException[a.id]?.status ?? "none";
        const sb = findingsByException[b.id]?.status ?? "none";
        return sa.localeCompare(sb);
      }
      return a.created_at < b.created_at ? 1 : -1;
    });
    return rows;
  }, [exceptions, query, severities, statuses, sort, findingsByException]);

  const columns: Column<ExceptionRow>[] = [
    {
      key: "index",
      header: "#",
      width: "3rem",
      render: (_row, i) => <span className="text-2xs font-mono text-text-subtle">{String(i + 1).padStart(2, "0")}</span>,
    },
    {
      key: "severity",
      header: "Severity",
      width: "7rem",
      render: (row) => <SeverityBadge severity={row.severity} />,
    },
    {
      key: "label",
      header: "Exception",
      render: (row) => {
        const code = EXCEPTION_CODES[row.exception_type] ?? row.exception_type;
        const label = EXCEPTION_LABELS[row.exception_type] ?? row.exception_type;
        const summaryBits = SUMMARY_ORDER.filter((k) => row.summary[k] !== undefined)
          .slice(0, 3)
          .map((k) => `${SUMMARY_LABELS[k] ?? k}: ${renderValue(k, row.summary[k])}`);
        return (
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <Badge tone="muted">EXC · {code}</Badge>
              <Badge tone="muted">Rule · {row.rule_id}</Badge>
            </div>
            <div className="mt-1 text-sm text-text truncate">{label}</div>
            <div className="mt-0.5 text-2xs text-text-subtle truncate">{summaryBits.join(" · ")}</div>
          </div>
        );
      },
    },
    {
      key: "status",
      header: "Finding",
      width: "8rem",
      render: (row) => {
        const f = findingsByException[row.id];
        return f ? <FindingStatusBadge status={f.status} /> : <Badge tone="muted">None</Badge>;
      },
    },
    {
      key: "evidence",
      header: "Evidence",
      width: "5rem",
      align: "right",
      render: (row) => (
        <span className="text-2xs text-text-subtle">{row.evidence_refs.length} row{row.evidence_refs.length === 1 ? "" : "s"}</span>
      ),
    },
  ];

  if (running && exceptions.length === 0) {
    return (
      <div className="rounded-lg border border-border bg-surface p-4 text-sm text-text-muted">
        Running test…
      </div>
    );
  }

  if (exceptions.length === 0) {
    return (
      <EmptyState
        variant="card"
        icon={<Inbox size={18} />}
        title="No exceptions on file"
        message="Run the test to populate this register, or the control passed clean for the filed extracts."
      />
    );
  }

  return (
    <div className="space-y-3">
      <FilterBar
        query={query}
        onQueryChange={(q) => setParams({ q })}
        searchPlaceholder="Search exceptions by name, code, summary…"
        chipGroups={chipGroups}
        sort={{
          value: sort,
          onChange: (v) => setParams({ sort: v }),
          options: [
            { value: "newest", label: "Newest" },
            { value: "severity", label: "Severity" },
            { value: "status", label: "Status" },
          ],
        }}
        hasFilters={hasFilters}
        onClear={() => setParams({ q: undefined, severity: undefined, status: undefined, sort: undefined })}
        right={
          <div className="flex items-center gap-3">
            <label className="flex items-center gap-1.5 text-2xs text-text-subtle select-none cursor-pointer">
              <input
                type="checkbox"
                className="h-3.5 w-3.5 rounded border-border accent-[var(--accent)]"
                checked={includeClosed}
                onChange={(e) => setIncludeClosed(e.target.checked)}
              />
              Show remediated
            </label>
            <span className="text-2xs text-text-subtle">{filtered.length} of {exceptions.length}</span>
          </div>
        }
      />
      <DataTable
        columns={columns}
        rows={filtered}
        getRowId={(e) => e.id}
        onRowClick={(e) => openException(e.id)}
        onRowActivate={(e) => openException(e.id)}
        rowAriaLabel={(e) =>
          `Exception ${EXCEPTION_CODES[e.exception_type] ?? e.exception_type}: ${EXCEPTION_LABELS[e.exception_type] ?? e.exception_type}. Severity ${e.severity}.`
        }
      />
    </div>
  );
}