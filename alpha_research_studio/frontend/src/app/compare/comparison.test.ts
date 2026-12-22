import { describe, expect, it } from "vitest";

import type { SimulationOut } from "@/lib/api/types";

import { seriesNames } from "./comparison";

const base = { expression: "rank(close:last)", label: null, universe: "U20", start: "2022-01-01", end: "2026-03-31", cost_bps: 0 } as SimulationOut;

describe("seriesNames", () => {
  it("names a batch by universe", () => {
    expect(seriesNames([base, { ...base, universe: "U50" }])).toEqual(["U20", "U50"]);
  });
  it("includes only the settings that differ", () => {
    expect(seriesNames([base, { ...base, cost_bps: 5 }])).toEqual(["U20 · 0 bps", "U20 · 5 bps"]);
    expect(seriesNames([{ ...base, label: "A v1" }, { ...base, expression: "x", label: null }])).toEqual(["A v1", "#2"]);
  });
});
