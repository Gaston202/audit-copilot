"use client";

import { useEffect } from "react";
import { useParams } from "next/navigation";
import { useAppData } from "@/providers/AppDataContext";
import { RunPanel } from "@/components/RunPanel";
import { TESTS, type TestDef } from "@/lib/tests";

export default function RunPage() {
  const params = useParams<{ controlId: string }>();
  const {
    selectedControl,
    setSelectedControl,
    currentEngagement,
    running,
    runError,
    lastRunCount,
    lastRunResult,
    allMappedForControl,
    runTestForControl,
    exceptionsForControl,
    findingsByException,
    acceptedCountForControl,
  } = useAppData();

  useEffect(() => {
    const valid = TESTS.map((t) => t.controlId);
    if (params?.controlId && valid.includes(params.controlId as TestDef["controlId"])) {
      setSelectedControl(params.controlId as TestDef["controlId"]);
    }
  }, [params?.controlId, setSelectedControl]);

  if (!currentEngagement) return null;

  return (
    <RunPanel
      controlId={selectedControl}
      allMapped={allMappedForControl(selectedControl)}
      running={running}
      runError={runError}
      lastRunCount={lastRunCount}
      lastRunResult={lastRunResult}
      acceptedCount={acceptedCountForControl(selectedControl)}
      exceptions={exceptionsForControl(selectedControl)}
      findingsByException={findingsByException}
      onRun={(config) => runTestForControl(selectedControl, config)}
    />
  );
}