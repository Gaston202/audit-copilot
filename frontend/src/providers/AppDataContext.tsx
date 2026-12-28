"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  createEngagement as createEngagementFn,
  generateNarrative,
  getHealth,
  listEngagements,
  listExceptions,
  listExtracts,
  listFindings,
  remediate as remediateFn,
  runTest,
  saveRunConfig as saveRunConfigFn,
  updateFinding,
} from "@/lib/api";
import type {
  Engagement,
  ExceptionRow,
  Extract,
  Finding,
  Health,
  RemediationActionType,
  RunConfig,
  RunResult,
} from "@/lib/types";
import { TESTS, type ExtractRequirement } from "@/lib/tests";

type ControlId =
  | "1.1"
  | "1.2"
  | "1.3"
  | "1.4"
  | "1.5"
  | "2.1"
  | "2.2"
  | "3.1"
  | "3.2"
  | "4.3";

interface CreateEngagementInput {
  client_label: string;
  period?: string;
  auditor?: string;
}

interface AppDataContextValue {
  // health
  health: Health | null;
  healthDown: boolean;

  // engagements
  engagements: Engagement[];
  engagementId: string | null;
  setEngagementId: (id: string | null) => void;
  currentEngagement: Engagement | null;
  createEngagement: (input: CreateEngagementInput) => Promise<Engagement | null>;

  // control selection
  selectedControl: ControlId;
  setSelectedControl: (id: ControlId) => void;

  // engagement-scoped data
  extracts: Extract[];
  exceptions: ExceptionRow[];
  findings: Finding[];
  includeClosed: boolean;
  setIncludeClosed: (v: boolean) => void;
  refreshAll: (id: string) => Promise<void>;
  refreshExceptions: () => Promise<void>;

  // remediation
  remediateException: (
    exceptionId: string,
    body: {
      action_type: RemediationActionType;
      ref_value: string;
      reviewer: string;
      note?: string;
    },
  ) => Promise<void>;

  // run state
  running: boolean;
  runError: string | null;
  lastRunCount: number | null;
  lastRunResult: RunResult | null;
  runTestForControl: (controlId: ControlId, config?: RunConfig) => Promise<void>;

  // saved per-engagement run configs (FR-0.4 persistence)
  savedRunConfig: (controlId: ControlId) => Record<string, unknown> | undefined;
  saveRunConfig: (controlId: ControlId, config: Record<string, unknown>) => Promise<void>;

  // drafting
  drafting: boolean;
  draftFinding: (exceptionId: string) => Promise<void>;

  // findings update
  updateFindingPatch: (
    findingId: string,
    patch: {
      observation?: string;
      risk?: string;
      root_cause?: string;
      recommendation?: string;
      status?: "draft" | "accepted" | "rejected";
      auditor?: string;
    },
  ) => Promise<void>;

  // derived helpers
  latestExtract: (module: string, sourceSystem: string) => Extract | null;
  requiredFor: (controlId: string, sourceSystem: string) => string[];
  exceptionsForControl: (controlId: string) => ExceptionRow[];
  findingsByException: Record<string, Finding>;
  acceptedCountForControl: (controlId: string) => number;
  slotsForControl: (controlId: ControlId) => {
    req: ExtractRequirement;
    extract: Extract | null;
    required: string[];
  }[];
  allMappedForControl: (controlId: ControlId) => boolean;
}

const AppDataContext = createContext<AppDataContextValue | null>(null);

export function useAppData() {
  const ctx = useContext(AppDataContext);
  if (!ctx) throw new Error("useAppData must be used within AppDataProvider");
  return ctx;
}

function latestExtractImpl(
  extracts: Extract[],
  module: string,
  sourceSystem: string,
): Extract | null {
  const matching = extracts.filter(
    (e) => e.module === module && e.source_system === sourceSystem,
  );
  if (matching.length === 0) return null;
  return [...matching].sort((a, b) => (a.uploaded_at < b.uploaded_at ? 1 : -1))[0];
}

function requiredForImpl(controlId: string, sourceSystem: string): string[] {
  // Required canonical columns per (control, source_system). Matches the
  // backend rule engines' "raise ValueError if missing" columns.
  if (controlId === "1.1") return sourceSystem === "AD" ? ["created_date"] : [];
  if (controlId === "1.2") return ["employee_id"];
  if (controlId === "1.3")
    return sourceSystem === "AD_PRIV" ? ["privileged_role", "account_name"] : [];
  if (controlId === "1.4")
    return sourceSystem === "PWD" ? ["pwd_last_set", "account_name"] : [];
  if (controlId === "1.5") {
    if (sourceSystem === "UAR") return ["access_right", "employee_id"];
    if (sourceSystem === "ROLE_MATRIX") return ["role", "authorized_access_right"];
    return [];
  }
  // Module 2 — Change Management
  if (controlId === "2.1") return sourceSystem === "CHG" ? ["change_id"] : [];
  if (controlId === "2.2") {
    if (sourceSystem === "CHG") return ["change_id", "requester", "approver"];
    if (sourceSystem === "SOD_MATRIX") return ["role_a", "role_b"];
    return [];
  }
  // Module 3 — Computer Operations
  if (controlId === "3.1")
    return sourceSystem === "BACKUP"
      ? ["backup_job_id", "system", "backup_status"]
      : [];
  if (controlId === "3.2") {
    if (sourceSystem === "INCIDENT") return ["incident_id", "open_date", "priority"];
    if (sourceSystem === "SLA_MATRIX") return ["priority", "sla_hours"];
    return [];
  }
  // Module 4 — IT Dependencies (deterministic interface test)
  if (controlId === "4.3")
    return sourceSystem === "INTERFACE"
      ? ["source_system", "target_system", "source_field", "target_field"]
      : [];
  return [];
}

