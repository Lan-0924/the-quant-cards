import "server-only";

import { serverEnv } from "./env";

export type BackendResult<T> = { ok: true; data: T } | { ok: false; status: number; message: string };

/**
 * Server-side GET of a public backend resource (documentation, dataset metadata) for server
 * components. Responses are cached and revalidated, so documentation pages rarely reach the
 * backend. Never used for user data.
 */
export async function backendGet<T>(path: string, revalidate = 300): Promise<BackendResult<T>> {
  let env;
  try {
    env = serverEnv();
  } catch {
    return { ok: false, status: 503, message: "the site is not configured to reach the research service" };
  }
  try {
    const res = await fetch(`${env.backendUrl}/api/v1/${path.replace(/^\/+/, "")}`, {
      headers: { "x-api-key": env.apiKey, accept: "application/json" },
      next: { revalidate },
      signal: AbortSignal.timeout(15_000),
    });
    if (!res.ok) {
      const body = (await res.json().catch(() => null)) as { error?: { message?: string } } | null;
      return { ok: false, status: res.status, message: body?.error?.message ?? `request failed (${res.status})` };
    }
    return { ok: true, data: (await res.json()) as T };
  } catch {
    return { ok: false, status: 502, message: "the research service could not be reached" };
  }
}
