"use client";

import { useQuery } from "@tanstack/react-query";

import { Tip } from "@/components/ui/overlays";
import { apiFetch } from "@/lib/api/client";
import type { ServiceStatusOut } from "@/lib/api/types";
import { cn } from "@/lib/utils";

/** Dot and word showing simulation-service availability (public `GET /status`), details in a tooltip. */
export function ServiceStatus() {
  const { data, isError } = useQuery({
    queryKey: ["status"],
    queryFn: () => apiFetch<ServiceStatusOut>("status"),
    refetchInterval: 30_000,
    retry: false,
  });
  let tone = "bg-faint";
  let short = "Checking";
  let detail: React.ReactNode = "Checking the research service…";
  if (isError) {
    tone = "bg-neg";
    short = "Offline";
    detail = "Research service unreachable. Writing and validating still need it; try again in a minute.";
  } else if (data) {
    if (!data.accepting_jobs) {
      tone = "bg-warn";
      short = "Busy";
      detail = data.reason ? `Simulations paused: ${data.reason}` : "Simulations paused";
    } else {
      tone = "bg-pos";
      short = "Online";
      detail = (
        <>
          Simulations available · queue <span className="num">{data.queue_depth}/{data.max_queue}</span> · running{" "}
          <span className="num">
            {data.running}/{data.worker_slots}
          </span>
        </>
      );
    }
  }
  const label = isError ? "Research service unreachable" : short === "Online" ? "Simulations available" : short === "Busy" ? "Simulations paused" : "Checking service";
  return (
    <Tip side="bottom" content={detail}>
      <span tabIndex={0} aria-label={label} className="flex h-7 items-center gap-1.5 text-xs text-muted">
        <span className={cn("inline-flex size-1.5 rounded-full", tone)} aria-hidden />
        {short}
      </span>
    </Tip>
  );
}
