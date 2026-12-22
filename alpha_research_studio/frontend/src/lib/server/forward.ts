/**
 * Pure helpers for the backend-for-frontend proxy (`/api/studio/[...path]`). Kept free of
 * Next.js runtime imports so they can be unit-tested.
 */

export const ALLOWED_METHODS = new Set(["GET", "POST", "PATCH", "DELETE"]);
export const STATE_CHANGING = new Set(["POST", "PATCH", "DELETE"]);
export const MAX_BODY_BYTES = 64 * 1024;

/** Request headers copied from the browser. Everything else (cookies, auth, x-studio-*) is dropped. */
const FORWARDED_REQUEST_HEADERS = ["content-type", "accept"];
/** Response headers copied back to the browser. */
const FORWARDED_RESPONSE_HEADERS = ["content-type", "retry-after", "x-request-id"];

const SEGMENT = /^[A-Za-z0-9_.-]{1,128}$/;

/** Validate path segments: no traversal, no empty or odd characters. Returns null if invalid. */
export function backendPath(segments: string[]): string | null {
  if (segments.length === 0 || segments.length > 8) return null;
  for (const seg of segments) {
    if (!SEGMENT.test(seg) || seg === "." || seg === "..") return null;
  }
  return segments.join("/");
}

/**
 * Client IP as set by the hosting edge. On Vercel, `x-forwarded-for` / `x-real-ip` are
 * written by Vercel's proxy (client-supplied values are overwritten); locally they are
 * absent and the loopback address is used.
 */
export function clientIpFrom(headers: Headers): string {
  const xff = headers.get("x-forwarded-for");
  if (xff) {
    const first = xff.split(",")[0]?.trim();
    if (first) return first;
  }
  const real = headers.get("x-real-ip")?.trim();
  return real || "127.0.0.1";
}

/** CSRF defence for cookie-authenticated, state-changing requests. */
export function originAllowed(method: string, headers: Headers, expectedOrigin: string): boolean {
  if (!STATE_CHANGING.has(method)) return true;
  const origin = headers.get("origin");
  return origin !== null && origin === expectedOrigin;
}

export interface UpstreamHeaderInput {
  incoming: Headers;
  apiKey: string;
  identityToken: string | null;
  clientIp: string;
  requestId: string;
}

export function upstreamHeaders({ incoming, apiKey, identityToken, clientIp, requestId }: UpstreamHeaderInput): Headers {
  const out = new Headers();
  for (const name of FORWARDED_REQUEST_HEADERS) {
    const value = incoming.get(name);
    if (value) out.set(name, value);
  }
  out.set("x-api-key", apiKey);
  out.set("x-studio-client-ip", clientIp);
  out.set("x-request-id", requestId);
  if (identityToken) out.set("x-studio-identity", identityToken);
  return out;
}

export function downstreamHeaders(upstream: Headers): Headers {
  const out = new Headers({ "cache-control": "no-store" });
  for (const name of FORWARDED_RESPONSE_HEADERS) {
    const value = upstream.get(name);
    if (value) out.set(name, value);
  }
  return out;
}

export function errorJson(status: number, code: string, message: string): Response {
  return new Response(JSON.stringify({ error: { code, message } }), {
    status,
    headers: { "content-type": "application/json", "cache-control": "no-store" },
  });
}
