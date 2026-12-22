import { describe, expect, it, vi } from "vitest";

import { ApiError, apiFetch, describeError } from "./client";

async function caught(p: Promise<unknown>): Promise<ApiError> {
  try {
    await p;
  } catch (e) {
    return e as ApiError;
  }
  throw new Error("expected rejection");
}

function respond(status: number, body: unknown, headers: Record<string, string> = {}) {
  return vi.fn(async () =>
    new Response(body === undefined ? null : JSON.stringify(body), {
      status,
      headers: { "content-type": "application/json", ...headers },
    }),
  ) as unknown as typeof fetch & ReturnType<typeof vi.fn>;
}

describe("apiFetch", () => {
  it("calls the same-origin proxy and parses JSON", async () => {
    const f = respond(200, { ok: true });
    await expect(apiFetch("registry/operators", { fetchImpl: f })).resolves.toEqual({ ok: true });
    expect(f).toHaveBeenCalledWith("/api/studio/registry/operators", expect.objectContaining({ method: "GET" }));
  });

  it("turns structured errors into ApiError with span and retry-after", async () => {
    const f = respond(
      503,
      { error: { code: "queue_full", message: "the simulation queue is full", span: [1, 4] } },
      { "retry-after": "60" },
    );
    const err = await caught(apiFetch("simulations", { method: "POST", body: {}, fetchImpl: f }));
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(503);
    expect(err.code).toBe("queue_full");
    expect(err.span).toEqual([1, 4]);
    expect(err.isBusy).toBe(true);
    expect(describeError(err)).toContain("retry in ~60s");
  });

  it("recognises sign-in errors and quota errors", async () => {
    const e401 = await caught(apiFetch("alphas", { fetchImpl: respond(401, { error: { code: "sign_in_required", message: "sign in" } }) }));
    expect(e401.isSignInRequired).toBe(true);
    const e429 = await caught(apiFetch("simulations", { fetchImpl: respond(429, { error: { code: "user_daily_limit", message: "limit" } }) }));
    expect(e429.isQuota).toBe(true);
  });

  it("handles non-JSON server errors and network failures", async () => {
    const html = vi.fn(async () => new Response("<html>bad gateway</html>", { status: 502 })) as unknown as typeof fetch;
    const e = await caught(apiFetch("x", { fetchImpl: html }));
    expect(e.code).toBe("http_502");
    const down = vi.fn(async () => {
      throw new TypeError("fetch failed");
    }) as unknown as typeof fetch;
    const n = await caught(apiFetch("x", { fetchImpl: down }));
    expect(n.code).toBe("network_error");
  });

  it("returns undefined for 204", async () => {
    const f = vi.fn(async () => new Response(null, { status: 204 })) as unknown as typeof fetch;
    await expect(apiFetch("alphas/1", { method: "DELETE", fetchImpl: f })).resolves.toBeUndefined();
  });
});
