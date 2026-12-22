"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { ExprText } from "@/components/ui/expr-text";
import { Button } from "@/components/ui/button";
import { Input, Label, Notice, Textarea } from "@/components/ui/primitives";
import { apiFetch, describeError } from "@/lib/api/client";
import type { AlphaDetail } from "@/lib/api/types";

/** "Save as new alpha": name + hypothesis for the current expression. */
export function SaveAlphaDialog({
  open,
  onOpenChange,
  expression,
  onSaved,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  expression: string;
  onSaved: (alpha: AlphaDetail) => void;
}) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [hypothesis, setHypothesis] = useState("");
  const save = useMutation({
    mutationFn: () => apiFetch<AlphaDetail>("alphas", { method: "POST", body: { name, hypothesis, expression } }),
    onSuccess: (a) => {
      queryClient.invalidateQueries({ queryKey: ["alphas"] });
      setName("");
      setHypothesis("");
      onSaved(a);
    },
  });
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm animate-fade-in" />
        <Dialog.Content className="fixed top-1/2 left-1/2 z-50 w-[min(92vw,32rem)] -translate-x-1/2 -translate-y-1/2 rounded-xl border border-line-strong bg-panel p-5 shadow-pop">
          <Dialog.Title className="text-base font-semibold text-fg-strong">Save to your library</Dialog.Title>
          <Dialog.Description className="mt-1 text-xs text-muted">Your library is private. Later edits are saved as new versions.</Dialog.Description>
          <form
            className="mt-3 space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (name.trim()) save.mutate();
            }}
          >
            <div>
              <Label htmlFor="alpha-name">Name</Label>
              <Input id="alpha-name" value={name} maxLength={120} onChange={(e) => setName(e.target.value)} autoFocus />
            </div>
            <div>
              <Label htmlFor="alpha-hypothesis">Hypothesis (optional)</Label>
              <Textarea id="alpha-hypothesis" rows={3} maxLength={5000} value={hypothesis} onChange={(e) => setHypothesis(e.target.value)} placeholder="Why should this predict cross-sectional returns?" />
            </div>
            <div>
              <Label>Expression</Label>
              <ExprText expression={expression} className="surface-dark block max-h-24 overflow-auto rounded-md bg-bg px-2.5 py-2 text-xs break-all" />
            </div>
            {save.error && <Notice tone="error" title="Could not save">{describeError(save.error)}</Notice>}
            <div className="flex justify-end gap-2">
              <Dialog.Close asChild>
                <Button size="sm" type="button">
                  Cancel
                </Button>
              </Dialog.Close>
              <Button size="sm" variant="primary" type="submit" disabled={!name.trim() || save.isPending}>
                {save.isPending ? "Saving…" : "Save alpha"}
              </Button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
