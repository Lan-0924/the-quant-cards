"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { signOut } from "next-auth/react";
import { useState } from "react";
import { Gauge, Trash2, UserRound } from "lucide-react";

import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Button } from "@/components/ui/button";
import { Meter, Notice, Panel, Skeleton } from "@/components/ui/primitives";
import { apiFetch, describeError } from "@/lib/api/client";
import type { MeOut } from "@/lib/api/types";

export function AccountDetails() {
  const me = useQuery({ queryKey: ["me"], queryFn: () => apiFetch<MeOut>("auth/me") });
  const [open, setOpen] = useState(false);
  const del = useMutation({
    mutationFn: () => apiFetch<void>("auth/account", { method: "DELETE", body: { confirm: "DELETE" } }),
    onSuccess: () => {
      void signOut({ redirectTo: "/" });
    },
  });

  if (me.isPending)
    return (
      <div className="grid gap-3 md:grid-cols-2" role="status" aria-label="Loading account">
        <Skeleton className="h-36" />
        <Skeleton className="h-36" />
      </div>
    );
  if (me.isError) return <Notice tone="error" title="Could not load account">{describeError(me.error)}</Notice>;
  const { user, quota } = me.data;

  return (
    <div className="grid gap-3 md:grid-cols-2">
      <Panel title="Profile" icon={UserRound}>
        <dl className="grid grid-cols-[7rem_1fr] gap-y-1 text-xs">
          <dt className="text-muted">Name</dt>
          <dd>{user.name ?? "—"}</dd>
          <dt className="text-muted">Email</dt>
          <dd>{user.email}</dd>
          <dt className="text-muted">Sign-in</dt>
          <dd className="capitalize">{user.provider}</dd>
          <dt className="text-muted">Member since</dt>
          <dd className="num">{new Date(user.created_at).toISOString().slice(0, 10)}</dd>
        </dl>
      </Panel>
      <Panel title="Simulation quota" icon={Gauge}>
        <div className="space-y-3">
          <Meter label="Submitted today (UTC)" used={quota.today} max={quota.daily_limit} />
          <Meter label="Running" used={quota.running} max={quota.max_running} />
          <Meter label="Queued" used={quota.queued} max={quota.max_queued} />
        </div>
      </Panel>
      <Panel title="Delete account" icon={Trash2} className="md:col-span-2">
        <div className="flex items-center justify-between gap-3">
          <p className="text-xs text-muted">Permanently delete your account, alphas and simulation history.</p>
          <Button variant="danger" size="sm" onClick={() => setOpen(true)}>
            Delete account
          </Button>
        </div>
        {del.isError && (
          <div className="mt-2">
            <Notice tone="error" title="Could not delete account">{describeError(del.error)}</Notice>
          </div>
        )}
      </Panel>
      <ConfirmDialog
        open={open}
        onOpenChange={setOpen}
        title="Delete your account?"
        description="This permanently deletes your account, all saved alphas and all simulation results. This cannot be undone."
        confirmLabel="Delete everything"
        confirmText="DELETE"
        pending={del.isPending}
        onConfirm={() => del.mutate()}
      />
    </div>
  );
}
