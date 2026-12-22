"use client";

import { FlaskConical, History, Info, SquareTerminal } from "lucide-react";
import Link from "next/link";

import { BatchSummary, BatchSwitcher, CompareBatchButton, ResultBody, SimulationInfo } from "@/components/simulation/result-view";
import { StatusBadge } from "@/components/simulation/status-badge";
import { ExprText } from "@/components/ui/expr-text";
import { Button } from "@/components/ui/button";
import { Notice, PageHeader, Panel, Skeleton } from "@/components/ui/primitives";
import { ApiError, describeError } from "@/lib/api/client";
import { useSimulation, useSimulationGroup } from "@/lib/api/queries";

export function SimulationResult({ id }: { id: string }) {
  const sim = useSimulation(id);
  const d = sim.data;
  const active = d?.status === "pending" || d?.status === "running";
  const group = useSimulationGroup(d?.group_id, active);
  const siblings = (group.data?.items ?? []).slice().sort((a, b) => a.universe.localeCompare(b.universe, "en", { numeric: true }));

  if (sim.isPending) {
    return (
      <div className="space-y-3" role="status" aria-label="loading">
        <Skeleton className="h-9 w-72" />
        <Skeleton className="h-14 w-full" />
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-20" />
          ))}
        </div>
        <Skeleton className="h-[380px] w-full" />
      </div>
    );
  }
  if (sim.isError || !d) {
    const notFound = sim.error instanceof ApiError && sim.error.status === 404;
    return (
      <>
        <PageHeader title="Simulation" icon={FlaskConical} />
        <Notice tone="error" title={notFound ? "Simulation not found" : "Could not load the simulation"}>
          {notFound ? "It does not exist or belongs to another account." : describeError(sim.error)}
        </Notice>
      </>
    );
  }

  return (
    <>
      <PageHeader
        icon={FlaskConical}
        title={d.label ? `${d.label} · ${d.universe}` : `Simulation · ${d.universe}`}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            <StatusBadge status={d.status} />
            <span className="num">
              {d.start} → {d.end} · {d.cost_bps} bps
            </span>
          </span>
        }
        actions={
          <>
            <Button asChild size="sm" variant="primary">
              <Link href={`/editor?expr=${encodeURIComponent(d.expression)}`}>
                <SquareTerminal /> Open in workspace
              </Link>
            </Button>
            <Button asChild size="sm" variant="ghost">
              <Link href="/simulations">
                <History /> History
              </Link>
            </Button>
          </>
        }
      />

      <div className="surface-dark mb-4 rounded-lg bg-panel px-4 py-3 shadow-card">
        <div className="text-2xs font-medium text-muted">Expression</div>
        <ExprText expression={d.expression} className="mt-1 block break-all text-[13px]" />
      </div>

      {siblings.length > 1 && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <BatchSwitcher siblings={siblings} currentId={d.id} />
          <div className="flex items-center gap-3">
            <BatchSummary siblings={siblings} />
            <CompareBatchButton groupId={d.group_id} siblings={siblings} />
          </div>
        </div>
      )}

      <div className="mb-4">
        <ResultBody sim={d} />
      </div>

      <Panel title="Simulation details" icon={Info}>
        <SimulationInfo sim={d} />
      </Panel>
    </>
  );
}
