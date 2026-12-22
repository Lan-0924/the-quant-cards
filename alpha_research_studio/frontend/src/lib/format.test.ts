import { describe, expect, it } from "vitest";

import { fmtDateTime, fmtDrawdown, fmtDuration, fmtFitness, fmtSharpe, fmtTurnover, signTone } from "./format";

describe("metric formatting", () => {
  it("formats the four metrics", () => {
    expect(fmtSharpe(1.95455)).toBe("1.95");
    expect(fmtFitness(-0.6284)).toBe("-0.63");
    expect(fmtTurnover(1.3856)).toBe("138.6%");
    expect(fmtTurnover(0.004)).toBe("0.40%");
    expect(fmtDrawdown(0.14375)).toBe("14.4%");
  });

  it("shows a dash for missing or non-finite values", () => {
    for (const f of [fmtSharpe, fmtFitness, fmtTurnover, fmtDrawdown]) {
      expect(f(null)).toBe("—");
      expect(f(undefined)).toBe("—");
      expect(f(Number.NaN)).toBe("—");
    }
  });

  it("formats times and tones", () => {
    expect(fmtDateTime("2026-12-05T14:03:59+00:00")).toBe("2026-12-05 14:03 UTC");
    expect(fmtDuration("2026-12-05T14:00:00Z", "2026-12-05T14:00:02.5Z")).toBe("2.5 s");
    expect(fmtDuration("2026-12-05T14:00:00Z", "2026-12-05T14:02:05Z")).toBe("2 min 5 s");
    expect(signTone(0.1)).toBe("pos");
    expect(signTone(-0.1)).toBe("neg");
    expect(signTone(null)).toBe("neutral");
  });
});
