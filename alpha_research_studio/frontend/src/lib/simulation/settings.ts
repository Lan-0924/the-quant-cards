/** Simulation settings form model and client-side validation (the backend re-validates). */

import type { SimulationSettingsIn } from "@/lib/api/types";

export const UNIVERSES = ["U20", "U50", "U80", "U100"] as const;
export const DATASET_ID = "qc_binance_usdm_pv_1h";
export const MIN_SPAN_DAYS = 7;
export const MAX_COST_BPS = 100;

/** Fallback when dataset metadata cannot be loaded; the backend enforces the real bounds. */
export const DEFAULT_COVERAGE = { start: "2021-07-01", end: "2026-09-29" };
export const DEFAULT_PRESETS: Record<string, { start: string; end: string }> = {
  train: { start: "2022-01-01", end: "2025-12-31" },
  test: { start: "2026-01-01", end: "2026-09-29" },
  full: { start: "2021-07-01", end: "2026-09-29" },
};

export interface SettingsForm {
  universes: string[];
  start: string;
  end: string;
  cost_bps: string;
}

export const DEFAULT_FORM: SettingsForm = {
  universes: ["U50"],
  start: DEFAULT_PRESETS.train.start,
  end: DEFAULT_PRESETS.train.end,
  cost_bps: "0",
};

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

function parseDate(s: string): number | null {
  if (!ISO_DATE.test(s)) return null;
  const t = Date.parse(`${s}T00:00:00Z`);
  return Number.isNaN(t) || new Date(t).toISOString().slice(0, 10) !== s ? null : t;
}

export type SettingsErrors = Partial<Record<"universes" | "start" | "end" | "cost_bps" | "period", string>>;

export function validateSettings(
  form: SettingsForm,
  coverage: { start: string; end: string } = DEFAULT_COVERAGE,
): { ok: true; value: SimulationSettingsIn } | { ok: false; errors: SettingsErrors } {
  const errors: SettingsErrors = {};
  const universes = UNIVERSES.filter((u) => form.universes.includes(u));
  if (universes.length === 0) errors.universes = "Choose at least one universe.";

  const start = parseDate(form.start);
  const end = parseDate(form.end);
  const lo = parseDate(coverage.start)!;
  const hi = parseDate(coverage.end)!;
  if (start === null) errors.start = "Enter a date as YYYY-MM-DD.";
  else if (start < lo || start > hi) errors.start = `Must be between ${coverage.start} and ${coverage.end}.`;
  if (end === null) errors.end = "Enter a date as YYYY-MM-DD.";
  else if (end < lo || end > hi) errors.end = `Must be between ${coverage.start} and ${coverage.end}.`;
  if (start !== null && end !== null && !errors.start && !errors.end) {
    const days = Math.round((end - start) / 86_400_000) + 1;
    if (days < MIN_SPAN_DAYS) errors.period = `The period must cover at least ${MIN_SPAN_DAYS} days.`;
  }

  const costText = form.cost_bps.trim();
  const cost = Number(costText);
  if (costText === "" || !Number.isFinite(cost)) errors.cost_bps = "Enter a number.";
  else if (cost < 0 || cost > MAX_COST_BPS) errors.cost_bps = `Must be between 0 and ${MAX_COST_BPS} bps.`;

  if (Object.keys(errors).length) return { ok: false, errors };
  return {
    ok: true,
    value: { dataset: DATASET_ID, universes: [...universes], start: form.start, end: form.end, cost_bps: cost },
  };
}

export function presetFor(form: SettingsForm, presets: Record<string, { start: string; end: string }>): string | null {
  for (const [name, p] of Object.entries(presets)) if (p.start === form.start && p.end === form.end) return name;
  return null;
}

const PRESET_NAMES: Record<string, string> = { train: "Train", test: "Test", full: "Full" };

/** Short labels for the workspace toolbar: universes, period (preset name or dates) and cost. */
export function summarizeSettings(
  form: SettingsForm,
  presets: Record<string, { start: string; end: string }> = DEFAULT_PRESETS,
): { universes: string; period: string; cost: string } {
  const universes = UNIVERSES.filter((u) => form.universes.includes(u));
  const preset = presetFor(form, presets);
  const years = (s: string) => s.slice(0, 4);
  const range = years(form.start) === years(form.end) ? years(form.start) : `${years(form.start)}–${years(form.end)}`;
  const period = preset ? `${PRESET_NAMES[preset] ?? preset} ${range}` : `${form.start} → ${form.end}`;
  const cost = Number(form.cost_bps.trim());
  return {
    universes: universes.length ? universes.join(" ") : "no universe",
    period,
    cost: form.cost_bps.trim() === "" || !Number.isFinite(cost) ? "cost ?" : `${cost} bps`,
  };
}
