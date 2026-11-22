import type { Measure } from "./types";

/** Categorical slot colour by position (fixed order, never cycled); "Other" is neutral gray. */
export function catColor(index: number, label?: string): string {
  if (label === "Other" || index >= 8) return "var(--cat-other)";
  return `var(--cat-${index + 1})`;
}

/** Sequential blue step for a 0–1 strength; negligible values recede to the surface. */
export function seqColor(value: number | null | undefined): string {
  if (value == null) return "transparent";
  if (value < 0.1) return "var(--surface-2)";
  const step = Math.min(6, Math.floor(((value - 0.1) / 0.9) * 7));
  return `var(--seq-${step})`;
}

/** Text that sits on a sequential cell: light cells get dark ink and dark cells get white (in both themes). */
export function seqInk(value: number | null | undefined, dark: boolean): string {
  if (value == null || value < 0.1) return "var(--ink-3)";
  const step = Math.min(6, Math.floor(((value - 0.1) / 0.9) * 7));
  // light theme: steps 0–2 are light; dark theme ramp is reversed (steps 5–6 are light)
  const lightCell = dark ? step >= 5 : step <= 2;
  return lightCell ? "#0b0b0b" : "#ffffff";
}

export const MEASURE_LABEL: Record<Measure, string> = {
  pearson: "Correlation (r)",
  cramers_v: "Cramér's V",
  eta: "Correlation ratio (η)",
};

export function strengthWord(v: number): string {
  if (v >= 0.5) return "strong";
  if (v >= 0.3) return "moderate";
  if (v >= 0.1) return "weak";
  return "negligible";
}

export const INSIGHT_KIND_LABEL: Record<string, string> = {
  target_drivers: "Key drivers",
  target_driver: "Linked to target",
  class_imbalance: "Imbalance",
  correlation: "Correlation",
  group_difference: "Group difference",
  category_link: "Category link",
  redundant: "Near-duplicate",
  dominant_value: "Low variety",
};

export function pValueText(p: number | null | undefined): string {
  if (p == null) return "";
  return p < 0.001 ? "p < 0.001" : `p = ${p.toFixed(3)}`;
}

/** Linear scale helper with a little padding. */
export function makeScale(values: number[], pad = 0.06) {
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const span = hi - lo || Math.abs(hi) || 1;
  const min = lo - span * pad;
  const max = hi + span * pad;
  return { min, max, pos: (v: number) => ((v - min) / (max - min)) * 100 };
}
