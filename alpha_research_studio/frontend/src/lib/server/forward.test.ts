// @vitest-environment node
import { describe, expect, it } from "vitest";

import { backendPath, clientIpFrom, downstreamHeaders, originAllowed, upstreamHeaders } from "./forward";

describe("backendPath", () => {
  it("accepts normal API paths", () => {
    expect(backendPath(["registry", "operators"])).toBe("registry/operators");
    expect(backendPath(["simulations", "abc123", "result"])).toBe("simulations/abc123/result");
  });
  it.each([[[]], [[".."]], [["a", ".."]], [["a/b"]], [["a b"]], [["%2e%2e"]], [["x".repeat(200)]]])(
    "rejects %j",
    (segments) => {
      expect(backendPath(segments as string[])).toBeNull();
    },
  );
});

describe("upstreamHeaders", () => {
  it("forwards only safe headers and adds proxy credentials", () => {
    const incoming = new Headers({
      "content-type": "application/json",
      cookie: "authjs.session-token=secret",
      authorization: "Bearer stolen",
      "x-studio-identity": "forged",
      "x-studio-client-ip": "6.6.6.6",
      "x-api-key": "forged-key",
      "x-forwarded-for": "7.7.7.7",
    });
    const out = upstreamHeaders({
      incoming,
      apiKey: "server-key",
      identityToken: "minted",
      clientIp: "203.0.113.9",
      requestId: "rid",
    });
    expect(out.get("content-type")).toBe("application/json");
    expect(out.get("x-api-key")).toBe("server-key");
    expect(out.get("x-studio-identity")).toBe("minted");
    expect(out.get("x-studio-client-ip")).toBe("203.0.113.9");
    expect(out.get("cookie")).toBeNull();
    expect(out.get("authorization")).toBeNull();
    expect(out.get("x-forwarded-for")).toBeNull();
  });

  it("omits identity for anonymous requests even if the browser sends one", () => {
    const out = upstreamHeaders({
      incoming: new Headers({ "x-studio-identity": "forged" }),
      apiKey: "k",
      identityToken: null,
      clientIp: "127.0.0.1",
      requestId: "r",
    });
    expect(out.get("x-studio-identity")).toBeNull();
  });
});

describe("clientIpFrom", () => {
  it("uses the first x-forwarded-for entry set by the edge", () => {
    expect(clientIpFrom(new Headers({ "x-forwarded-for": "198.51.100.1, 10.0.0.1" }))).toBe("198.51.100.1");
  });
  it("falls back to x-real-ip, then loopback", () => {
    expect(clientIpFrom(new Headers({ "x-real-ip": "198.51.100.2" }))).toBe("198.51.100.2");
    expect(clientIpFrom(new Headers())).toBe("127.0.0.1");
  });
});

describe("originAllowed", () => {
  const origin = "https://studio.example.com";
  it("allows safe methods without an origin", () => {
    expect(originAllowed("GET", new Headers(), origin)).toBe(true);
  });
  it("requires a matching origin for state-changing methods", () => {
    expect(originAllowed("POST", new Headers({ origin }), origin)).toBe(true);
    expect(originAllowed("POST", new Headers(), origin)).toBe(false);
    expect(originAllowed("DELETE", new Headers({ origin: "https://evil.example" }), origin)).toBe(false);
  });
});

describe("downstreamHeaders", () => {
  it("keeps content-type and retry-after, drops everything else", () => {
    const out = downstreamHeaders(new Headers({ "content-type": "application/json", "retry-after": "60", server: "uvicorn", "set-cookie": "x=1" }));
    expect(out.get("retry-after")).toBe("60");
    expect(out.get("cache-control")).toBe("no-store");
    expect(out.get("server")).toBeNull();
    expect(out.get("set-cookie")).toBeNull();
  });
});
