"use client";

import { useMemo } from "react";

import { CHART_LAYOUT, Plot, PLOT_CONFIG } from "@/components/charts/plot";
import { SERIES_COLORS } from "@/components/simulation/equity-chart";
import type { UniverseInfo } from "@/lib/api/types";

/** Members per month for each universe (step chart: membership is fixed within a month). */
export function UniverseSizesChart({ universes }: { universes: UniverseInfo[] }) {
  const data = useMemo(
    () =>
      universes
        .filter((u) => u.monthly?.length)
        .map((u, i) => ({
          type: "scatter",
          mode: "lines",
          line: { shape: "hv", width: 1.4, color: SERIES_COLORS[i % SERIES_COLORS.length] },
          name: u.id,
          x: u.monthly!.map((m) => `${m.month}-01`),
          y: u.monthly!.map((m) => m.members),
          hovertemplate: "%{fullData.name} · %{x|%Y-%m}: %{y} members<extra></extra>",
        })),
    [universes],
  );
  if (!data.length) return null;
  return (
    <div style={{ height: 260 }}>
      <Plot
        data={data}
        layout={{
          ...CHART_LAYOUT,
          height: 260,
          showlegend: true,
          legend: { orientation: "h", x: 0, y: 1.12 },
          xaxis: { ...CHART_LAYOUT.xaxis, type: "date" },
          yaxis: { ...CHART_LAYOUT.yaxis, title: { text: "members", standoff: 6 }, rangemode: "tozero" },
        }}
        config={PLOT_CONFIG}
        useResizeHandler
        style={{ width: "100%", height: "100%" }}
      />
    </div>
  );
}
