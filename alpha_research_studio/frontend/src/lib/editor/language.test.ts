import { describe, expect, it } from "vitest";

import type { LanguageBundle } from "@/lib/api/types";

import {
  completionContext,
  diagnosticsToMarkers,
  findEnclosingCall,
  hoverAt,
  indexLanguage,
  offsetToPosition,
  suggestions,
} from "./language";

const bundle: LanguageBundle = {
  operators: [
    { name: "rank", category: "CROSS_SECTIONAL", category_label: "Cross-sectional", syntax: "rank(x)", summary: "Rank across assets.", arity: 1, returns_boolean: false, params: [], operands: ["x"] },
    {
      name: "ts_mean",
      category: "TIME_SERIES",
      category_label: "Time-series",
      syntax: "ts_mean(x, window=<int>, [min_periods=window])",
      summary: "Rolling mean.",
      arity: 1,
      returns_boolean: false,
      params: [
        { name: "window", type: "int", required: true, default: null },
        { name: "min_periods", type: "int", required: false, default: null },
      ],
      operands: ["x"],
    },
    { name: "greater", category: "LOGICAL", category_label: "Logical", syntax: "greater(x, y)", summary: "x > y.", arity: 2, returns_boolean: true, params: [], operands: ["x", "y"] },
  ],
  datafields: [
    { name: "close", category: "raw", description: "Closing price.", unit: "price", available_aggregations: ["last", "max", "mean"] },
    { name: "volume", category: "raw", description: "Volume.", unit: "base units", available_aggregations: ["sum", "last"] },
    { name: "ghost", category: "raw", description: "Not on this server.", unit: "-", available_aggregations: [] },
  ],
  aggregations: { last: "Last value in the hour.", max: "Max.", mean: "Mean.", sum: "Sum." },
};
const index = indexLanguage(bundle);

describe("findEnclosingCall", () => {
  it("finds the innermost call and argument slot", () => {
    const text = "ts_mean(rank(close), window=3)";
    expect(findEnclosingCall(text, 13)).toMatchObject({ name: "rank", argIndex: 0 });
    expect(findEnclosingCall(text, 21)).toMatchObject({ name: "ts_mean", argIndex: 1, usedParams: ["window"] });
    expect(findEnclosingCall("close", 3)).toBeNull();
  });
});

describe("completionContext + suggestions", () => {
  it("suggests aggregations after field:", () => {
    const ctx = completionContext("rank(close:", 11);
    expect(ctx).toEqual({ kind: "aggregation", field: "close", prefix: "" });
    expect(suggestions(index, ctx).map((s) => s.label)).toEqual(["last", "max", "mean"]);
  });

  it("suggests parameters (not yet used) once inputs are filled", () => {
    const text = "ts_mean(close, )";
    const labels = suggestions(index, completionContext(text, 15)).map((s) => s.label);
    expect(labels.slice(0, 2)).toEqual(["window=", "min_periods="]);
    const used = "ts_mean(close, window=3, )";
    expect(suggestions(index, completionContext(used, 25)).map((s) => s.label)).toContain("min_periods=");
    expect(suggestions(index, completionContext(used, 25)).map((s) => s.label)).not.toContain("window=");
  });

  it("filters by prefix and skips unavailable datafields", () => {
    const s = suggestions(index, completionContext("rank(cl", 7));
    expect(s.map((x) => x.label)).toEqual(["close"]);
    const all = suggestions(index, completionContext("", 0)).map((x) => x.label);
    expect(all).not.toContain("ghost");
    expect(all).toContain("rank");
  });

  it("operator completions are snippets with required parameters", () => {
    const ts = suggestions(index, completionContext("ts_m", 4)).find((x) => x.label === "ts_mean")!;
    expect(ts.snippet).toBe(true);
    expect(ts.insertText).toBe("ts_mean(${1:x}, window=${2:20})");
  });

  it("offers nothing while typing a number or parameter value", () => {
    expect(completionContext("ts_mean(close, window=2", 23)).toEqual({ kind: "none" });
    expect(completionContext("add(close, 1.", 13)).toEqual({ kind: "none" });
  });
});

describe("hoverAt", () => {
  it("documents operators, fields and aggregations", () => {
    const text = "greater(close:max, volume)";
    expect(hoverAt(index, text, 2)?.markdown).toContain("returns 1/0");
    const f = hoverAt(index, text, 10)!;
    expect(f.markdown).toContain("**close:max**");
    expect(f.range).toEqual([8, 17]);
    expect(hoverAt(index, text, 15)?.markdown).toContain("Max.");
    expect(hoverAt(index, text, 20)?.markdown).toContain("**volume:last**");
    expect(hoverAt(index, "nothing", 3)).toBeNull();
  });
});

describe("diagnosticsToMarkers", () => {
  it("maps spans to 1-based multi-line positions", () => {
    const text = "add(\n  close,\n  1e)";
    expect(offsetToPosition(text, 0)).toEqual({ lineNumber: 1, column: 1 });
    expect(offsetToPosition(text, 7)).toEqual({ lineNumber: 2, column: 3 });
    const [m] = diagnosticsToMarkers(text, [{ severity: "error", code: "x", message: "bad", span: [7, 12] }]);
    expect(m).toMatchObject({ startLineNumber: 2, startColumn: 3, endLineNumber: 2, endColumn: 8 });
  });
  it("widens empty spans so the marker is visible", () => {
    const [m] = diagnosticsToMarkers("rank(", [{ severity: "error", code: "x", message: "m", span: [5, 5] }]);
    expect(m.endColumn - m.startColumn).toBe(1);
  });
});
