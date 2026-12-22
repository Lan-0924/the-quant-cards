"use client";

import { FlaskRound, Play } from "lucide-react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { SimulationsTable } from "@/components/simulation/simulations-table";
import { ExprText } from "@/components/ui/expr-text";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Badge, EmptyState, Input, Label, Notice, PageHeader, Panel, Skeleton, SkeletonRows, Spinner, Textarea } from "@/components/ui/primitives";
import { ApiError, apiFetch, describeError } from "@/lib/api/client";
import { useAlpha, useSimulations } from "@/lib/api/queries";
import type { AlphaDetail } from "@/lib/api/types";
import { fmtDateTime } from "@/lib/format";

function EditForm({ alpha, onDone }: { alpha: AlphaDetail; onDone: () => void }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState(alpha.name);
  const [hypothesis, setHypothesis] = useState(alpha.hypothesis);
  const save = useMutation({
    mutationFn: () => apiFetch<AlphaDetail>(`alphas/${alpha.id}`, { method: "PATCH", body: { name, hypothesis } }),
    onSuccess: (a) => {
      queryClient.setQueryData(["alphas", "detail", alpha.id], a);
      queryClient.invalidateQueries({ queryKey: ["alphas", "list"] });
      onDone();
    },
  });
  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (name.trim()) save.mutate();
      }}
    >
      <div>
        <Label htmlFor="edit-name">Name</Label>
        <Input id="edit-name" value={name} maxLength={120} onChange={(e) => setName(e.target.value)} />
      </div>
      <div>
        <Label htmlFor="edit-hypothesis">Hypothesis</Label>
        <Textarea id="edit-hypothesis" rows={4} maxLength={5000} value={hypothesis} onChange={(e) => setHypothesis(e.target.value)} />
      </div>
      {save.error && <Notice tone="error" title="Could not save">{describeError(save.error)}</Notice>}
      <div className="flex gap-2">
        <Button size="sm" variant="primary" type="submit" disabled={!name.trim() || save.isPending}>
          Save
        </Button>
        <Button size="sm" type="button" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

export function AlphaDetailView({ id }: { id: string }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const alpha = useAlpha(id);
  const sims = useSimulations({ alpha_id: id, limit: 100 });
  const [editing, setEditing] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const duplicate = useMutation({
    mutationFn: () => apiFetch<AlphaDetail>(`alphas/${id}/duplicate`, { method: "POST" }),
    onSuccess: (a) => {
      queryClient.invalidateQueries({ queryKey: ["alphas"] });
      router.push(`/library/${a.id}`);
    },
  });
  const remove = useMutation({
    mutationFn: () => apiFetch<void>(`alphas/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["alphas"] });
      queryClient.invalidateQueries({ queryKey: ["simulations"] });
      router.push("/library");
    },
  });

  if (alpha.isPending) {
    return (
      <div className="space-y-4" role="status" aria-label="Loading alpha">
        <Skeleton className="h-9 w-72" />
        <div className="grid gap-4 lg:grid-cols-2">
          <Skeleton className="h-40" />
          <Skeleton className="h-40" />
        </div>
        <SkeletonRows rows={4} />
      </div>
    );
  }
  if (alpha.isError) {
    const notFound = alpha.error instanceof ApiError && alpha.error.status === 404;
    return (
      <>
        <PageHeader icon={FlaskRound} title="Alpha" />
        <Notice tone="error" title={notFound ? "Alpha not found" : "Could not load the alpha"}>
          {notFound ? "It does not exist or belongs to another account." : describeError(alpha.error)}
        </Notice>
      </>
    );
  }
  const a = alpha.data;
  const latest = a.latest_version;
  return (
    <>
      <PageHeader
        icon={FlaskRound}
        title={a.name}
        subtitle={`v${latest.version} · updated ${fmtDateTime(a.updated_at)}`}
        actions={
          <>
            <Button asChild size="sm" variant="primary">
              <Link href={`/editor?alpha=${a.id}`}>Open in editor</Link>
            </Button>
            <Button size="sm" onClick={() => setEditing(true)} disabled={editing}>
              Edit details
            </Button>
            <Button size="sm" onClick={() => duplicate.mutate()} disabled={duplicate.isPending}>
              Duplicate
            </Button>
            <Button size="sm" variant="danger" onClick={() => setConfirmDelete(true)}>
              Delete
            </Button>
          </>
        }
      />
      {(duplicate.error || remove.error) && (
        <div className="mb-3">
          <Notice tone="error" title="Action failed">
            {describeError(duplicate.error ?? remove.error)}
          </Notice>
        </div>
      )}
      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <Panel title="Hypothesis">
          {editing ? (
            <EditForm alpha={a} onDone={() => setEditing(false)} />
          ) : a.hypothesis ? (
            <p className="text-xs whitespace-pre-wrap text-fg">{a.hypothesis}</p>
          ) : (
            <p className="text-xs text-faint">No hypothesis written.</p>
          )}
        </Panel>
        <Panel title={`Versions (${a.n_versions})`} bodyClassName="p-0">
          <ol className="max-h-80 divide-y divide-line overflow-auto">
            {a.versions.map((v) => (
              <li key={v.id} className="px-3 py-2">
                <div className="flex items-center gap-2 text-2xs text-muted">
                  <Badge tone={v.id === latest.id ? "lavender" : "neutral"}>v{v.version}</Badge>
                  <span className="num">{fmtDateTime(v.created_at)}</span>
                  {v.note && <span className="truncate">· {v.note}</span>}
                  <Link className="ml-auto text-accent hover:underline" href={`/editor?expr=${encodeURIComponent(v.expression)}`}>
                    open
                  </Link>
                </div>
                <ExprText expression={v.expression} className="mt-1 block text-xs break-all" />
              </li>
            ))}
          </ol>
        </Panel>
      </div>
      <Panel title={`Simulations (${a.n_simulations})`} className="mt-3">
        {sims.isPending ? (
          <Spinner />
        ) : sims.isError ? (
          <Notice tone="error" title="Could not load simulations">
            {describeError(sims.error)}
          </Notice>
        ) : sims.data.items.length ? (
          <SimulationsTable items={sims.data.items} />
        ) : (
          <EmptyState icon={Play} title="Not simulated yet">Open the alpha in the workspace and run it.</EmptyState>
        )}
      </Panel>
      <ConfirmDialog
        open={confirmDelete}
        onOpenChange={setConfirmDelete}
        title={`Delete “${a.name}”?`}
        description="The alpha and all its versions are removed permanently. Its simulations stay in your history, detached from the alpha."
        confirmLabel="Delete alpha"
        pending={remove.isPending}
        onConfirm={() => remove.mutate()}
      />
    </>
  );
}
