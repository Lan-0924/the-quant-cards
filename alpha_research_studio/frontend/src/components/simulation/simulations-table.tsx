"use client";

import Link from "next/link";

import { ExprText } from "@/components/ui/expr-text";
import { fmtDateTime, fmtDrawdown, fmtFitness, fmtSharpe, fmtTurnover, signTone } from "@/lib/format";
import type { SimulationOut } from "@/lib/api/types";
import { UNIVERSE_COLORS } from "@/lib/theme";
import { cn } from "@/lib/utils";

import { StatusBadge } from "./status-badge";

const TONE = { pos: "text-pos", neg: "text-neg", neutral: "" } as const;

export function SimulationsTable({
  items,
  selected,
  onToggle,
  showExpression = true,
}: {
  items: SimulationOut[];
  selected?: Set<string>;
  onToggle?: (id: string) => void;
  showExpression?: boolean;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="data-table">
        <thead>
          <tr>
            {onToggle && <th className="w-6" aria-label="Select" />}
            <th className="font-medium">Submitted</th>
            {showExpression && <th className="font-medium">Alpha</th>}
            <th className="font-medium">Universe</th>
            <th className="font-medium">Period</th>
            <th className="text-right font-medium">Cost</th>
            <th className="font-medium">Status</th>
            <th className="text-right font-medium">Sharpe</th>
            <th className="text-right font-medium">Turnover</th>
            <th className="text-right font-medium">Fitness</th>
            <th className="text-right font-medium">MaxDD</th>
          </tr>
        </thead>
        <tbody>
          {items.map((s) => {
            const done = s.status === "completed";
            return (
              <tr key={s.id} className={cn(selected?.has(s.id) && "bg-accent/5")}>
                {onToggle && (
                  <td>
                    <input
                      type="checkbox"
                      aria-label={`Select simulation ${s.id}`}
                      checked={selected?.has(s.id) ?? false}
                      disabled={!done}
                      onChange={() => onToggle(s.id)}
                      className="accent-[var(--color-accent)]"
                    />
                  </td>
                )}
                <td className="num whitespace-nowrap text-muted">
                  <Link href={`/simulations/${s.id}`} className="hover:text-accent" title={fmtDateTime(s.created_at)}>
                    {fmtDateTime(s.created_at).slice(5, 16)}
                  </Link>
                </td>
                {showExpression && (
                  <td className="max-w-[220px] xl:max-w-[340px] 2xl:max-w-[460px]">
                    <Link href={`/simulations/${s.id}`} className="block truncate hover:text-accent" title={s.expression}>
                      {s.label ? <span className="mr-1.5 text-fg-strong">{s.label}</span> : null}
                      <ExprText expression={s.expression} />
                    </Link>
                  </td>
                )}
                <td className="font-medium text-fg-strong">
                  <span className="flex items-center gap-2">
                    <span className="size-1.5 shrink-0 rounded-full" style={{ background: UNIVERSE_COLORS[s.universe] }} aria-hidden />
                    {s.universe}
                  </span>
                </td>
                <td className="num whitespace-nowrap text-muted" title={`${s.start} → ${s.end}`}>
                  {s.start.slice(2, 7)} → {s.end.slice(2, 7)}
                </td>
                <td className="num text-right text-muted">{s.cost_bps}</td>
                <td title={s.error_message ?? undefined}>
                  <StatusBadge status={s.status} />
                </td>
                <td className={cn("num text-right", TONE[signTone(s.sharpe)])}>{done ? fmtSharpe(s.sharpe) : ""}</td>
                <td className="num text-right">{done ? fmtTurnover(s.turnover) : ""}</td>
                <td className={cn("num text-right", TONE[signTone(s.fitness)])}>{done ? fmtFitness(s.fitness) : ""}</td>
                <td className="num text-right">{done ? fmtDrawdown(s.max_drawdown) : ""}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
