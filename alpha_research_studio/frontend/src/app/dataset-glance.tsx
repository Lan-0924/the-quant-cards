"use client";

import { Skeleton } from "@/components/ui/primitives";
import { useDataset } from "@/lib/api/queries";
import { UNIVERSE_COLORS } from "@/lib/theme";
import { cn } from "@/lib/utils";

import { LABEL, SectionHeader, TextLink } from "./overview-ui";

/** Coverage and universe definitions, from the public dataset endpoint. */
export function DatasetGlance() {
  const ds = useDataset();
  if (ds.isError) return null;
  const d = ds.data;
  const stats: [string, string | null][] = [
    ["Coverage", d ? `${d.coverage_start.slice(0, 7)} → ${d.coverage_end.slice(0, 7)}` : null],
    ["Bar", d ? d.frequency : null],
    ["Datafields", d ? String(d.n_datafields) : null],
    ["Universes", d ? String(d.universes.length) : null],
  ];
  const th = cn(LABEL, "h-9 px-3 text-left align-middle font-medium first:pl-0 last:pr-0");
  return (
    <section>
      <SectionHeader title="Dataset" meta={d ? d.name : "Loading…"} action={<TextLink href="/datasets">Dataset Explorer</TextLink>} />
      <dl className="mt-3 grid grid-cols-2 rounded-lg bg-panel px-5 shadow-card sm:grid-cols-4 sm:divide-x sm:divide-line/70">
        {stats.map(([label, value]) => (
          <div key={label} className="py-4 sm:px-5 sm:first:pl-0">
            <dt className={LABEL}>{label}</dt>
            <dd className="mt-1.5 font-mono text-lg text-fg-strong tabular-nums">{value ?? <Skeleton className="h-6 w-24 rounded-sm" />}</dd>
          </div>
        ))}
      </dl>
      {d && (
        <div className="mt-3 overflow-x-auto rounded-lg bg-panel px-5 py-1 shadow-card">
          <table className="w-full min-w-[480px] border-collapse text-[13px]">
            <thead>
              <tr className="border-b border-line/70">
                <th className={th}>Universe</th>
                <th className={th}>Membership rule</th>
                <th className={cn(th, "text-right")}>Names per month</th>
              </tr>
            </thead>
            <tbody>
              {d.universes.map((u) => (
                <tr key={u.id} className="border-b border-line/70 last:border-0">
                  <td className="h-9 pr-3">
                    <span className="flex items-center gap-2 font-mono text-xs font-medium text-fg-strong">
                      <span className="size-1.5 rounded-full" style={{ background: UNIVERSE_COLORS[u.id] }} aria-hidden />
                      {u.id}
                    </span>
                  </td>
                  <td className="px-3 text-muted">
                    Enters in the top {u.entry_rank} by 30-day dollar volume
                    {u.exit_rank != null && <>, leaves outside the top {u.exit_rank}</>}
                  </td>
                  <td className="pl-3 text-right font-mono text-xs text-fg tabular-nums">
                    {u.min_members != null && u.max_members != null ? `${u.min_members}–${u.max_members}` : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
