"use client";

// Auth context — holds the authenticated user, exposes login/logout, and on
// mount validates a stored token via /auth/me (P1 #5). The shell uses `user` to
// gate the app chrome: unauthenticated visitors are redirected to /login before
// any data-fetching provider mounts, so listEngagements never fires against a
// missing token.

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { clearToken, fetchMe, getToken, login as loginFn, setToken } from "@/lib/auth";
import type { User } from "@/lib/types";

interface AuthContextValue {
  user: User | null;
  /** True until the initial /auth/me validation resolves; the shell shows a
   * loading state while this is false to avoid a flash of the login page. */
  ready: boolean;
  login: (email: string, password: string) => Promise<User>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within an AuthProvider");
  return ctx;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);

  // Validate any stored token once on mount. A missing/expired token leaves
  // user=null (the shell redirects to /login); a valid one hydrates the user.
  useEffect(() => {
    let cancelled = false;
    if (!getToken()) {
      setReady(true);
      return;
    }
    fetchMe(false)
      .then((u) => {
        if (!cancelled) setUser(u);
      })
      .catch(() => {
        if (!cancelled) {
          clearToken();
          setUser(null);
        }
      })
      .finally(() => {
        if (!cancelled) setReady(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (email: string, password: string): Promise<User> => {
    const token = await loginFn(email, password);
    setToken(token.access_token);
    setUser(token.user);
    return token.user;
  }, []);

  const logout = useCallback(() => {
    clearToken();
    setUser(null);
    // Full reload to drop any app data state bound to the prior session.
    if (typeof window !== "undefined") window.location.assign("/login");
  }, []);

  return (
    <AuthContext.Provider value={{ user, ready, login, logout }}>{children}</AuthContext.Provider>
  );
}