import { serverEnv } from "@/lib/server/env";
import { mintIdentityToken, type StudioIdentity } from "@/lib/server/identity";

/**
 * Create (first sign-in) or refresh the studio account on the backend. Returns false when
 * the backend refuses or is unreachable, which makes Auth.js abort the sign-in.
 */
export async function syncAccount(identity: StudioIdentity, fetchImpl: typeof fetch = fetch): Promise<boolean> {
  try {
    const env = serverEnv();
    const token = await mintIdentityToken(identity, env.identitySecret);
    const res = await fetchImpl(`${env.backendUrl}/api/v1/auth/sync`, {
      method: "POST",
      headers: { "x-api-key": env.apiKey, "x-studio-identity": token, accept: "application/json" },
      cache: "no-store",
      signal: AbortSignal.timeout(10_000),
    });
    return res.ok;
  } catch {
    return false;
  }
}
