import type { ExceptionRow } from "@/lib/types";
import type { TestDef } from "@/lib/tests";
import {
  Results1_1,
  Results1_2,
  Results1_3,
  Results1_4,
  Results1_5,
  Results2_1,
  Results2_2,
  Results3_1,
  Results3_2,
  Results4_3,
} from "./widgets";

// Maps a control id to its tailored result widget. Each widget is a React
// component (not a function call) because several use the useBreakdown hook.
// Only T-3.1 consumes the run's `metrics`; the others derive purely from the
// exception register.
const WIDGETS: Partial<
  Record<
    TestDef["controlId"],
    React.ComponentType<{ exceptions: ExceptionRow[]; metrics?: Record<string, unknown> }>
  >
> = {
  "1.1": Results1_1,
  "1.2": Results1_2,
  "1.3": Results1_3,
  "1.4": Results1_4,
  "1.5": Results1_5,
  "2.1": Results2_1,
  "2.2": Results2_2,
  "3.1": Results3_1,
  "3.2": Results3_2,
  "4.3": Results4_3,
};

export function TestResults({
  controlId,
  exceptions,
  metrics,
}: {
  controlId: TestDef["controlId"];
  exceptions: ExceptionRow[];
  metrics?: Record<string, unknown>;
}) {
  const Widget = WIDGETS[controlId];
  if (!Widget) return null;
  return (
    <div className="mb-6">
      <Widget exceptions={exceptions} metrics={metrics} />
    </div>
  );
}