export function AppDataProvider({ children }: { children: ReactNode }) {
  const [health, setHealth] = useState<Health | null>(null);
  const [healthDown, setHealthDown] = useState(false);

  const [engagements, setEngagements] = useState<Engagement[]>([]);
  const [engagementId, setEngagementId] = useState<string | null>(null);

  const [selectedControl, setSelectedControl] = useState<ControlId>("1.1");

  const [extracts, setExtracts] = useState<Extract[]>([]);
  const [exceptions, setExceptions] = useState<ExceptionRow[]>([]);
  const [findings, setFindings] = useState<Finding[]>([]);
  const [includeClosed, setIncludeClosed] = useState(false);

  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [lastRunCount, setLastRunCount] = useState<number | null>(null);
  const [lastRunResult, setLastRunResult] = useState<RunResult | null>(null);

  // Saved per-control run configs (FR-0.4). Mirrored from the engagement and
  // updated optimistically on save so the UI pre-fills immediately.
  const [runConfigs, setRunConfigs] = useState<Record<string, Record<string, unknown>>>({});

  const [drafting, setDrafting] = useState(false);

  // Lazy-import toast via a render-prop is awkward; the provider uses a
  // lightweight event emitter so any ToastProvider consumer can subscribe.
  // To keep things simple, toasts are surfaced through a callback the
  // consumer (root layout) wires to useToast. For now we expose nothing
  // and let route components push toasts themselves via useToast where
  // needed. Health bootstrap still runs here.
  const lastEngagementId = useRef<string | null>(null);

  // bootstrap
  useEffect(() => {
    getHealth()
      .then(setHealth)
      .catch(() => setHealthDown(true));
    listEngagements()
      .then((engs) => setEngagements(engs))
      .catch(() => setHealthDown(true));
  }, []);

  const refreshAll = useCallback(async (id: string) => {
    const [exs, excs, fnds] = await Promise.all([
      listExtracts(id),
      listExceptions(id, { includeClosed }),
      listFindings(id),
    ]);
    setExtracts(exs);
    setExceptions(excs);
    setFindings(fnds);
  }, [includeClosed]);

  const refreshExceptions = useCallback(async () => {
    if (!engagementId) return;
    const excs = await listExceptions(engagementId, { includeClosed });
    setExceptions(excs);
  }, [engagementId, includeClosed]);

  // When the includeClosed toggle flips, re-fetch exceptions with the new flag.
  useEffect(() => {
    if (engagementId) {
      listExceptions(engagementId, { includeClosed })
        .then(setExceptions)
        .catch(() => setHealthDown(true));
    }
  }, [includeClosed, engagementId]);

  // Refetch engagement-scoped data only when the id actually changes.
  useEffect(() => {
    if (engagementId === lastEngagementId.current) return;
    lastEngagementId.current = engagementId;
    setRunError(null);
    setLastRunCount(null);
    setLastRunResult(null);
    if (!engagementId) {
      setExtracts([]);
      setExceptions([]);
      setFindings([]);
      setRunConfigs({});
      return;
    }
    // Seed saved run configs from the engagement list (already loaded).
    const eng = engagements.find((e) => e.id === engagementId);
    setRunConfigs(eng?.run_configs ?? {});
    refreshAll(engagementId).catch(() => setHealthDown(true));
  }, [engagementId, refreshAll, engagements]);

  const createEngagement = useCallback(
    async (input: CreateEngagementInput): Promise<Engagement | null> => {
      const eng = await createEngagementFn(input);
      const engs = await listEngagements();
      setEngagements(engs);
      setEngagementId(eng.id);
      setRunConfigs(eng.run_configs ?? {});
      return eng;
    },
    [],
  );

  const runTestForControl = useCallback(
    async (controlId: ControlId, config?: RunConfig) => {
      if (!engagementId) return;
      setRunning(true);
      setRunError(null);
      try {
        const result: RunResult = await runTest(engagementId, controlId, config);
        setLastRunCount(result.exceptions_created);
        setLastRunResult(result);
        await refreshAll(engagementId);
      } catch (e) {
        setRunError(e instanceof Error ? e.message : "Run failed");
        throw e;
      } finally {
        setRunning(false);
      }
    },
    [engagementId, refreshAll],
  );

  const saveRunConfig = useCallback(
    async (controlId: ControlId, config: Record<string, unknown>) => {
      if (!engagementId) return;
      // Optimistic update so the form keeps the saved values immediately.
      setRunConfigs((prev) => {
        const next = { ...prev };
        if (Object.keys(config).length === 0) delete next[controlId];
        else next[controlId] = config;
        return next;
      });
      try {
        const updated = await saveRunConfigFn(engagementId, controlId, config);
        setRunConfigs(updated.run_configs ?? {});
      } catch {
        // Non-fatal: the run still works with the per-run body. Revert to the
        // last known server state by re-reading the engagement list.
        const engs = await listEngagements();
        const eng = engs.find((e) => e.id === engagementId);
        setRunConfigs(eng?.run_configs ?? {});
      }
    },
    [engagementId],
  );

  const draftFinding = useCallback(
    async (exceptionId: string) => {
      setDrafting(true);
      try {
        await generateNarrative(exceptionId);
        if (engagementId) {
          const fnds = await listFindings(engagementId);
          setFindings(fnds);
        }
      } finally {
        setDrafting(false);
      }
    },
    [engagementId],
  );

  const updateFindingPatch = useCallback(
    async (
      findingId: string,
      patch: {
        observation?: string;
        risk?: string;
        root_cause?: string;
        recommendation?: string;
        status?: "draft" | "accepted" | "rejected";
        auditor?: string;
      },
    ) => {
      await updateFinding(findingId, patch);
      if (engagementId) {
        const fnds = await listFindings(engagementId);
        setFindings(fnds);
      }
    },
    [engagementId],
  );

  const remediateException = useCallback(
    async (
      exceptionId: string,
      body: {
        action_type: RemediationActionType;
        ref_value: string;
        reviewer: string;
        note?: string;
      },
    ) => {
      await remediateFn(exceptionId, body);
      // Closed exceptions leave the default list; re-fetch with the current
      // includeClosed flag so the UI reflects the new state.
      if (engagementId) {
        const excs = await listExceptions(engagementId, { includeClosed });
        setExceptions(excs);
      }
    },
    [engagementId, includeClosed],
  );

  const currentEngagement = useMemo(
    () => engagements.find((e) => e.id === engagementId) ?? null,
    [engagements, engagementId],
  );

  const savedRunConfig = useCallback(
    (controlId: ControlId) => runConfigs[controlId],
    [runConfigs],
  );

  const latestExtract = useCallback(
    (module: string, sourceSystem: string) =>
      latestExtractImpl(extracts, module, sourceSystem),
    [extracts],
  );

  const requiredFor = useCallback(
    (controlId: string, sourceSystem: string) =>
      requiredForImpl(controlId, sourceSystem),
    [],
  );

  const exceptionsForControl = useCallback(
    (controlId: string) => exceptions.filter((e) => e.control_id === controlId),
    [exceptions],
  );

  const findingsByException = useMemo(() => {
    const map: Record<string, Finding> = {};
    for (const f of findings) map[f.exception_id] = f;
    return map;
  }, [findings]);

  const acceptedCountForControl = useCallback(
    (controlId: string) =>
      exceptionsForControl(controlId).filter(
        (e) => findingsByException[e.id]?.status === "accepted",
      ).length,
    [exceptionsForControl, findingsByException],
  );

  const slotsForControl = useCallback(
    (controlId: ControlId) => {
      const def = TESTS.find((t) => t.controlId === controlId)!;
      return def.extracts.map((req) => ({
        req,
        extract: engagementId ? latestExtractImpl(extracts, req.module, req.source_system) : null,
        required: requiredForImpl(controlId, req.source_system),
      }));
    },
    [extracts, engagementId],
  );

  const allMappedForControl = useCallback(
    (controlId: ControlId) =>
      slotsForControl(controlId).every((s) => s.extract?.is_mapped),
    [slotsForControl],
  );

  const value: AppDataContextValue = {
    health,
    healthDown,
    engagements,
    engagementId,
    setEngagementId,
    currentEngagement,
    createEngagement,
    selectedControl,
    setSelectedControl,
    extracts,
    exceptions,
    findings,
    includeClosed,
    setIncludeClosed,
    refreshAll,
    refreshExceptions,
    running,
    runError,
    lastRunCount,
    lastRunResult,
    runTestForControl,
    savedRunConfig,
    saveRunConfig,
    drafting,
    draftFinding,
    updateFindingPatch,
    remediateException,
    latestExtract,
    requiredFor,
    exceptionsForControl,
    findingsByException,
    acceptedCountForControl,
    slotsForControl,
    allMappedForControl,
  };

  return <AppDataContext.Provider value={value}>{children}</AppDataContext.Provider>;
}