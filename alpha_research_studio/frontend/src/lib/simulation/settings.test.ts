import { describe, expect, it } from "vitest";

import { DEFAULT_FORM, DEFAULT_PRESETS, presetFor, summarizeSettings, validateSettings } from "./settings";

describe("validateSettings", () => {
  it("accepts the default form and orders universes canonically", () => {
    const r = validateSettings({ ...DEFAULT_FORM, universes: ["U100", "U20"], cost_bps: " 5 " });
    expect(r).toEqual({
      ok: true,
      value: { dataset: "qc_binance_usdm_pv_1h", universes: ["U20", "U100"], start: "2022-01-01", end: "2025-12-31", cost_bps: 5 },
    });
  });

  it("reports each invalid field", () => {
    const r = validateSettings({ universes: [], start: "2020-01-01", end: "2026-02-30", cost_bps: "-1" });
    expect(r.ok).toBe(false);
    if (!r.ok) {
      expect(Object.keys(r.errors).sort()).toEqual(["cost_bps", "end", "start", "universes"]);
    }
  });

  it("requires a minimum span and a numeric cost", () => {
    const short = validateSettings({ ...DEFAULT_FORM, start: "2024-01-01", end: "2024-01-03" });
    expect(!short.ok && short.errors.period).toMatch(/at least 7 days/);
    const reversed = validateSettings({ ...DEFAULT_FORM, start: "2024-02-01", end: "2024-01-01" });
    expect(!reversed.ok && reversed.errors.period).toBeTruthy();
    const nan = validateSettings({ ...DEFAULT_FORM, cost_bps: "abc" });
    expect(!nan.ok && nan.errors.cost_bps).toBe("Enter a number.");
    const big = validateSettings({ ...DEFAULT_FORM, cost_bps: "101" });
    expect(!big.ok && big.errors.cost_bps).toMatch(/between 0 and 100/);
  });

  it("detects the active preset", () => {
    expect(presetFor(DEFAULT_FORM, DEFAULT_PRESETS)).toBe("train");
    expect(presetFor({ ...DEFAULT_FORM, start: "2023-01-01" }, DEFAULT_PRESETS)).toBeNull();
  });
});

describe("summarizeSettings", () => {
  it("names presets and orders universes", () => {
    expect(summarizeSettings({ ...DEFAULT_FORM, universes: ["U100", "U20"], cost_bps: "6" })).toEqual({
      universes: "U20 U100",
      period: "Train 2022–2025",
      cost: "6 bps",
    });
  });
  it("falls back to dates and flags bad input", () => {
    expect(summarizeSettings({ universes: [], start: "2024-01-01", end: "2024-06-30", cost_bps: "x" })).toEqual({
      universes: "no universe",
      period: "2024-01-01 → 2024-06-30",
      cost: "cost ?",
    });
  });
});
