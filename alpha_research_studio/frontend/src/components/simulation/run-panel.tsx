"use client";

import { Play } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type RefObject, useEffect } from "react";

import { Button } from "@/components/ui/button";
import { Notice, Panel, Spinner } from "@/components/ui/primitives";
import type { SubmitOut } from "@/lib/api/types";
import { useRunSimulation } from "@/lib/simulation/use-run-simulation";

import { RunErrorNotice } from "./run-error";
import { SimulationSettingsForm } from "./settings-form";

/** Settings form + Run button. Opens the result page after submitting unless `onSubmitted` is given. */
export function RunPanel({
  expression,
  canRun,
  signedIn,
  alphaVersionId,
  label,
  runRef,
  onSubmitted,
}: {
  expression: string;
  /** The current text validated without errors. */
  canRun: boolean;
  signedIn: boolean;
  alphaVersionId?: string;
  label?: string;
  /** Receives the run action (for the editor's Ctrl+Enter). */
  runRef?: RefObject<(() => void) | null>;
  onSubmitted?: (out: SubmitOut) => void;
}) {
  const router = useRouter();
  const sim = useRunSimulation({
    expression,
    alphaVersionId,
    label,
    onSubmitted: onSubmitted ?? ((out) => router.push(`/simulations/${out.simulations[0].id}`)),
  });

  useEffect(() => {
    if (!runRef) return;
    runRef.current = signedIn && canRun && !sim.submit.isPending ? () => void sim.run() : null;
  });

  const n = sim.form.universes.length;
  return (
    <Panel title="Simulate" icon={Play}>
      <SimulationSettingsForm value={sim.form} onChange={sim.update} errors={sim.errors} dataset={sim.dataset} disabled={sim.submit.isPending} />
      <div className="mt-4 space-y-2">
        {signedIn ? (
          <Button
            variant="primary"
            className="w-full"
            onClick={() => sim.run()}
            disabled={!canRun || sim.submit.isPending}
            title={canRun ? "Ctrl+Enter" : "Fix the expression first"}
          >
            {sim.submit.isPending ? <Spinner className="text-accent-ink" /> : <Play />}
            {n > 1 ? `Run on ${n} universes` : "Run simulation"}
          </Button>
        ) : (
          <Notice title="Sign in to run simulations">
            Writing and validating expressions is open to everyone.{" "}
            <Link className="text-accent hover:underline" href={`/signin?callbackUrl=${encodeURIComponent(`/editor?expr=${encodeURIComponent(expression)}`)}`}>
              Sign in with Google
            </Link>{" "}
            to run and save them.
          </Notice>
        )}
        {sim.submit.error && <RunErrorNotice error={sim.submit.error} />}
      </div>
    </Panel>
  );
}
