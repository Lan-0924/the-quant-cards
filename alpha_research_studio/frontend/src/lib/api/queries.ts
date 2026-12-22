"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useMemo } from "react";

import { indexLanguage } from "@/lib/editor/language";

import { apiFetch } from "./client";
import type {
  AlphaDetail,
  AlphaList,
  DatasetSummary,
  LanguageBundle,
  MeOut,
  SeriesOut,
  SimulationDetail,
  SimulationList,
  SimulationStatus,
  ValidationOut,
} from "./types";

export function useLanguage() {
  const query = useQuery({
    queryKey: ["registry", "language"],
    queryFn: ({ signal }) => apiFetch<LanguageBundle>("registry/language", { signal }),
    staleTime: Infinity,
    gcTime: Infinity,
  });
  const index = useMemo(() => (query.data ? indexLanguage(query.data) : null), [query.data]);
  return { ...query, index };
}

export function useValidation(expression: string) {
  return useQuery({
    queryKey: ["validate", expression],
    queryFn: ({ signal }) =>
      apiFetch<ValidationOut>("expressions/validate", { method: "POST", body: { expression }, signal }),
    enabled: expression.trim().length > 0,
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000,
    retry: false,
  });
}

export function useDataset() {
  return useQuery({
    queryKey: ["datasets", "qc_binance_usdm_pv_1h"],
    queryFn: ({ signal }) => apiFetch<DatasetSummary>("datasets/qc_binance_usdm_pv_1h", { signal }),
    staleTime: 60 * 60_000,
  });
}

const ACTIVE: SimulationStatus[] = ["pending", "running"];

/** Simulation detail, polled while queued or running. */
export function useSimulation(id: string) {
  return useQuery({
    queryKey: ["simulation", id],
    queryFn: ({ signal }) => apiFetch<SimulationDetail>(`simulations/${encodeURIComponent(id)}`, { signal }),
    refetchInterval: (q) => (q.state.data && ACTIVE.includes(q.state.data.status) ? 1500 : false),
  });
}

export function useSimulationSeries(id: string, resolution: "1h" | "1d", enabled: boolean) {
  return useQuery({
    queryKey: ["simulation", id, "series", resolution],
    queryFn: ({ signal }) =>
      apiFetch<SeriesOut>(`simulations/${encodeURIComponent(id)}/result?resolution=${resolution}`, { signal }),
    enabled,
    staleTime: Infinity,
  });
}

/** Other runs of the same submission (one per universe). */
export function useSimulationGroup(groupId: string | null | undefined, poll: boolean) {
  return useQuery({
    queryKey: ["simulations", "group", groupId],
    queryFn: ({ signal }) =>
      apiFetch<SimulationList>(`simulations?group_id=${encodeURIComponent(groupId ?? "")}&limit=10`, { signal }),
    enabled: !!groupId,
    refetchInterval: poll ? 2000 : false,
  });
}

export interface SimulationFilters {
  status?: string;
  universe?: string;
  q?: string;
  alpha_id?: string;
  limit?: number;
  offset?: number;
}

export function simulationsQueryString(f: SimulationFilters): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(f)) if (v !== undefined && v !== "" && v !== null) p.set(k, String(v));
  return p.toString();
}

/** The user's simulations; polls while any listed run is queued or running. */
export function useSimulations(filters: SimulationFilters) {
  return useQuery({
    queryKey: ["simulations", "list", filters],
    queryFn: ({ signal }) => apiFetch<SimulationList>(`simulations?${simulationsQueryString(filters)}`, { signal }),
    placeholderData: keepPreviousData,
    refetchInterval: (q) => (q.state.data?.items.some((s) => ACTIVE.includes(s.status)) ? 3000 : false),
  });
}

export function useAlphas(q: string, limit = 50, offset = 0) {
  return useQuery({
    queryKey: ["alphas", "list", q, limit, offset],
    queryFn: ({ signal }) =>
      apiFetch<AlphaList>(`alphas?${new URLSearchParams({ ...(q ? { q } : {}), limit: String(limit), offset: String(offset) })}`, { signal }),
    placeholderData: keepPreviousData,
  });
}

export function useAlpha(id: string | null | undefined) {
  return useQuery({
    queryKey: ["alphas", "detail", id],
    queryFn: ({ signal }) => apiFetch<AlphaDetail>(`alphas/${encodeURIComponent(id ?? "")}`, { signal }),
    enabled: !!id,
  });
}

/** Signed-in profile and quota usage. */
export function useMe(enabled = true) {
  return useQuery({ queryKey: ["me"], queryFn: ({ signal }) => apiFetch<MeOut>("auth/me", { signal }), enabled });
}
