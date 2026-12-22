"use client";

import dynamic from "next/dynamic";
import type { PlotParams } from "react-plotly.js";

import { COLORS } from "@/lib/theme";

/** Plotly (basic bundle: scatter/bar/pie), loaded only in the browser. */
export const Plot = dynamic<PlotParams>(
  async () => {
    const [{ default: Plotly }, { default: createPlotlyComponent }] = await Promise.all([
      import("plotly.js-basic-dist-min"),
      import("react-plotly.js/factory"),
    ]);
    return createPlotlyComponent(Plotly);
  },
  { ssr: false, loading: () => <div className="h-full min-h-[200px] animate-pulse rounded-lg bg-panel-2" /> },
);

/** Shared chart layout for the light content surfaces (studio theme tokens). */
export const CHART_LAYOUT = {
  paper_bgcolor: "rgba(0,0,0,0)",
  plot_bgcolor: "rgba(0,0,0,0)",
  font: { family: "JetBrains Mono, ui-monospace, SFMono-Regular, Menlo, Consolas, monospace", size: 11, color: COLORS.muted },
  margin: { l: 52, r: 12, t: 8, b: 32 },
  xaxis: { gridcolor: COLORS.line, linecolor: COLORS["line-strong"], zeroline: false },
  yaxis: { gridcolor: COLORS.line, linecolor: COLORS["line-strong"], zeroline: false },
  hoverlabel: { bgcolor: COLORS.panel, bordercolor: COLORS["line-strong"], font: { color: COLORS["fg-strong"] } },
  modebar: { bgcolor: "rgba(0,0,0,0)", color: COLORS.faint, activecolor: COLORS.accent },
  showlegend: false,
} as const;

export const PLOT_CONFIG = {
  displaylogo: false,
  responsive: true,
  modeBarButtonsToRemove: ["select2d", "lasso2d", "autoScale2d", "toggleSpikelines"],
} as const;
