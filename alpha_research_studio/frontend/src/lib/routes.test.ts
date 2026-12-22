import { describe, expect, it } from "vitest";

import { activeNavHref, gateAllows, isPrivatePath, NAV_ITEMS } from "./routes";

describe("isPrivatePath", () => {
  it.each(["/library", "/library/abc", "/simulations", "/simulations/x", "/compare", "/account"])("%s is private", (p) => {
    expect(isPrivatePath(p)).toBe(true);
  });
  it.each(["/", "/editor", "/docs", "/docs/operators/rank", "/datasets", "/signin", "/libraryx"])("%s is public", (p) => {
    expect(isPrivatePath(p)).toBe(false);
  });
});

describe("gateAllows", () => {
  const gate = "preview:s3cret";
  it("accepts the right credentials only", () => {
    expect(gateAllows(`Basic ${btoa(gate)}`, gate)).toBe(true);
    expect(gateAllows(`Basic ${btoa("preview:wrong!")}`, gate)).toBe(false);
    expect(gateAllows(null, gate)).toBe(false);
    expect(gateAllows("Bearer x", gate)).toBe(false);
    expect(gateAllows("Basic !!!notbase64", gate)).toBe(false);
  });
});

describe("navigation", () => {
  it("marks exactly the private pages as private", () => {
    for (const item of NAV_ITEMS) expect(isPrivatePath(item.href), item.href).toBe(item.private);
  });
  it("groups every item and picks the most specific active entry", () => {
    expect(NAV_ITEMS.every((i) => ["home", "research", "reference"].includes(i.group))).toBe(true);
    expect(activeNavHref("/")).toBe("/");
    expect(activeNavHref("/simulations/abc")).toBe("/simulations");
    expect(activeNavHref("/docs/operators/rank")).toBe("/docs");
    expect(activeNavHref("/account")).toBeNull();
  });
});
