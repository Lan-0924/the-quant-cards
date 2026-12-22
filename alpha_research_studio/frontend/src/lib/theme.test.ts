import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { DARK, LIGHT, SERIES_COLORS, UNIVERSE_COLORS } from "./theme";

const css = readFileSync(join(__dirname, "..", "app", "globals.css"), "utf8");

/** Body of the first CSS block whose selector list starts with `selector`. */
function block(selector: string): string {
  const start = css.indexOf(selector);
  expect(start, selector).toBeGreaterThanOrEqual(0);
  const open = css.indexOf("{", start);
  return css.slice(open + 1, css.indexOf("}", open));
}

function expectMirrors(colors: Record<string, string>, body: string) {
  for (const [name, hex] of Object.entries(colors)) {
    const m = body.match(new RegExp(`--color-${name}:\\s*(#[0-9a-fA-F]{6});`));
    expect(m?.[1]?.toLowerCase(), name).toBe(hex);
  }
}

describe("theme", () => {
  it("LIGHT mirrors the default @theme tokens", () => {
    expectMirrors(LIGHT, block("\n@theme {"));
  });

  it("DARK mirrors the .surface-dark scope, which redefines every non-series token", () => {
    const body = block("\n.surface-dark,");
    expectMirrors(DARK, body);
    const light = Object.keys(LIGHT).filter((k) => !k.startsWith("series-"));
    expect(Object.keys(DARK).sort()).toEqual(light.sort());
  });

  it("has distinct series and universe colours", () => {
    expect(new Set(SERIES_COLORS).size).toBe(SERIES_COLORS.length);
    expect(new Set(Object.values(UNIVERSE_COLORS)).size).toBe(4);
  });
});
