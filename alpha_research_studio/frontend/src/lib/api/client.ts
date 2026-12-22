/**
 * Browser-side API client. Every call goes to the same-origin proxy `/api/studio/...`;
 * the backend URL and API key never reach the browser.
 */

export interface ApiErrorBody {
  code: string;
  message: string;
  span?: [number, number];
  details?: Record<string, unknown>;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly span?: [number, number];
  readonly details?: Record<string, unknown>;
  readonly retryAfter?: number;

  constructor(status: number, body: ApiErrorBody, retryAfter?: number) {
    super(body.message);
    this.name = "ApiError";
    this.status = status;
    this.code = body.code;
    this.span = body.span;
    this.details = body.details;
    this.retryAfter = retryAfter;
  }

  get isSignInRequired(): boolean {
    return this.status === 401 && (this.code === "sign_in_required" || this.code.startsWith("identity_"));
  }
  get isBusy(): boolean {
    return this.status === 503;
  }
  get isQuota(): boolean {
    return this.status === 429;
  }
}

export const API_BASE = "/api/studio";

export async function apiFetch<T>(
  path: string,
  init: { method?: string; body?: unknown; signal?: AbortSignal; fetchImpl?: typeof fetch } = {},
): Promise<T> {
  const { method = "GET", body, signal, fetchImpl = fetch } = init;
  let res: Response;
  try {
    res = await fetchImpl(`${API_BASE}/${path.replace(/^\/+/, "")}`, {
      method,
      signal,
      headers: body === undefined ? { accept: "application/json" } : { "content-type": "application/json", accept: "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      credentials: "same-origin",
      cache: "no-store",
    });
  } catch (err) {
    if ((err as Error)?.name === "AbortError") throw err;
    throw new ApiError(0, { code: "network_error", message: "network error: the research service could not be reached" });
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let payload: unknown = undefined;
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = undefined;
    }
  }
  if (!res.ok) {
    const errBody = (payload as { error?: ApiErrorBody } | undefined)?.error ?? {
      code: `http_${res.status}`,
      message: res.status >= 500 ? "the research service returned an error" : `request failed (${res.status})`,
    };
    const ra = res.headers.get("retry-after");
    throw new ApiError(res.status, errBody, ra ? Number(ra) : undefined);
  }
  return payload as T;
}

/** Human-friendly one-liner for an error thrown by `apiFetch`. */
export function describeError(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.isBusy && err.retryAfter) return `${err.message} (retry in ~${err.retryAfter}s)`;
    return err.message;
  }
  return err instanceof Error ? err.message : "unexpected error";
}
