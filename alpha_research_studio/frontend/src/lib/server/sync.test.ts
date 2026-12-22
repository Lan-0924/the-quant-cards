// @vitest-environment node
import { decodeJwt } from "jose";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));

import { syncAccount } from "./sync";

describe("syncAccount (first sign-in account creation)", () => {
  beforeEach(() => {
    vi.stubEnv("STUDIO_BACKEND_URL", "http://backend.internal:8800/");
    vi.stubEnv("STUDIO_API_KEY", "server-key");
    vi.stubEnv("STUDIO_IDENTITY_JWT_SECRET", "test-identity-secret-0123456789abcdef012345");
  });
  afterEach(() => vi.unstubAllEnvs());

  it("posts a signed identity to /auth/sync with the proxy key", async () => {
    const f = vi.fn(async () => new Response("{}", { status: 200 }));
    const ok = await syncAccount({ provider: "google", sub: "g-1", email: "a@example.com", name: "A" }, f as unknown as typeof fetch);
    expect(ok).toBe(true);
    const [url, init] = f.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://backend.internal:8800/api/v1/auth/sync");
    const headers = init.headers as Record<string, string>;
    expect(headers["x-api-key"]).toBe("server-key");
    expect(decodeJwt(headers["x-studio-identity"]).sub).toBe("g-1");
  });

  it("refuses sign-in when the backend rejects or is unreachable", async () => {
    expect(await syncAccount({ provider: "google", sub: "g", email: "e@x.io" }, vi.fn(async () => new Response("", { status: 403 })) as unknown as typeof fetch)).toBe(false);
    expect(
      await syncAccount(
        { provider: "google", sub: "g", email: "e@x.io" },
        vi.fn(async () => {
          throw new TypeError("down");
        }) as unknown as typeof fetch,
      ),
    ).toBe(false);
  });

  it("refuses sign-in when the frontend is misconfigured", async () => {
    vi.stubEnv("STUDIO_API_KEY", "");
    expect(await syncAccount({ provider: "google", sub: "g", email: "e@x.io" }, vi.fn() as unknown as typeof fetch)).toBe(false);
  });
});
