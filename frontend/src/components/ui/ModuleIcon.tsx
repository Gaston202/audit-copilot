import {
  KeyRound,
  GitPullRequestArrow,
  DatabaseBackup,
  Network,
  type LucideIcon,
} from "lucide-react";
import type { ModuleIdentity } from "@/lib/tests";

// Lucide icons are named exports, so resolve by the name stored on the module
// identity. Keeps the call sites agnostic (no big import-per-icon map at each
// consumer) and tree-shakes to just the four we use.
const ICONS: Record<ModuleIdentity["icon"], LucideIcon> = {
  KeyRound,
  GitPullRequestArrow,
  DatabaseBackup,
  Network,
};

export function ModuleIcon({
  identity,
  size = 15,
  className,
}: {
  identity: ModuleIdentity;
  size?: number;
  className?: string;
}) {
  const Icon = ICONS[identity.icon];
  return <Icon size={size} className={className} style={{ color: `rgb(var(${identity.accent}))` }} />;
}

/** Inline style helper for tinting a surface with the module accent (subtle bg +
 * colored left border / chip). Returns a CSS style object keyed by var name. */
export function moduleAccentVar(identity: ModuleIdentity): string {
  return identity.accent;
}

export function moduleSubtleVar(identity: ModuleIdentity): string {
  // Every module accent has a paired `*-subtle` token.
  return `${identity.accent}-subtle`;
}