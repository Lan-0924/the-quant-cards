// @vitest-environment node
import { jwtVerify } from "jose";
import { describe, expect, it } from "vitest";

import { IDENTITY_AUDIENCE, IDENTITY_ISSUER, mintIdentityToken } from "./identity";

const secret = "test-identity-secret-0123456789abcdef012345";

describe("mintIdentityToken", () => {
  it("produces an HS256 token the backend contract accepts", async () => {
    const now = Math.floor(Date.now() / 1000);
    const token = await mintIdentityToken(
      { provider: "google", sub: "google-123", email: "a@example.com", name: "A" },
      secret,
      now,
    );
    const { payload, protectedHeader } = await jwtVerify(token, new TextEncoder().encode(secret), {
      issuer: IDENTITY_ISSUER,
      audience: IDENTITY_AUDIENCE,
    });
    expect(protectedHeader.alg).toBe("HS256");
    expect(payload.sub).toBe("google-123");
    expect(payload.email).toBe("a@example.com");
    expect(payload.provider).toBe("google");
    expect(payload.exp! - payload.iat!).toBe(60);
  });

  it("cannot be verified with another secret", async () => {
    const token = await mintIdentityToken({ provider: "google", sub: "s", email: "e@x.io" }, secret);
    await expect(jwtVerify(token, new TextEncoder().encode("other-secret-0123456789abcdef0123456789"))).rejects.toThrow();
  });
});
