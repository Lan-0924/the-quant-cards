"use client";

import { Library, Plus, Search } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { ExprText } from "@/components/ui/expr-text";
import { Button } from "@/components/ui/button";
import { EmptyState, Input, Notice, Panel, SkeletonRows, Spinner } from "@/components/ui/primitives";
import { describeError } from "@/lib/api/client";
import { useAlphas } from "@/lib/api/queries";
import { fmtDateTime, fmtDrawdown, fmtFitness, fmtSharpe, fmtTurnover } from "@/lib/format";
import { useDebounced } from "@/lib/hooks/use-debounced";

const PAGE = 50;

export function AlphaLibrary() {
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const query = useDebounced(q.trim(), 300);
  const list = useAlphas(query, PAGE, offset);
  const total = list.data?.total ?? 0;

  return (
    <Panel
      title={list.data ? `${total} alpha${total === 1 ? "" : "s"}` : "Alphas"}
      actions={
        <Button asChild size="sm" variant="primary">
          <Link href="/editor">
            <Plus /> New alpha
          </Link>
        </Button>
      }
    >
      <div className="mb-3 flex items-center gap-2">
        <Input
          className="w-72"
          placeholder="Search name, hypothesis or expression"
          aria-label="Search alphas"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setOffset(0);
          }}
        />
        {list.isFetching && <Spinner />}
      </div>
      {list.isError ? (
        <Notice tone="error" title="Could not load your library">
          {describeError(list.error)}
        </Notice>
      ) : list.isPending ? (
        <SkeletonRows rows={6} />
      ) : list.data.items.length === 0 ? (
        <EmptyState
          icon={query ? Search : Library}
          title={query ? "No alphas match" : "Your library is empty"}
          action={
            !query && (
              <Button asChild size="sm" variant="primary">
                <Link href="/editor">
                  <Plus /> Write your first alpha
                </Link>
              </Button>
            )
          }
        >
          {query ? "Try another name, hypothesis or expression." : "Write an expression in the workspace and press Save to keep it here, with every version."}
        </EmptyState>
      ) : (
        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th className="font-medium">Name</th>
                <th className="font-medium">Latest expression</th>
                <th className="text-right font-medium">Versions</th>
                <th className="text-right font-medium">Runs</th>
                <th className="font-medium">Last result</th>
                <th className="font-medium">Updated</th>
              </tr>
            </thead>
            <tbody>
              {list.data.items.map((a) => (
                <tr key={a.id}>
                  <td className="font-medium">
                    <Link className="text-fg-strong hover:text-accent" href={`/library/${a.id}`}>
                      {a.name}
                    </Link>
                  </td>
                  <td className="max-w-[420px] truncate" title={a.latest_version.expression}>
                    <ExprText expression={a.latest_version.expression} />
                  </td>
                  <td className="num text-right">{a.n_versions}</td>
                  <td className="num text-right">{a.n_simulations}</td>
                  <td className="num whitespace-nowrap text-muted">
                    {a.last_result ? (
                      <Link href={`/simulations/${a.last_result.simulation_id}`} className="hover:text-accent">
                        {a.last_result.universe} · S {fmtSharpe(a.last_result.sharpe)} · T {fmtTurnover(a.last_result.turnover)} · F{" "}
                        {fmtFitness(a.last_result.fitness)} · DD {fmtDrawdown(a.last_result.max_drawdown)}
                      </Link>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="num whitespace-nowrap text-muted">{fmtDateTime(a.updated_at).replace(" UTC", "")}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {total > PAGE && (
            <div className="mt-3 flex items-center justify-end gap-2 text-xs text-muted">
              <span className="num">
                {offset + 1}–{Math.min(offset + PAGE, total)} of {total}
              </span>
              <Button size="sm" variant="ghost" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
                Previous
              </Button>
              <Button size="sm" variant="ghost" disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>
                Next
              </Button>
            </div>
          )}
        </div>
      )}
    </Panel>
  );
}
