"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";

import { Notice, Skeleton } from "@/components/ui/primitives";
import { describeError } from "@/lib/api/client";
import { useAlphas, useMe, useSimulations } from "@/lib/api/queries";
import type { SimulationOut } from "@/lib/api/types";
import { fmtDateTime, fmtDrawdown, fmtFitness, fmtSharpe, fmtTurnover } from "@/lib/format";
import { UNIVERSE_COLORS } from "@/lib/theme";
import { cn } from "@/lib/utils";

import { ExprText, LABEL, SectionHeader, TextLink } from "./overview-ui";

const SIM_ROWS = 12;

function signed(v: number | null) {
  return v == null ? "text-faint" : v >= 0 ? "text-pos" : "text-neg";
}

function StatusCell({ s }: { s: SimulationOut }) {
  if (s.status === "failed") return <span className="text-neg">Failed{s.error_code === "cancelled" ? " · cancelled" : ""}</span>;
  if (s.status === "running") return <span className="text-accent">Running</span>;
  return <span className="text-warn">Queued{s.queue_position ? ` · #${s.queue_position}` : ""}</span>;
}

/** Latest runs as a research table: one block per batch, aligned numeric columns, signed colours. */
function RecentSimulations() {
  const router = useRouter();
  const sims = useSimulations({ limit: SIM_ROWS });
  const th = cn(LABEL, "h-9 px-3 text-right align-middle font-medium first:pl-0 last:pr-0");
  return (
    <section>
      <SectionHeader
        title="Recent simulations"
        meta={sims.data ? `Latest ${Math.min(sims.data.items.length, SIM_ROWS)} of ${sims.data.total} · click a row for the full report` : "Latest runs"}
        action={<TextLink href="/simulations">History</TextLink>}
      />
      {sims.isPending ? (
        <div className="space-y-2 pt-3" role="status" aria-label="Loading simulations">
          {Array.from({ length: 6 }, (_, i) => (
            <Skeleton key={i} className="h-5 w-full rounded-sm" />
          ))}
        </div>
      ) : sims.isError ? (
        <Notice tone="error" className="mt-3">
          {describeError(sims.error)}
        </Notice>
      ) : sims.data.items.length === 0 ? (
        <p className="py-6 text-[13px] text-muted">
          No simulations yet. Run an expression in the{" "}
          <Link href="/editor" className="text-fg-strong underline decoration-line-strong underline-offset-4 hover:decoration-fg">
            workspace
          </Link>{" "}
          and it is listed here.
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] border-collapse text-[13px]">
            <thead>
              <tr className="border-b border-line/70">
                <th className={cn(th, "w-20 text-left")}>Universe</th>
                <th className={cn(th, "text-left")}>Alpha</th>
                <th className={cn(th, "w-20")}>Sharpe</th>
                <th className={cn(th, "w-20")}>Turnover</th>
                <th className={cn(th, "w-20")}>Fitness</th>
                <th className={cn(th, "w-20")}>Max DD</th>
                <th className={cn(th, "hidden w-28 xl:table-cell")}>Submitted</th>
              </tr>
            </thead>
            <tbody>
              {sims.data.items.map((s, i, all) => {
                const prev = all[i - 1];
                const sameBatch = !!prev && !!s.group_id && prev.group_id === s.group_id;
                const nextSame = !!all[i + 1] && !!s.group_id && all[i + 1].group_id === s.group_id;
                const done = s.status === "completed";
                return (
                  <tr
                    key={s.id}
                    onClick={() => router.push(`/simulations/${s.id}`)}
                    className={cn(
                      "cursor-pointer transition-colors hover:bg-accent/[0.06]",
                      nextSame ? "" : "border-b border-line/70",
                    )}
                  >
                    <td className="h-9 pr-3 align-middle">
                      <Link
                        href={`/simulations/${s.id}`}
                        onClick={(e) => e.stopPropagation()}
                        className="flex items-center gap-2 font-mono text-xs font-medium text-fg-strong hover:text-accent-strong"
                      >
                        <span className="size-1.5 shrink-0 rounded-full" style={{ background: UNIVERSE_COLORS[s.universe] }} aria-hidden />
                        {s.universe}
                      </Link>
                    </td>
                    <td className="max-w-0 px-3 align-middle">
                      {sameBatch ? (
                        <span className="block h-4 border-l border-line-strong">
                          <span className="sr-only">Same batch as above</span>
                        </span>
                      ) : s.label ? (
                        <span className="block truncate text-fg" title={s.expression}>
                          {s.label}
                        </span>
                      ) : (
                        <span className="block truncate" title={s.expression}>
                          <ExprText expression={s.expression} />
                        </span>
                      )}
                    </td>
                    {done ? (
                      <>
                        <td className={cn("px-3 text-right font-mono text-xs tabular-nums", signed(s.sharpe))}>{fmtSharpe(s.sharpe)}</td>
                        <td className="px-3 text-right font-mono text-xs text-fg tabular-nums">{fmtTurnover(s.turnover)}</td>
                        <td className={cn("px-3 text-right font-mono text-xs tabular-nums", signed(s.fitness))}>{fmtFitness(s.fitness)}</td>
                        <td className="px-3 text-right font-mono text-xs text-muted tabular-nums">{fmtDrawdown(s.max_drawdown)}</td>
                      </>
                    ) : (
                      <td colSpan={4} className="px-3 text-right text-xs">
                        <StatusCell s={s} />
                      </td>
                    )}
                    <td className="hidden pl-3 text-right font-mono text-xs text-faint tabular-nums xl:table-cell">
                      {sameBatch ? "" : fmtDateTime(s.created_at).slice(5, 16)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function QuotaRow({ label, used, max }: { label: string; used: number; max: number }) {
  const pct = max > 0 ? Math.min(100, (used / max) * 100) : 0;
  return (
    <div className="py-2.5">
      <div className="flex items-baseline justify-between text-[13px]">
        <span className="text-muted">{label}</span>
        <span className="font-mono text-xs text-fg-strong tabular-nums">
          {used}
          <span className="text-faint"> / {max}</span>
        </span>
      </div>
      <div className="mt-2 h-px bg-line">
        <div className={cn("h-px", pct >= 90 ? "bg-warn" : "bg-accent")} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

function Quota() {
  const me = useMe();
  const q = me.data?.quota;
  return (
    <section>
      <SectionHeader title="Quota" meta="Today · resets 00:00 UTC" action={<TextLink href="/account">Account</TextLink>} />
      {q ? (
        <div className="divide-y divide-line/70">
          <QuotaRow label="Simulations today" used={q.today} max={q.daily_limit} />
          <QuotaRow label="Running" used={q.running} max={q.max_running} />
          <QuotaRow label="Queued" used={q.queued} max={q.max_queued} />
        </div>
      ) : me.isError ? (
        <Notice tone="error" className="mt-3">
          {describeError(me.error)}
        </Notice>
      ) : (
        <div className="space-y-3 pt-3" role="status" aria-label="Loading quota">
          <Skeleton className="h-5 w-full rounded-sm" />
          <Skeleton className="h-5 w-full rounded-sm" />
          <Skeleton className="h-5 w-full rounded-sm" />
        </div>
      )}
      <p className="mt-1 text-2xs text-faint">A batch counts once per universe.</p>
    </section>
  );
}

function RecentAlphas() {
  const alphas = useAlphas("", 5);
  return (
    <section>
      <SectionHeader title="Saved alphas" meta={alphas.data ? `${alphas.data.total} in your library` : undefined} action={<TextLink href="/library">Library</TextLink>} />
      {alphas.isPending ? (
        <div className="space-y-3 pt-3" role="status" aria-label="Loading alphas">
          <Skeleton className="h-8 w-full rounded-sm" />
          <Skeleton className="h-8 w-full rounded-sm" />
        </div>
      ) : alphas.isError ? (
        <Notice tone="error" className="mt-3">
          {describeError(alphas.error)}
        </Notice>
      ) : alphas.data.items.length === 0 ? (
        <p className="py-3 text-[13px] leading-relaxed text-muted">
          Nothing saved yet. Press Save in the{" "}
          <Link href="/editor" className="text-fg-strong underline decoration-line-strong underline-offset-4 hover:decoration-fg">
            workspace
          </Link>{" "}
          to keep an expression and its versions.
        </p>
      ) : (
        <ul className="divide-y divide-line/70">
          {alphas.data.items.map((a) => (
            <li key={a.id}>
              <Link href={`/library/${a.id}`} className="group block py-2.5">
                <span className="flex items-baseline justify-between gap-3">
                  <span className="truncate text-[13px] font-medium text-fg-strong group-hover:text-accent-strong">{a.name}</span>
                  <span className="shrink-0 font-mono text-2xs text-faint">v{a.latest_version.version}</span>
                </span>
                <ExprText expression={a.latest_version.expression} className="mt-1 block truncate text-2xs" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** The signed-in overview body: latest runs on the left, quota and saved alphas on the right. */
export function RecentActivity() {
  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_280px]">
      <div className="min-w-0 rounded-lg bg-panel px-5 py-4 shadow-card">
        <RecentSimulations />
      </div>
      <div className="space-y-8 rounded-lg bg-panel px-6 py-5 shadow-card">
        <Quota />
        <RecentAlphas />
      </div>
    </div>
  );
}
