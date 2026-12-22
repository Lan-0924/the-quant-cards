/**
 * Theme colours for code that cannot use CSS classes (Monaco, Plotly). The studio is hybrid:
 * `LIGHT` mirrors the default `@theme` block of `app/globals.css` (pages, tables, charts) and `DARK`
 * mirrors its `.surface-dark` scope (navigation, the expression editor, code blocks, tooltips).
 * `theme.test.ts` fails if either drifts from the CSS.
 */
export const LIGHT = {
  bg: "#edf0f4",
  panel: "#ffffff",
  "panel-2": "#f6f7fa",
  "panel-3": "#e7ebf0",
  line: "#e0e4ea",
  "line-strong": "#cbd2dc",
  fg: "#283041",
  "fg-strong": "#111827",
  muted: "#525e72",
  faint: "#5c677b",
  accent: "#3a66a3",
  "accent-strong": "#2a4f86",
  lavender: "#6c56a8",
  pos: "#14725b",
  neg: "#ad4239",
  warn: "#865810",
  "syn-operator": "#34609c",
  "syn-field": "#6a4cab",
  "syn-aggregation": "#685896",
  "syn-parameter": "#5a6377",
  "syn-number": "#855610",
  "series-1": "#3f6fae",
  "series-2": "#23907a",
  "series-3": "#c0862a",
  "series-4": "#8566c4",
  "series-5": "#c95c50",
  "series-6": "#3390a6",
  "series-7": "#b0628a",
  "series-8": "#7a8497",
} as const;

/** Midnight-slate scope (`.surface-dark`); series colours are not redefined there. */
export const DARK = {
  bg: "#0d1320",
  panel: "#121a2a",
  "panel-2": "#182133",
  "panel-3": "#1f293d",
  line: "#222c40",
  "line-strong": "#2f3b52",
  fg: "#d4dbe7",
  "fg-strong": "#f0f3f8",
  muted: "#9aa6bd",
  faint: "#8a96ae",
  accent: "#7ba0d4",
  "accent-strong": "#a4c0e7",
  lavender: "#b7a5e0",
  pos: "#5cc1a6",
  neg: "#ea8b7e",
  warn: "#dfb06a",
  "syn-operator": "#93b4e0",
  "syn-field": "#bba8e5",
  "syn-aggregation": "#a497d2",
  "syn-parameter": "#9aa6bd",
  "syn-number": "#dab880",
} as const;

/** Colours of the light content area, where the charts live. */
export const COLORS = LIGHT;

export type ColorName = keyof typeof LIGHT;

/** Line colours for multi-series charts (universes, compared simulations). */
export const SERIES_COLORS: string[] = [1, 2, 3, 4, 5, 6, 7, 8].map((i) => LIGHT[`series-${i}` as ColorName]);

/** Fixed colour per universe so U20…U100 look the same on every chart. */
export const UNIVERSE_COLORS: Record<string, string> = {
  U20: LIGHT["series-1"],
  U50: LIGHT["series-2"],
  U80: LIGHT["series-3"],
  U100: LIGHT["series-4"],
};

/** `#rrggbb` → `rrggbb` (Monaco token rules want no hash). */
export const bare = (hex: string) => hex.replace(/^#/, "");
