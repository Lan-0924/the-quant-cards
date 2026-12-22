"use client";

import { useMemo } from "react";

import { CHART_LAYOUT, Plot, PLOT_CONFIG } from "@/components/charts/plot";
import { COLORS, SERIES_COLORS } from "@/lib/theme";

export interface EquitySeries {
  name: string;
  t: number[];
  equity: number[];
  color?: string;
}

export { SERIES_COLORS };

/** Additive equity curve(s): 1 + cumulative net return. Zoom, hover and reset via the mode bar. */
export function EquityChart({ series, height = 360 }: { series: EquitySeries[]; height?: number }) {
  const data = useMemo(
    () =>
      series.map((s, i) => ({
        type: "scatter",
        mode: "lines",
        name: s.name,
        x: s.t.map((v) => new Date(v * 1000)),
        y: s.equity,
        line: { width: 1.6, color: s.color ?? SERIES_COLORS[i % SERIES_COLORS.length] },
        hovertemplate: `${series.length > 1 ? "%{fullData.name}<br>" : ""}%{x|%Y-%m-%d %H:%M} UTC<br>equity %{y:.4f}<extra></extra>`,
      })),
    [series],
  );
  const layout = useMemo(
    () => ({
      ...CHART_LAYOUT,
      height,
      showlegend: series.length > 1,
      legend: { orientation: "h", x: 0, y: 1.08, font: { size: 11 } },
      hovermode: "x unified",
      xaxis: { ...CHART_LAYOUT.xaxis, type: "date", rangeslider: { visible: false } },
      yaxis: { ...CHART_LAYOUT.yaxis, title: { text: "equity", standoff: 6 }, tickformat: ".2f" },
      shapes: [{ type: "line", xref: "paper", x0: 0, x1: 1, y0: 1, y1: 1, line: { color: COLORS["line-strong"], width: 1, dash: "dot" } }],
    }),
    [height, series.length],
  );
  return (
    <div style={{ height }} data-testid="equity-chart">
      <Plot data={data} layout={layout} config={PLOT_CONFIG} useResizeHandler style={{ width: "100%", height: "100%" }} />
    </div>
  );
}
