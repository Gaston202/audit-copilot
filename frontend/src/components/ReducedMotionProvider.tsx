"use client";

import { MotionConfig } from "framer-motion";

/**
 * Gates framer-motion animations on the user's OS reduced-motion
 * preference (`reducedMotion="user"`). CSS transitions are handled
 * separately by the prefers-reduced-motion block in globals.css, but
 * framer drives transforms via JS (rAF), which CSS can't override —
 * so this provider is required to actually neutralise them.
 * Skill rule §1 reduced-motion / §7 motion.
 */
export function ReducedMotionProvider({ children }: { children: React.ReactNode }) {
  return <MotionConfig reducedMotion="user">{children}</MotionConfig>;
}