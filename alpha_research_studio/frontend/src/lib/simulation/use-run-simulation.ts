"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";

import { apiFetch } from "@/lib/api/client";
import { useDataset } from "@/lib/api/queries";
import type { SubmitOut } from "@/lib/api/types";

import { DEFAULT_FORM, type SettingsErrors, type SettingsForm, validateSettings } from "./settings";

export const FORM_KEY = "qc-studio:sim-settings";

/**
 * Saved universes and period, restored on the next visit. The cost is deliberately not restored:
 * every visit starts at the default cost (0 bps), so a user who changes nothing runs cost-free.
 */
export function loadForm(): SettingsForm {
  if (typeof window === "undefined") return DEFAULT_FORM;
  try {
    const raw = window.localStorage.getItem(FORM_KEY);
    const v = raw ? (JSON.parse(raw) as Partial<SettingsForm>) : null;
    if (v && Array.isArray(v.universes) && typeof v.start === "string" && typeof v.end === "string") {
      return { universes: v.universes.filter((u) => typeof u === "string"), start: v.start, end: v.end, cost_bps: DEFAULT_FORM.cost_bps };
    }
  } catch {
    /* ignore a corrupt saved form */
  }
  return DEFAULT_FORM;
}

/**
 * Simulation settings (remembered in localStorage), client-side validation and submission.
 * `onSubmitted` decides what happens next: the workspace shows results in place, other callers navigate.
 */
export function useRunSimulation({
  expression,
  alphaVersionId,
  label,
  onSubmitted,
}: {
  expression: string;
  alphaVersionId?: string;
  label?: string;
  onSubmitted: (out: SubmitOut) => void;
}) {
  const queryClient = useQueryClient();
  const dataset = useDataset();
  // Start from the defaults on both server and client (no hydration mismatch), then restore the saved form.
  const [form, setForm] = useState<SettingsForm>(DEFAULT_FORM);
  const [errors, setErrors] = useState<SettingsErrors>({});
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setForm(loadForm());
  }, []);

  const submit = useMutation({
    mutationFn: (body: unknown) => apiFetch<SubmitOut>("simulations", { method: "POST", body }),
    onSuccess: (out) => {
      queryClient.invalidateQueries({ queryKey: ["simulations"] });
      queryClient.invalidateQueries({ queryKey: ["me"] });
      onSubmitted(out);
    },
  });

  const update = useCallback((v: SettingsForm) => {
    setForm(v);
    setErrors({});
    window.localStorage.setItem(FORM_KEY, JSON.stringify(v));
  }, []);

  /** Validates the settings; returns false (and sets `errors`) instead of submitting when invalid. */
  const run = (): boolean => {
    const coverage = dataset.data ? { start: dataset.data.coverage_start, end: dataset.data.coverage_end } : undefined;
    const checked = validateSettings(form, coverage);
    if (!checked.ok) {
      setErrors(checked.errors);
      return false;
    }
    submit.reset();
    submit.mutate({ expression, settings: checked.value, label: label || undefined, alpha_version_id: alphaVersionId });
    return true;
  };

  return { form, update, errors, run, submit, dataset: dataset.data };
}
