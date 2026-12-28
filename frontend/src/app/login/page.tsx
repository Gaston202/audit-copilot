"use client";

// Login page (P1 #5). Self-contained — rendered without the app chrome by the
// AppShell, so an unauthenticated visitor lands here before any data provider
// mounts. On success the token is stored (via AuthContext) and the user is
// sent to the engagement list.

import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { useAuth } from "@/providers/AuthContext";
import { useToast } from "@/components/ToastProvider";
import { Button } from "@/components/ui/Button";
import { AuthError } from "@/lib/auth";

export default function LoginPage() {
  const { user, ready, login } = useAuth();
  const router = useRouter();
  const toast = useToast();
  const [email, setEmail] = useState("auditor@itgc.local");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // Already authenticated → no need to log in again.
  useEffect(() => {
    if (ready && user) router.replace("/");
  }, [ready, user, router]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      await login(email, password);
      router.replace("/");
    } catch (err) {
      const msg =
        err instanceof AuthError ? err.detail : err instanceof Error ? err.message : "Login failed";
      toast.push({ tone: "error", title: "Sign-in failed", message: msg });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-surface-2 px-4">
      <div className="w-full max-w-sm">
        <div className="mb-8 text-center">
          <div className="inline-flex h-12 w-12 items-center justify-center rounded-lg bg-accent text-accent-fg font-bold text-lg">
            ITGC
          </div>
          <h1 className="mt-4 text-xl font-semibold tracking-tight text-text">
            ITGC Case File
          </h1>
          <p className="mt-1 text-sm text-text-muted">
            Sign in to the automated IT General Controls workspace.
          </p>
        </div>

        <form
          onSubmit={onSubmit}
          className="rounded-lg border border-border bg-surface p-6 shadow-sm space-y-4"
        >
          <label className="block">
            <span className="block text-xs font-medium text-text-muted mb-1.5">Email</span>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoComplete="username"
              className="w-full h-9 rounded-md border border-border bg-surface px-3 text-sm text-text placeholder:text-text-subtle focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
            />
          </label>
          <label className="block">
            <span className="block text-xs font-medium text-text-muted mb-1.5">Password</span>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              className="w-full h-9 rounded-md border border-border bg-surface px-3 text-sm text-text placeholder:text-text-subtle focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
            />
          </label>

          <Button type="submit" variant="primary" className="w-full" loading={submitting}>
            Sign in
          </Button>

          <p className="text-xs text-text-subtle leading-relaxed pt-1">
            Demo credentials seeded on startup —{" "}
            <span className="font-mono text-text-muted">auditor@itgc.local</span> /{" "}
            <span className="font-mono text-text-muted">auditor-demo-2026</span>. Disable seeding in
            production via <span className="font-mono">AUTH_SEED_DEMO_USERS=false</span>.
          </p>
        </form>
      </div>
    </div>
  );
}