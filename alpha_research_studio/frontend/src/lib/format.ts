/** Display formatting for the four primary metrics (all values as returned by the backend). */

const DASH = "—";

function finite(v: number | null | undefined): v is number {
  return typeof v === "number" && Number.isFinite(v);
}

/** Annualised Sharpe (hourly bars, 8760 per year). */
export function fmtSharpe(v: number | null | undefined): string {
  return finite(v) ? v.toFixed(2) : DASH;
}

/** Fitness = Sharpe · sqrt(|total return| / turnover). */
export function fmtFitness(v: number | null | undefined): string {
  return finite(v) ? v.toFixed(2) : DASH;
}

/** Mean one-way turnover per hourly bar, as a fraction of gross exposure -> percent. */
export function fmtTurnover(v: number | null | undefined): string {
  return finite(v) ? `${(v * 100).toFixed(v < 0.01 ? 2 : 1)}%` : DASH;
}

/** Max drawdown in units of initial capital -> percent of initial capital. */
export function fmtDrawdown(v: number | null | undefined): string {
  return finite(v) ? `${(v * 100).toFixed(1)}%` : DASH;
}

export function fmtPct(v: number | null | undefined, digits = 1): string {
  return finite(v) ? `${(v * 100).toFixed(digits)}%` : DASH;
}

export function fmtInt(v: number | null | undefined): string {
  return finite(v) ? Math.round(v).toLocaleString("en-US") : DASH;
}

/** "2026-12-05 14:03 UTC" from an ISO timestamp. */
export function fmtDateTime(iso: string | null | undefined): string {
  if (!iso) return DASH;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return DASH;
  return `${d.toISOString().slice(0, 16).replace("T", " ")} UTC`;
}

export function fmtDuration(startIso: string | null, endIso: string | null): string {
  if (!startIso || !endIso) return DASH;
  const s = (new Date(endIso).getTime() - new Date(startIso).getTime()) / 1000;
  if (!Number.isFinite(s) || s < 0) return DASH;
  return s < 60 ? `${s.toFixed(1)} s` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`;
}

export function signTone(v: number | null | undefined): "pos" | "neg" | "neutral" {
  if (!finite(v) || v === 0) return "neutral";
  return v > 0 ? "pos" : "neg";
}
