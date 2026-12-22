import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MetricCards } from "./metric-cards";
import { RunPanel } from "./run-panel";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, replace: vi.fn() }) }));

function wrap(ui: React.ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

function jsonResponse(status: number, body: unknown, headers: Record<string, string> = {}) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } });
}

describe("MetricCards", () => {
  it("shows exactly the four primary metrics, formatted", () => {
    render(<MetricCards metrics={{ sharpe: 1.954, turnover: 1.3856, fitness: -0.6285, max_drawdown: 0.1437 }} />);
    expect(screen.getByTestId("metric-sharpe")).toHaveTextContent("1.95");
    expect(screen.getByTestId("metric-turnover")).toHaveTextContent("138.6%");
    expect(screen.getByTestId("metric-fitness")).toHaveTextContent("-0.63");
    expect(screen.getByTestId("metric-max_drawdown")).toHaveTextContent("14.4%");
    expect(screen.getAllByTestId(/^metric-/)).toHaveLength(4);
    expect(screen.queryByText(/sortino|calmar|\bIC\b/i)).toBeNull();
  });
});

describe("RunPanel", () => {
  const fetchMock = vi.fn();
  beforeEach(() => {
    window.localStorage.clear();
    push.mockReset();
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => vi.unstubAllGlobals());

  function route(submit: () => Response) {
    fetchMock.mockImplementation(async (url: string) => {
      if (String(url).includes("datasets/")) return jsonResponse(503, { error: { code: "x", message: "down" } });
      if (String(url).endsWith("/simulations")) return submit();
      throw new Error(`unexpected ${url}`);
    });
  }

  it("asks anonymous visitors to sign in instead of running", () => {
    route(() => jsonResponse(500, {}));
    wrap(<RunPanel expression="rank(close)" canRun signedIn={false} />);
    expect(screen.getByText("Sign in to run simulations")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /run simulation/i })).toBeNull();
  });

  it("submits and opens the result page", async () => {
    route(() => jsonResponse(202, { group_id: "g", canonical: "rank(close:last)", simulations: [{ id: "sim1" }] }));
    wrap(<RunPanel expression="rank(close)" canRun signedIn />);
    await userEvent.click(screen.getByRole("button", { name: "Run simulation" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/simulations/sim1"));
    const [, init] = fetchMock.mock.calls.find(([u]) => String(u).endsWith("/simulations"))!;
    const body = JSON.parse(init.body);
    expect(body.expression).toBe("rank(close)");
    expect(body.settings).toMatchObject({ universes: ["U50"], start: "2022-01-01", end: "2025-12-31", cost_bps: 0 });
  });

  it("hands the submission to onSubmitted instead of navigating (workspace mode)", async () => {
    route(() => jsonResponse(202, { group_id: "g", canonical: "rank(close:last)", simulations: [{ id: "sim1", universe: "U50" }] }));
    const onSubmitted = vi.fn();
    wrap(<RunPanel expression="rank(close)" canRun signedIn onSubmitted={onSubmitted} />);
    await userEvent.click(screen.getByRole("button", { name: "Run simulation" }));
    await waitFor(() => expect(onSubmitted).toHaveBeenCalledWith(expect.objectContaining({ group_id: "g" })));
    expect(push).not.toHaveBeenCalled();
  });

  it("restores the saved universes and period after mount, but always starts at 0 bps", async () => {
    window.localStorage.setItem("qc-studio:sim-settings", JSON.stringify({ universes: ["U20", "U80"], start: "2026-01-01", end: "2026-09-29", cost_bps: "6" }));
    route(() => jsonResponse(500, {}));
    wrap(<RunPanel expression="rank(close)" canRun signedIn />);
    expect(await screen.findByRole("button", { name: "Run on 2 universes" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "U80" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByLabelText("Start date")).toHaveValue("2026-01-01");
    expect(screen.getByLabelText("Transaction cost (bps, round trip)")).toHaveValue("0");
  });

  it("shows the busy state with the retry time on 503", async () => {
    route(() => jsonResponse(503, { error: { code: "queue_full", message: "the simulation queue is full" } }, { "retry-after": "60" }));
    wrap(<RunPanel expression="rank(close)" canRun signedIn />);
    await userEvent.click(screen.getByRole("button", { name: "Run simulation" }));
    expect(await screen.findByText("Simulation service busy")).toBeInTheDocument();
    expect(screen.getByText(/queue is full \(retry in ~60s\)/)).toBeInTheDocument();
    expect(push).not.toHaveBeenCalled();
  });

  it("shows quota errors and validates settings before submitting", async () => {
    route(() => jsonResponse(429, { error: { code: "user_daily_limit", message: "daily limit of 50 simulations reached" } }));
    wrap(<RunPanel expression="rank(close)" canRun signedIn />);
    await userEvent.click(screen.getByRole("button", { name: "U50" })); // deselect the only universe
    await userEvent.click(screen.getByRole("button", { name: "Run simulation" }));
    expect(screen.getByText("Choose at least one universe.")).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([u]) => String(u).endsWith("/simulations"))).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "U20" }));
    await userEvent.click(screen.getByRole("button", { name: "Run simulation" }));
    expect(await screen.findByText("Limit reached")).toBeInTheDocument();
  });

  it("disables running an invalid expression", () => {
    route(() => jsonResponse(500, {}));
    wrap(<RunPanel expression="rank(" canRun={false} signedIn />);
    expect(screen.getByRole("button", { name: "Run simulation" })).toBeDisabled();
  });
});
