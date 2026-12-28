"use client";

import { useState } from "react";
import { ChevronDown } from "lucide-react";
import { useAppData } from "@/providers/AppDataContext";
import { StatusDot } from "@/components/ui/Badge";

export function HealthBadge() {
  const { health, healthDown } = useAppData();
  const [open, setOpen] = useState(false);
  const ok = !healthDown;

  // Model status: if we have no health payload yet, treat as unknown (not down).
  // Once loaded, `model_reachable` reflects the Ollama probe — false means
  // narratives will fall back to blank manual drafts (NFR-R3 visibility).
  const modelKnown = !!health;
  const modelOk = health?.model_reachable ?? true;
  const providerLabel =
    health?.model_provider === "ollama-cloud" ? "Ollama Cloud" : "Local Ollama";

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-2xs text-text-muted hover:bg-surface-2 hover:text-text transition-colors duration-fast"
      >
        <StatusDot ok={ok} label={ok ? "Backend online" : "Backend offline"} />
        <span className="flex-1 text-left">{ok ? "Backend online" : "Backend offline"}</span>
        <ChevronDown size={12} />
      </button>
      {open && (
        <div
          role="menu"
          className="absolute bottom-full left-0 mb-1 w-64 rounded-md border border-border bg-surface shadow-lg p-2 text-xs"
        >
          <div className="flex items-center gap-2 px-1 py-1">
            <StatusDot ok={ok} />
            <span>{ok ? "Backend online" : "Backend offline"}</span>
          </div>
          {health && (
            <>
              <div className="flex items-center gap-2 px-1 py-1">
                <StatusDot ok={health.database === "ok"} />
                <span>Postgres {health.database === "ok" ? "connected" : "error"}</span>
              </div>
              <div className="flex items-center gap-2 px-1 py-1">
                <StatusDot ok={modelOk} />
                <span>
                  {providerLabel} {modelOk ? "reachable" : "unreachable"}
                </span>
              </div>
              <div className="px-1 py-1 text-text-subtle truncate">Model · {health.ollama_model}</div>
              {!modelOk && (
                <p className="px-1 py-1 text-2xs text-text-subtle leading-relaxed">
                  Narratives will fall back to blank manual drafts until the model
                  is reachable.
                </p>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}