"use client";

import { useMemo, useState } from "react";
import { ClipboardList } from "lucide-react";
import type { ExceptionRow, Finding } from "@/lib/types";
import { EXCEPTION_CODES, EXCEPTION_LABELS } from "@/lib/tests";
import { useOverlay } from "@/providers/OverlayProvider";
import { DataTable, type Column } from "@/components/ui/DataTable";
import { FilterBar } from "@/components/ui/FilterBar";
import { Badge, SeverityBadge, FindingStatusBadge } from "@/components/ui/Badge";
import { EmptyState } from "@/components/ui/EmptyState";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { ExportButton } from "./ExportButton";

interface FindingsViewProps {
  engagementId: string;
  findings: Finding[];
  exceptions: ExceptionRow[];
  findingsByException: Record<string, Finding>;
}

const STATUS_OPTIONS = [
  { value: "draft", label: "Draft" },
  { value: "accepted", label: "Accepted" },
  { value: "rejected", label: "Rejected" },
];

export function FindingsView({
  engagementId,
  findings,
  exceptions,
  findingsByException,
}: FindingsViewProps) {
  const { openException } = useOverlay();
  const [query, setQuery] = useState("");
  const [statuses, setStatuses] = useState<string[]>([]);
  const [sort, setSort] = useState("newest");

  const exceptionsById = useMemo(() => {
    const m: Record<string, ExceptionRow> = {};
    for (const e of exceptions) m[e.id] = e;
    return m;
  }, [exceptions]);

  const hasFilters = query !== "" || statuses.length > 0 || sort !== "newest";

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    let rows = findings.filter((f) => {
      if (statuses.length > 0 && !statuses.includes(f.status)) return false;
      if (q) {
        const exc = exceptionsById[f.exception_id];
        const label = exc ? (EXCEPTION_LABELS[exc.exception_type] ?? "").toLowerCase() : "";
        if (!label.includes(q) && !f.observation.toLowerCase().includes(q)) return false;
      }
      return true;
    });
    rows = [...rows].sort((a, b) => (sort === "newest" ? (a.updated_at < b.updated_at ? 1 : -1) : a.status.localeCompare(b.status)));
    return rows;
  }, [findings, statuses, query, sort, exceptionsById]);

  function toggle(list: string[], value: string) {
    return list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
  }

  const columns: Column<Finding>[] = [
    {
      key: "exception",
      header: "Exception",
      render: (f) => {
        const exc = exceptionsById[f.exception_id];
        const code = exc ? (EXCEPTION_CODES[exc.exception_type] ?? exc.exception_type) : "—";
        const label = exc ? (EXCEPTION_LABELS[exc.exception_type] ?? exc.exception_type) : "Exception removed";
        return (
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <Badge tone="muted">EXC · {code}</Badge>
              {exc && <SeverityBadge severity={exc.severity} />}
            </div>
            <div className="mt-1 text-sm text-text truncate">{label}</div>
          </div>
        );
      },
    },
    {
      key: "status",
      header: "Status",
      width: "8rem",
      render: (f) => <FindingStatusBadge status={f.status} />,
    },
    {
      key: "source",
      header: "Source",
      width: "7rem",
      render: (f) => <Badge tone={f.source === "LLM" ? "info" : "muted"}>{f.source === "LLM" ? "LLM" : "Manual"}</Badge>,
    },
    {
      key: "auditor",
      header: "Auditor",
      width: "10rem",
      render: (f) => <span className="text-sm text-text-muted truncate">{f.auditor ?? "—"}</span>,
    },
    {
      key: "updated",
      header: "Updated",
      width: "8rem",
      align: "right",
      render: (f) => (
        <span className="text-2xs text-text-subtle">
          {new Date(f.updated_at).toLocaleDateString("en-GB", { day: "2-digit", month: "short" })}
        </span>
      ),
    },
  ];

  return (
    <div className="px-6 lg:px-10 py-8 max-w-[80rem] mx-auto">
      <SectionHeader
        label="Findings"
        description="All drafted findings across this engagement. Open a row to review the four-part finding and accept or reject it."
        action={
          findings.length > 0 ? <ExportButton findings={findings} exceptionsById={exceptionsById} /> : undefined
        }
        className="mb-4"
      />

      {findings.length === 0 ? (
        <EmptyState
          variant="card"
          icon={<ClipboardList size={18} />}
          title="No findings yet"
          message="Draft findings from the exception register — they will appear here for review and sign-off."
        />
      ) : (
        <>
          <FilterBar
            query={query}
            onQueryChange={setQuery}
            searchPlaceholder="Search findings…"
            chipGroups={[
              {
                id: "status",
                label: "Status",
                selected: statuses,
                onToggle: (v) => setStatuses(toggle(statuses, v)),
                options: STATUS_OPTIONS,
              },
            ]}
            sort={{
              value: sort,
              onChange: setSort,
              options: [
                { value: "newest", label: "Newest" },
                { value: "status", label: "Status" },
              ],
            }}
            hasFilters={hasFilters}
            onClear={() => {
              setQuery("");
              setStatuses([]);
              setSort("newest");
            }}
            right={<span className="text-2xs text-text-subtle">{filtered.length} of {findings.length}</span>}
            className="mb-3"
          />
          <DataTable
            columns={columns}
            rows={filtered}
            getRowId={(f) => f.id}
            onRowClick={(f) => openException(f.exception_id)}
            onRowActivate={(f) => openException(f.exception_id)}
          />
        </>
      )}
    </div>
  );
}