import type { NextRequest } from "next/server";

import { auth } from "@/auth";
import { serverEnv } from "@/lib/server/env";
import {
  ALLOWED_METHODS,
  MAX_BODY_BYTES,
  backendPath,
  clientIpFrom,
  downstreamHeaders,
  errorJson,
  originAllowed,
  upstreamHeaders,
} from "@/lib/server/forward";
import { mintIdentityToken } from "@/lib/server/identity";

/**
 * Backend-for-frontend proxy. The browser only ever calls `/api/studio/...`; this handler
 * forwards to the simulation backend with the server-side API key, a 60 s identity token
 * derived from the Auth.js session, and the edge-provided client IP. No computation runs here.
 */
export const dynamic = "force-dynamic";

async function forward(request: NextRequest, ctx: { params: Promise<{ path: string[] }> }): Promise<Response> {
  const method = request.method.toUpperCase();
  if (!ALLOWED_METHODS.has(method)) return errorJson(405, "method_not_allowed", "method not allowed");

  const { path } = await ctx.params;
  const target = backendPath(path);
  if (!target) return errorJson(404, "not_found", "unknown endpoint");

  if (!originAllowed(method, request.headers, request.nextUrl.origin)) {
    return errorJson(403, "bad_origin", "cross-site request rejected");
  }

  let env;
  try {
    env = serverEnv();
  } catch {
    return errorJson(503, "frontend_misconfigured", "the research service is not configured");
  }

  let body: string | undefined;
  if (method !== "GET") {
    body = await request.text();
    if (new TextEncoder().encode(body).length > MAX_BODY_BYTES) {
      return errorJson(413, "payload_too_large", "request body too large");
    }
  }

  const session = await auth();
  let identityToken: string | null = null;
  if (session?.user?.studioSub && session.user.email && session.user.studioProvider) {
    identityToken = await mintIdentityToken(
      {
        provider: session.user.studioProvider,
        sub: session.user.studioSub,
        email: session.user.email,
        name: session.user.name ?? null,
      },
      env.identitySecret,
    );
  }

  const requestId = crypto.randomUUID().replace(/-/g, "").slice(0, 16);
  const url = `${env.backendUrl}/api/v1/${target}${request.nextUrl.search}`;
  let upstream: Response;
  try {
    upstream = await fetch(url, {
      method,
      headers: upstreamHeaders({
        incoming: request.headers,
        apiKey: env.apiKey,
        identityToken,
        clientIp: clientIpFrom(request.headers),
        requestId,
      }),
      body,
      cache: "no-store",
      redirect: "manual",
      signal: AbortSignal.timeout(30_000),
    });
  } catch {
    return errorJson(502, "backend_unavailable", "the research service is unreachable, please try again shortly");
  }

  return new Response(upstream.body, { status: upstream.status, headers: downstreamHeaders(upstream.headers) });
}

export const GET = forward;
export const POST = forward;
export const PATCH = forward;
export const DELETE = forward;
