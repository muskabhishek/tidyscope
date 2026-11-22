import { useState } from "react";

import { fmtInt, fmtNum } from "../../lib/format";

interface Props {
  counts: number[];
  edges: number[];
  label: string;
  height?: number;
  integer?: boolean;
}

/**
 * Column histogram built with CSS flex — no JS measuring, so it always fits its container.
 * Specs: bars ≤24px thick, 2px surface gap, 4px rounded data-end, square baseline,
 * hairline baseline, per-bin hover tooltip with a full-height hit target.
 */
export function Histogram({ counts, edges, label, height = 72, integer = false }: Props) {
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(...counts, 1);
  const total = counts.reduce((a, b) => a + b, 0) || 1;
  const fmt = (v: number) => (integer ? fmtInt(v) : fmtNum(v));
  const rangeLabel = (i: number) =>
    integer && edges[i + 1] - edges[i] <= 1 ? fmt(Math.ceil(edges[i])) : `${fmt(edges[i])} – ${fmt(edges[i + 1])}`;
  const n = counts.length;

  return (
    <figure className="relative min-w-0" aria-label={`Distribution of ${label}`}>
      <div className="flex items-end border-b border-line" style={{ height }} onMouseLeave={() => setHover(null)}>
        {counts.map((c, i) => (
          <div
            key={i}
            className="flex h-full min-w-0 flex-1 items-end justify-center px-px"
            onMouseEnter={() => setHover(i)}
          >
            {c > 0 && (
              <div
                className="w-full max-w-6 rounded-t-[4px] transition-colors"
                style={{
                  height: `${Math.max((c / max) * 100, 2)}%`,
                  background: hover === i ? "var(--accent-hover)" : "var(--accent)",
                }}
              />
            )}
          </div>
        ))}
      </div>
      <div className="mt-1 flex justify-between text-[11px] text-ink-3 tabular">
        <span>{fmt(edges[0])}</span>
        <span>{fmt(edges[edges.length - 1])}</span>
      </div>
      {hover !== null && (
        <div
          role="tooltip"
          className="pointer-events-none absolute -top-7 z-10 -translate-x-1/2 rounded-md border border-line bg-surface px-2 py-1 text-xs whitespace-nowrap text-ink shadow-md"
          style={{ left: `clamp(4.5rem, ${((hover + 0.5) / n) * 100}%, calc(100% - 4.5rem))` }}
        >
          <span className="text-ink-2">{rangeLabel(hover)}</span>
          <span className="ml-2 font-semibold tabular">{fmtInt(counts[hover])}</span>
          <span className="ml-1 text-ink-3">({Math.round((counts[hover] / total) * 100)}%)</span>
        </div>
      )}
      <figcaption className="sr-only">
        {counts.map((c, i) => `${rangeLabel(i)}: ${c}`).join("; ")}
      </figcaption>
    </figure>
  );
}
