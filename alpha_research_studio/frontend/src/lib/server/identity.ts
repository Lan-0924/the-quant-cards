import { SignJWT } from "jose";

export interface StudioIdentity {
  provider: "google" | "dev";
  sub: string;
  email: string;
  name?: string | null;
}

export const IDENTITY_ISSUER = "studio-proxy";
export const IDENTITY_AUDIENCE = "studio-backend";
export const IDENTITY_LIFETIME_S = 60;

/**
 * Mint the short-lived identity token the backend trusts (HS256, 60 s). It is created on the
 * server for each proxied request and never reaches the browser.
 */
export async function mintIdentityToken(
  identity: StudioIdentity,
  secret: string,
  now: number = Math.floor(Date.now() / 1000),
): Promise<string> {
  const claims: Record<string, unknown> = { email: identity.email, provider: identity.provider };
  if (identity.name) claims.name = identity.name;
  return new SignJWT(claims)
    .setProtectedHeader({ alg: "HS256", typ: "JWT" })
    .setIssuer(IDENTITY_ISSUER)
    .setAudience(IDENTITY_AUDIENCE)
    .setSubject(identity.sub)
    .setIssuedAt(now)
    .setExpirationTime(now + IDENTITY_LIFETIME_S)
    .sign(new TextEncoder().encode(secret));
}
