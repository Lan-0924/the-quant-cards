import { Activity, ArrowDownRight, Gauge, Repeat } from "lucide-react";

import { Tip } from "@/components/ui/overlays";
import { fmtDrawdown, fmtFitness, fmtSharpe, fmtTurnover, signTone } from "@/lib/format";
import { cn } from "@/lib/utils";

export interface Metrics {
  sharpe: number | null;
  turnover: number | null;
  fitness: number | null;
  max_drawdown: number | null;
}

const TONE = { pos: "text-pos", neg: "text-neg", neutral: "text-fg-strong" } as const;

export const METRIC_HELP = {
  sharpe: "Annualised Sharpe ratio of hourly net returns: mean / std (ddof 1) × √8760, risk-free rate 0.",
  turnover: "Mean one-way turnover per hourly bar, as a share of gross exposure (sum of |Δweight|).",
  fitness: "Sharpe × √(|total net return| / turnover). Rewards return that needs little trading.",
  max_drawdown: "Largest peak-to-trough fall of the additive equity curve, in units of initial capital.",
} as const;

export function MetricCards({ metrics, className }: { metrics: Metrics; className?: string }) {
  const cards = [
    { key: "sharpe", label: "Sharpe", icon: Activity, value: fmtSharpe(metrics.sharpe), tone: signTone(metrics.sharpe) },
    { key: "turnover", label: "Turnover", icon: Repeat, value: fmtTurnover(metrics.turnover), tone: "neutral" as const },
    { key: "fitness", label: "Fitness", icon: Gauge, value: fmtFitness(metrics.fitness), tone: signTone(metrics.fitness) },
    {
      key: "max_drawdown",
      label: "Max drawdown",
      icon: ArrowDownRight,
      value: fmtDrawdown(metrics.max_drawdown),
      tone: (metrics.max_drawdown ?? 0) > 0 ? ("neg" as const) : ("neutral" as const),
    },
  ] as const;
  return (
    <div className={cn("grid grid-cols-2 gap-3 md:grid-cols-4", className)}>
      {cards.map((c) => (
        <Tip key={c.key} content={METRIC_HELP[c.key]}>
          <div
            tabIndex={0}
            className={cn(
              "relative overflow-hidden rounded-lg border border-line bg-panel px-4 py-3 shadow-card",
              c.tone === "pos" && "bg-[color-mix(in_srgb,var(--color-pos)_5%,var(--color-panel))]",
              c.tone === "neg" && "bg-[color-mix(in_srgb,var(--color-neg)_5%,var(--color-panel))]",
            )}
          >
            <div className="flex items-center gap-1.5 text-2xs font-medium text-muted">
              <c.icon className="size-3.5 text-faint" aria-hidden />
              {c.label}
            </div>
            <div className={cn("num mt-1 text-2xl font-semibold tracking-tight", TONE[c.tone])} data-testid={`metric-${c.key}`}>
              {c.value}
            </div>
          </div>
        </Tip>
      ))}
    </div>
  );
}
