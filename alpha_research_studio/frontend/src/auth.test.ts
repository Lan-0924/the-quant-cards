import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));
const syncAccount = vi.fn(async () => true);
vi.mock("@/lib/server/sync", () => ({ syncAccount }));
vi.mock("next-auth", () => ({
  default: () => ({ handlers: {}, auth: vi.fn(), signIn: vi.fn(), signOut: vi.fn() }),
}));
vi.mock("next-auth/providers/google", () => ({ default: { id: "google" } }));
vi.mock("next-auth/providers/credentials", () => ({ default: (c: unknown) => c }));

const { authConfig } = await import("./auth");
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const signIn = authConfig.callbacks!.signIn! as (args: any) => Promise<boolean | string>;
const google = { provider: "google", type: "oidc", providerAccountId: "g-1" };

describe("signIn callback (Google)", () => {
  beforeEach(() => syncAccount.mockClear());

  it("syncs a verified Google account", async () => {
    const profile = { sub: "g-1", email: "a@example.com", email_verified: true, name: "A" };
    await expect(signIn({ account: google, profile, user: {} })).resolves.toBe(true);
    expect(syncAccount).toHaveBeenCalledWith({ provider: "google", sub: "g-1", email: "a@example.com", name: "A" });
  });

  it.each([
    ["unverified e-mail", { sub: "g-1", email: "a@example.com", email_verified: false }],
    ["missing verification flag", { sub: "g-1", email: "a@example.com" }],
    ["missing e-mail", { sub: "g-1", email_verified: true }],
    ["missing subject", { email: "a@example.com", email_verified: true }],
  ])("refuses %s without calling the backend", async (_label, profile) => {
    await expect(signIn({ account: google, profile, user: {} })).resolves.toBe(false);
    expect(syncAccount).not.toHaveBeenCalled();
  });

  it("refuses unknown providers", async () => {
    await expect(signIn({ account: { provider: "github" }, profile: {}, user: {} })).resolves.toBe(false);
    expect(syncAccount).not.toHaveBeenCalled();
  });
});
