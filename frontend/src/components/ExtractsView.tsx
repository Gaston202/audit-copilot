"use client";

import type { ExtractRequirement, TestDef } from "@/lib/tests";
import type { Extract } from "@/lib/types";
import { ExtractUploader } from "./ExtractUploader";
import { SectionHeader } from "./ui/SectionHeader";

export interface ExtractSlot {
  req: ExtractRequirement;
  extract: Extract | null;
  required: string[];
}

interface ExtractsViewProps {
  engagementId: string;
  controlId: TestDef["controlId"];
  slots: ExtractSlot[];
  onChanged: () => void;
}

export function ExtractsView({ engagementId, controlId, slots, onChanged }: ExtractsViewProps) {
  return (
    <div className="px-6 lg:px-10 py-8 max-w-[80rem] mx-auto">
      <SectionHeader
        number="01"
        label="File extracts"
        description="Upload each required extract for this test, then map detected columns to the canonical schema. Files are validated, hashed and stored in a sandbox."
      />
      <div className={`grid gap-4 ${slots.length > 1 ? "md:grid-cols-2" : "max-w-2xl"}`}>
        {slots.map((s, i) => (
          <ExtractUploader
            key={`${s.req.module}-${s.req.source_system}`}
            engagementId={engagementId}
            requirement={s.req}
            index={i}
            existing={s.extract}
            requiredCanonical={s.required}
            onChanged={onChanged}
          />
        ))}
      </div>

      <p className="mt-6 text-2xs text-text-subtle">
        Active control · test {controlId} · {slots.length} required extract(s)
      </p>
    </div>
  );
}