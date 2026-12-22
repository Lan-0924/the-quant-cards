"use client";

import { CircleCheck, CircleX, Clock, LineChart } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { EquityChart } from "@/components/simulation/equity-chart";
import { MetricCards } from "@/components/simulation/metric-cards";
import { Button } from "@/components/ui/button";
import { EmptyState, Notice, Panel, SegmentedControl, Spinner } from "@/components/ui/primitives";
import { describeError } from "@/lib/api/client";
import { useSimulationSeries } from "@/lib/api/queries";
import type { SimulationDetail, SimulationOut } from "@/lib/api/types";
import { fmtDateTime, fmtDuration, fmtInt } from "@/lib/format";
import { UNIVERSE_COLORS } from "@/lib/theme";
import { cn } from "@/lib/utils";

/** Hourly points beyond which the chart starts in daily resolution (users can switch). */
const HOURLY_DEFAULT_MAX = 24 * 400;

export const STATUS_DOT: Record<SimulationOut["status"], string> = {
  pending: "bg-warn",
  running: "bg-accent animate-pulse",
  completed: "bg-pos",
  failed: "bg-neg",
};

function InfoRow({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <>
      <dt className="text-faint">{label}</dt>
      <dd className="min-w-0 break-words text-fg">{children}</dd>
    </>
  );
}

export function SimulationInfo({ sim }: { sim: SimulationDetail }) {
  const m = sim.methodology;
  return (
    <dl className="grid grid-cols-[130px_minmax(0,1fr)] gap-x-4 gap-y-1.5 text-xs">
      <InfoRow label="Universe">
        {sim.universe}
        {sim.n_symbols != null && <span className="text-muted"> · {sim.n_symbols} assets over the period</span>}
      </InfoRow>
      <InfoRow label="Period">
        {sim.start} → {sim.end}
      </InfoRow>
      <InfoRow label="Bars">
        {fmtInt(sim.periods)} hourly
        {sim.first_bar && (
          <span className="text-muted">
            {" "}
            · {fmtDateTime(sim.first_bar)} → {fmtDateTime(sim.last_bar)}
          </span>
        )}
      </InfoRow>
      <InfoRow label="Cost">{sim.cost_bps} bps round trip</InfoRow>
      <InfoRow label="Execution">
        lag {String(m.execution_lag_bars)} bar · min {String(m.min_names)} assets per bar
      </InfoRow>
      <InfoRow label="Positions">{String(m.positions ?? "")}</InfoRow>
      <InfoRow label="P&L">{String(m.pnl ?? "")}</InfoRow>
      <InfoRow label="Warm-up">{String(m.warmup ?? "")}</InfoRow>
      <InfoRow label="Submitted">{fmtDateTime(sim.created_at)}</InfoRow>
      <InfoRow label="Run time">{fmtDuration(sim.started_at, sim.finished_at)}</InfoRow>
      <InfoRow label="Expression id">
        <code className="num">{sim.expression_id ?? "—"}</code>
      </InfoRow>
      <InfoRow label="Data version">
        <code className="num">{sim.data_fingerprint ?? "—"}</code>
      </InfoRow>
      <InfoRow label="Engine commit">
        <code className="num">{sim.code_commit ? sim.code_commit.slice(0, 12) : "—"}</code>
      </InfoRow>
    </dl>
  );
}

/** One chip per universe of a batch; links (report page) or buttons (workspace dock). */
export function BatchSwitcher({
  siblings,
  currentId,
  onSelect,
  className,
}: {
  siblings: SimulationOut[];
  currentId: string;
  onSelect?: (id: string) => void;
  className?: string;
}) {
  return (
    <nav aria-label="Universes in this batch" className={cn("flex flex-wrap items-center gap-1.5", className)}>
      {siblings.map((s) => {
        const on = s.id === currentId;
        const cls = cn(
          "flex h-7 items-center gap-2 rounded-md border px-2.5 text-xs font-medium transition-colors",
          on ? "border-accent/60 bg-accent/10 text-fg-strong" : "border-line-strong text-muted hover:bg-panel-2 hover:text-fg",
        );
        const inner = (
          <>
            <span className={cn("size-1.5 rounded-full", STATUS_DOT[s.status])} aria-hidden />
            {s.universe}
            {s.status === "completed" && s.sharpe != null && (
              <span className={cn("num text-2xs", s.sharpe >= 0 ? "text-pos" : "text-neg")}>{s.sharpe.toFixed(2)}</span>
            )}
            <span className="sr-only">({s.status})</span>
          </>
        );
        return onSelect ? (
          <button key={s.id} type="button" className={cls} aria-pressed={on} onClick={() => onSelect(s.id)}>
            {inner}
          </button>
        ) : (
          <Link key={s.id} href={`/simulations/${s.id}`} aria-current={on ? "page" : undefined} className={cls}>
            {inner}
          </Link>
        );
      })}
    </nav>
  );
}

