import "server-only";

/**
 * Server-side environment. Read lazily (at request time) so `next build` does not require
 * secrets. None of these values is ever sent to the browser.
 */
export interface ServerEnv {
  backendUrl: string;
  apiKey: string;
  identitySecret: string;
  devLogin: boolean;
  maintenanceGate: { user: string; password: string } | null;
}

function required(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`missing required environment variable ${name}`);
  return value;
}

/** The local test identity is allowed only outside Vercel and only when explicitly enabled. */
export function devLoginEnabled(): boolean {
  return process.env.STUDIO_DEV_LOGIN === "1" && !process.env.VERCEL;
}

export function serverEnv(): ServerEnv {
  const gate = process.env.STUDIO_MAINTENANCE_GATE;
  let maintenanceGate: ServerEnv["maintenanceGate"] = null;
  if (gate) {
    const idx = gate.indexOf(":");
    if (idx > 0) maintenanceGate = { user: gate.slice(0, idx), password: gate.slice(idx + 1) };
  }
  return {
    backendUrl: required("STUDIO_BACKEND_URL").replace(/\/+$/, ""),
    apiKey: required("STUDIO_API_KEY"),
    identitySecret: required("STUDIO_IDENTITY_JWT_SECRET"),
    devLogin: devLoginEnabled(),
    maintenanceGate,
  };
}
