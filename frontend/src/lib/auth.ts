// Local JWT auth — token storage, login, current-user, and an authenticated
// fetch wrapper used by every API call (P1 #5). The token lives in localStorage
// under `itgc-token`; `authedFetch` injects the `Authorization: Bearer` header on
// every request and, on a 401, clears the token and bounces to /login so a
// session that expired mid-use is handled gracefully.

const TOKEN_KEY = "itgc-token";
const BASE = "/api";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: "auditor" | "reviewer" | "admin";
}

export interface TokenOut {
  access_token: string;
  token_type: "bearer";
  user: User;
}

export class AuthError extends Error {
  status: number;
  detail: string;
  constructor(status: number, detail: string) {
    super(`Auth ${status}: ${detail}`);
    this.status = status;
    this.detail = detail;
  }
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  window.localStorage.removeItem(TOKEN_KEY);
}

async function readError(res: Response): Promise<string> {
  let detail = `${res.status} ${res.statusText}`;
  try {
    const body = await res.json();
    detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
  } catch {
    /* keep default */
  }
  return detail;
}

/** Exchange email + password for a signed JWT. Uses plain fetch (no token yet)
 * and never triggers the 401 redirect — a bad login is the caller's to surface. */
export async function login(email: string, password: string): Promise<TokenOut> {
  const res = await fetch(`${BASE}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) throw new AuthError(res.status, await readError(res));
  return (await res.json()) as TokenOut;
}

/** Load the authenticated user from /auth/me. Suppresses the 401 redirect so the
 * AuthContext can decide what to do (a missing/expired token → user=null → the
 * shell redirects to /login). */
export async function fetchMe(redirectOn401 = false): Promise<User | null> {
  const token = getToken();
  if (!token) return null;
  const res = await authedFetch(`${BASE}/auth/me`, { redirectOn401 });
  if (res.status === 401) return null;
  if (!res.ok) throw new AuthError(res.status, await readError(res));
  return (await res.json()) as User;
}

/** fetch() wrapper that injects the bearer token and handles 401 by clearing the
 * token and navigating to /login (unless `redirectOn401` is false). Returns the
 * raw Response so callers can stream blobs or parse JSON as needed. */
export async function authedFetch(
  input: string,
  init: RequestInit & { redirectOn401?: boolean } = {},
): Promise<Response> {
  const { redirectOn401 = true, headers: initHeaders, ...rest } = init;
  const headers = new Headers(initHeaders || {});
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const res = await fetch(input, { ...rest, headers });
  if (res.status === 401 && redirectOn401 && typeof window !== "undefined") {
    clearToken();
    if (!window.location.pathname.startsWith("/login")) {
      window.location.assign("/login");
    }
  }
  return res;
}

/** Download a protected resource (PDF / CSV / JSON) by fetching it with the
 * bearer token and triggering a browser download from the blob. Plain `<a
 * href>` anchors can't attach an Authorization header, so authenticated exports
 * must go through here. The filename is taken from Content-Disposition when the
 * backend provides one. */
export async function downloadFile(url: string): Promise<void> {
  const res = await authedFetch(url);
  if (!res.ok) {
    const detail = await readError(res);
    throw new AuthError(res.status, detail);
  }
  const blob = await res.blob();
  const disposition = res.headers.get("content-disposition") || "";
  const match = /filename="?([^";]+)"?/i.exec(disposition);
  const filename = match ? match[1] : "download";
  const objectUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = objectUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(objectUrl);
}