function useElapsed(startIso: string | null | undefined, active: boolean): number | null {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [active]);
  if (!startIso) return null;
  return Math.max(0, Math.round((now - Date.parse(startIso)) / 1000));
}

/** Queued / running indicator with queue position or elapsed time. */
export function RunProgress({ sim }: { sim: SimulationDetail | SimulationOut }) {
  const running = sim.status === "running";
  const elapsed = useElapsed(running ? sim.started_at : sim.created_at, sim.status === "pending" || running);
  return (
    <div className="relative overflow-hidden rounded-lg border border-line bg-panel px-4 py-3.5" role="status">
      <div className="flex items-center gap-3">
        <Spinner className="size-4" />
        <div className="min-w-0 text-xs">
          <div className="font-medium text-fg-strong">
            {running ? `Running ${sim.universe} on the QuantCard engine` : `Queued${sim.queue_position ? ` · position ${sim.queue_position}` : ""}`}
          </div>
          <div className="text-muted">
            {running ? "Loading matrices, evaluating the expression and backtesting hourly bars." : "Waiting for a free worker. This updates automatically."}
            {elapsed != null && <span className="num"> · {elapsed}s</span>}
          </div>
        </div>
      </div>
      <div className="absolute inset-x-0 bottom-0 h-0.5 overflow-hidden bg-line">
        <div className={cn("h-full w-1/3 animate-[progress_1.4s_ease-in-out_infinite] bg-accent", !running && "opacity-40")} />
      </div>
    </div>
  );
}

/** Metrics and equity curve of a finished run, or the failure reason. */
export function ResultBody({ sim, chartHeight = 360, compact = false }: { sim: SimulationDetail; chartHeight?: number; compact?: boolean }) {
  const done = sim.status === "completed";
  const [chosen, setChosen] = useState<"1h" | "1d" | null>(null);
  const resolution = chosen ?? ((sim.periods ?? 0) > HOURLY_DEFAULT_MAX ? "1d" : "1h");
  const series = useSimulationSeries(sim.id, resolution, done);

  if (sim.status === "failed") {
    return (
      <Notice tone="error" title={sim.error_code === "cancelled" ? "Cancelled" : "Simulation failed"}>
        {sim.error_message ?? "The simulation failed."}
      </Notice>
    );
  }
  if (!done) return <RunProgress sim={sim} />;

  return (
    <div className="space-y-3">
      <MetricCards metrics={sim} />
      <Panel
        title="Equity curve"
        icon={LineChart}
        description={compact ? undefined : "1 + cumulative net return, additive, after costs"}
        actions={
          <SegmentedControl
            size="sm"
            ariaLabel="Resolution"
            options={[
              { value: "1h", label: "Hourly" },
              { value: "1d", label: "Daily" },
            ]}
            value={resolution}
            onToggle={(r) => setChosen(r as "1h" | "1d")}
          />
        }
        bodyClassName="p-2"
      >
        {series.isError ? (
          <Notice tone="error" title="Could not load the equity curve">
            {describeError(series.error)}
          </Notice>
        ) : series.data ? (
          series.data.t.length ? (
            <EquityChart
              height={chartHeight}
              series={[{ name: sim.universe, t: series.data.t, equity: series.data.equity, color: UNIVERSE_COLORS[sim.universe] }]}
            />
          ) : (
            <EmptyState icon={LineChart} title="No bars in this period" />
          )
        ) : (
          <div style={{ height: chartHeight }} className="w-full animate-pulse rounded-md bg-panel-3/70" />
        )}
        {series.data?.notes.map((n) => (
          <p key={n} className="mt-2 text-2xs text-warn">
            {n}
          </p>
        ))}
      </Panel>
    </div>
  );
}

/** Small status line for a batch: how many universes finished. */
export function BatchSummary({ siblings }: { siblings: SimulationOut[] }) {
  const done = siblings.filter((s) => s.status === "completed").length;
  const failed = siblings.filter((s) => s.status === "failed").length;
  const active = siblings.length - done - failed;
  return (
    <span className="flex items-center gap-3 text-2xs text-muted">
      {done > 0 && (
        <span className="flex items-center gap-1">
          <CircleCheck className="size-3.5 text-pos" /> {done} done
        </span>
      )}
      {active > 0 && (
        <span className="flex items-center gap-1">
          <Clock className="size-3.5 text-accent" /> {active} in progress
        </span>
      )}
      {failed > 0 && (
        <span className="flex items-center gap-1">
          <CircleX className="size-3.5 text-neg" /> {failed} failed
        </span>
      )}
    </span>
  );
}

export function CompareBatchButton({ groupId, siblings }: { groupId: string | null; siblings: SimulationOut[] }) {
  if (!groupId || siblings.length < 2 || !siblings.every((s) => s.status === "completed")) return null;
  return (
    <Button asChild size="sm" variant="outline">
      <Link href={`/compare?group=${groupId}`}>Compare universes</Link>
    </Button>
  );
}
