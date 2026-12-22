"use client";

import { GitCompareArrows, History, Play, Search } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { SimulationsTable } from "@/components/simulation/simulations-table";
import { Button } from "@/components/ui/button";
import { ANY, Select } from "@/components/ui/overlays";
import { EmptyState, Input, Notice, Panel, SkeletonRows, Spinner } from "@/components/ui/primitives";
import { describeError } from "@/lib/api/client";
import { useSimulations } from "@/lib/api/queries";
import { useDebounced } from "@/lib/hooks/use-debounced";
import { UNIVERSES } from "@/lib/simulation/settings";

const PAGE = 50;
const MAX_COMPARE = 8;

/** Filter select; "" (all) is mapped to the Radix-safe ANY value. */
function FilterSelect({ label, value, onChange, options }: { label: string; value: string; onChange: (v: string) => void; options: [string, string][] }) {
  return (
    <Select
      ariaLabel={label}
      value={value || ANY}
      onValueChange={(v) => onChange(v === ANY ? "" : v)}
      options={options.map(([v, l]) => ({ value: v || ANY, label: l }))}
      className="w-40"
    />
  );
}

export function SimulationHistory() {
  const router = useRouter();
  const [status, setStatus] = useState("");
  const [universe, setUniverse] = useState("");
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const query = useDebounced(q.trim(), 300);
  const list = useSimulations({ status, universe, q: query, limit: PAGE, offset });

  const toggle = (id: string) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else if (next.size < MAX_COMPARE) next.add(id);
      return next;
    });
  const reset = (fn: () => void) => {
    fn();
    setOffset(0);
  };

  const total = list.data?.total ?? 0;
  return (
    <Panel
      title={list.data ? `${total} simulation${total === 1 ? "" : "s"}` : "Simulations"}
      actions={
        <>
          {selected.size > 0 && (
            <Button size="sm" variant="ghost" onClick={() => setSelected(new Set())}>
              Clear selection
            </Button>
          )}
          <Button
            size="sm"
            variant="primary"
            disabled={selected.size < 2}
            onClick={() => router.push(`/compare?ids=${[...selected].join(",")}`)}
          >
            <GitCompareArrows /> Compare {selected.size > 0 ? `(${selected.size})` : ""}
          </Button>
        </>
      }
    >
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Input className="w-72" placeholder="Search expression or label" value={q} onChange={(e) => reset(() => setQ(e.target.value))} aria-label="Search" />
        <FilterSelect
          label="Status"
          value={status}
          onChange={(v) => reset(() => setStatus(v))}
          options={[["", "All statuses"], ["completed", "Completed"], ["running", "Running"], ["pending", "Queued"], ["failed", "Failed"]]}
        />
        <FilterSelect
          label="Universe"
          value={universe}
          onChange={(v) => reset(() => setUniverse(v))}
          options={[["", "All universes"], ...UNIVERSES.map((u) => [u, u] as [string, string])]}
        />
        {list.isFetching && <Spinner />}
      </div>
      {list.isError ? (
        <Notice tone="error" title="Could not load simulations">
          {describeError(list.error)}
        </Notice>
      ) : list.isPending ? (
        <SkeletonRows rows={8} />
      ) : list.data.items.length === 0 ? (
        <EmptyState
          icon={query || status || universe ? Search : History}
          title={query || status || universe ? "No simulations match" : "No simulations yet"}
          action={
            !(query || status || universe) && (
              <Button asChild size="sm" variant="primary">
                <Link href="/editor">
                  <Play /> Run your first simulation
                </Link>
              </Button>
            )
          }
        >
          {query || status || universe ? "Try clearing a filter." : "Every run you start from the workspace is listed here."}
        </EmptyState>
      ) : (
        <>
          <SimulationsTable items={list.data.items} selected={selected} onToggle={toggle} />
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
        </>
      )}
    </Panel>
  );
}
