// Runtime reverse-proxy: same-origin /api/* -> ${BACKEND_URL}/*
//
// Why a route handler and not `rewrites()`: Next.js evaluates rewrites() once
// at build time and writes them to ROUTES_MANIFEST, so a `process.env.BACKEND_URL`
// in a rewrite destination would be baked into the image (same problem as
// NEXT_PUBLIC_*). A route handler runs on the Node server per request and reads
// process.env.BACKEND_URL at runtime, so ONE image works in every environment
// and the backend URL can change without rebuilding.
//
// The backend's own routes live at the root (e.g. /health, /engagements), so we
// strip the leading /api and forward the rest verbatim, including the query string.

import type { NextRequest } from "next/server";

export const dynamic = "force-dynamic";
// The proxy must never be cached/statically rendered — it depends on a runtime env.
export const revalidate = 0;

const HOP_BY_HOP = new Set([
  "connection",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailers",
  "transfer-encoding",
  "upgrade",
  "host",
  "content-length", // let fetch recompute from the streamed body
]);

function forwardHeaders(req: NextRequest): Headers {
  const h = new Headers();
  req.headers.forEach((value, key) => {
    if (!HOP_BY_HOP.has(key.toLowerCase())) h.set(key, value);
  });
  return h;
}

function responseHeaders(upstream: Response): Headers {
  const h = new Headers();
  upstream.headers.forEach((value, key) => {
    if (!HOP_BY_HOP.has(key.toLowerCase())) h.set(key, value);
  });
  return h;
}

async function proxy(req: NextRequest, path: string[]): Promise<Response> {
  const backend = process.env.BACKEND_URL || "http://localhost:8000";
  const url = `${backend}/${path.join("/")}${req.nextUrl.search}`;

  const init: RequestInit & { duplex?: "half" } = {
    method: req.method,
    headers: forwardHeaders(req),
  };
  // Forward a body for any method that may carry one. GET/HEAD never do, but
  // DELETE can (e.g. SEC-5 purge sends {"confirm": true}), so it must NOT be
  // excluded here. Streaming the request body preserves multipart/form-data
  // uploads (the content-type header, with its boundary, is forwarded above)
  // and JSON bodies alike.
  if (req.method !== "GET" && req.method !== "HEAD") {
    init.body = req.body;
    init.duplex = "half";
  }

  const upstream = await fetch(url, init);
  // Stream the upstream body straight back so file downloads work unchanged.
  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: responseHeaders(upstream),
  });
}

type Ctx = { params: { path: string[] } };

export function GET(req: NextRequest, ctx: Ctx) {
  return proxy(req, ctx.params.path);
}
export function POST(req: NextRequest, ctx: Ctx) {
  return proxy(req, ctx.params.path);
}
export function PUT(req: NextRequest, ctx: Ctx) {
  return proxy(req, ctx.params.path);
}
export function PATCH(req: NextRequest, ctx: Ctx) {
  return proxy(req, ctx.params.path);
}
export function DELETE(req: NextRequest, ctx: Ctx) {
  return proxy(req, ctx.params.path);
}