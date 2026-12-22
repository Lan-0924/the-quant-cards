"use client";

import { GitCompareArrows, History } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { EquityChart, SERIES_COLORS } from "@/components/simulation/equity-chart";
import { METRIC_HELP } from "@/components/simulation/metric-cards";
import { ExprText } from "@/components/ui/expr-text";
import { Button } from "@/components/ui/button";
import { EmptyState, Notice, PageHeader, Panel, Skeleton, SkeletonRows } from "@/components/ui/primitives";
import { apiFetch, describeError } from "@/lib/api/client";
import type { ComparisonOut, SimulationOut } from "@/lib/api/types";
import { fmtDrawdown, fmtFitness, fmtSharpe, fmtTurnover } from "@/lib/format";
import { cn } from "@/lib/utils";

/** Short distinct names for the legend: label/expression plus the settings that differ. */
export function seriesNames(sims: SimulationOut[]): string[] {
  const differs = (f: (s: SimulationOut) => string) => new Set(sims.map(f)).size > 1;
  const exprDiffers = differs((s) => s.expression);
  const parts = {
    universe: differs((s) => s.universe),
    period: differs((s) => `${s.start}|${s.end}`),
    cost: differs((s) => String(s.cost_bps)),
  };
  return sims.map((s, i) => {
    const bits: string[] = [];
    if (exprDiffers) bits.push(s.label ?? `#${i + 1}`);
    if (parts.universe || bits.length === 0) bits.push(s.universe);
    if (parts.period) bits.push(`${s.start}→${s.end}`);
    if (parts.cost) bits.push(`${s.cost_bps} bps`);
    return bits.join(" · ");
  });
}

const METRICS = [
  { key: "sharpe", label: "Sharpe", fmt: fmtSharpe, better: "high" },
  { key: "turnover", label: "Turnover", fmt: fmtTurnover, better: "low" },
  { key: "fitness", label: "Fitness", fmt: fmtFitness, better: "high" },
  { key: "max_drawdown", label: "Max drawdown", fmt: fmtDrawdown, better: "low" },
] as const;

export function Comparison({ ids, group }: { ids: string[]; group: string | null }) {
  const [resolution, setResolution] = useState<"1d" | "1h">("1d");
  const enabled = !!group || ids.length >= 2;
  const cmp = useQuery({
    queryKey: ["comparison", group, ids, resolution],
    queryFn: ({ signal }) =>
      apiFetch<ComparisonOut>("comparisons", {
        method: "POST",
        body: group ? { group_id: group, resolution } : { simulation_ids: ids, resolution },
        signal,
      }),
    enabled,
  });

  const header = (
    <PageHeader
      icon={GitCompareArrows}
      title="Compare simulations"
      subtitle="The four primary metrics side by side, and the equity curves overlaid."
      actions={
        <Button asChild size="sm" variant="ghost">
          <Link href="/simulations">History</Link>
        </Button>
      }
    />
  );
  if (!enabled) {
    return (
      <>
        {header}
        <EmptyState
          icon={GitCompareArrows}
          title="Nothing to compare yet"
          action={
            <Button asChild size="sm" variant="outline">
              <Link href="/simulations">
                <History /> Open Simulation History
              </Link>
            </Button>
          }
        >
          Tick two to eight completed simulations in your history, or run several universes at once and choose “Compare universes”.
        </EmptyState>
      </>
    );
  }
  if (cmp.isPending) {
    return (
      <>
        {header}
        <div className="space-y-3"><SkeletonRows rows={4} /><Skeleton className="h-[360px] w-full" /></div>
      </>
    );
  }
  if (cmp.isError) {
    return (
      <>
        {header}
        <Notice tone="error" title="Cannot compare">
          {describeError(cmp.error)}
        </Notice>
      </>
    );
  }

  const sims = cmp.data.items.map((i) => i.simulation);
  const names = seriesNames(sims);
  const best = Object.fromEntries(
    METRICS.map((m) => {
      const vals = sims.map((s) => s[m.key]).filter((v): v is number => typeof v === "number" && Number.isFinite(v));
      return [m.key, vals.length ? (m.better === "high" ? Math.max(...vals) : Math.min(...vals)) : null];
    }),
  );
  return (
    <>
      {header}
      <Panel title="Metrics" className="mb-3">
        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th className="font-medium">Simulation</th>
                <th className="font-medium">Expression</th>
                {METRICS.map((m) => (
                  <th key={m.key} className="text-right font-medium" title={METRIC_HELP[m.key]}>
                    {m.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {sims.map((s, i) => (
                <tr key={s.id}>
                  <td className="whitespace-nowrap">
                    <span className="mr-1.5 inline-block size-2 rounded-sm" style={{ background: SERIES_COLORS[i % SERIES_COLORS.length] }} />
                    <Link className="hover:text-accent" href={`/simulations/${s.id}`}>
                      {names[i]}
                    </Link>
                  </td>
                  <td className="max-w-[360px] truncate" title={s.expression}>
                    <ExprText expression={s.expression} />
                  </td>
                  {METRICS.map((m) => (
                    <td
                      key={m.key}
                      className={cn(
                        "num text-right",
                        (m.key === "sharpe" || m.key === "fitness") && s[m.key] != null && (s[m.key]! >= 0 ? "text-pos" : "text-neg"),
                        s[m.key] === best[m.key] && sims.length > 1 && "font-semibold",
                        s[m.key] === best[m.key] && sims.length > 1 && m.key !== "sharpe" && m.key !== "fitness" && "text-fg-strong",
                      )}
                    >
                      {m.fmt(s[m.key])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-2 text-2xs text-faint">Bold: best value in each column (higher Sharpe/Fitness, lower Turnover/MaxDD).</p>
      </Panel>
      <Panel
        title="Equity curves"
        bodyClassName="p-2"
        actions={
          <div className="flex gap-0.5" role="group" aria-label="Resolution">
            {(["1d", "1h"] as const).map((r) => (
              <Button key={r} size="sm" variant={resolution === r ? "secondary" : "ghost"} aria-pressed={resolution === r} onClick={() => setResolution(r)}>
                {r === "1h" ? "Hourly" : "Daily"}
              </Button>
            ))}
          </div>
        }
      >
        <EquityChart series={cmp.data.items.map((it, i) => ({ name: names[i], t: it.series.t, equity: it.series.equity }))} height={400} />
      </Panel>
    </>
  );
}
