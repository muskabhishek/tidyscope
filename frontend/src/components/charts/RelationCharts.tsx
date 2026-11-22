import { useState } from "react";

import { fmtInt, fmtNum, fmtPct } from "../../lib/format";
import type {
  BinnedLineChart,
  Chart,
  HistogramChart,
  ValueBarsChart,
  GroupStatsChart,
  StackedShareChart,
  StrengthBarsChart,
} from "../../lib/types";
import { catColor, makeScale } from "../../lib/viz";
import { cx } from "../ui";
import { Histogram } from "./Histogram";
import { TopValues } from "./TopValues";

export function ChartView({
  chart,
  onSelect,
  selected,
}: {
  chart: Chart | HistogramChart | ValueBarsChart;
  onSelect?: (col: string) => void;
  selected?: string;
}) {
  switch (chart.type) {
    case "histogram":
      return <Histogram counts={chart.counts} edges={chart.edges} label={chart.column} />;
    case "value_bars":
      return <ValueBars chart={chart} />;
    case "group_stats":
      return <GroupStats chart={chart} />;
    case "stacked_share":
      return <StackedShare chart={chart} />;
    case "binned_line":
      return <BinnedLine chart={chart} />;
    case "strength_bars":
      return <StrengthBars chart={chart} onSelect={onSelect} selected={selected} />;
    case "class_balance":
      return <TopValues values={chart.classes} totalUnique={chart.classes.length} limit={8} />;
  }
}

// --------------------------------------------------------------------------- //
/** Ranked bars for a computed value per group (totals, maxima…); value at the tip. */
export function ValueBars({ chart }: { chart: ValueBarsChart }) {
  const max = Math.max(...chart.items.map((i) => Math.abs(i.value)), 1e-9);
  return (
    <figure aria-label={chart.label}>
      <ul className="space-y-1.5">
        {chart.items.map((i) => (
          <li
            key={i.label}
            className="grid grid-cols-[minmax(0,8rem)_1fr] items-center gap-2 text-xs"
            title={`${i.label}: ${fmtNum(i.value)} (${fmtInt(i.n)} rows)`}
          >
            <span className="truncate text-ink-2">{i.label}</span>
            <span className="flex min-w-0 items-center gap-1.5">
              <span
                className="h-2.5 shrink-0 rounded-r bg-accent"
                style={{ width: `calc((100% - 5rem) * ${Math.max(i.value, 0) / max})`, minWidth: 2 }}
              />
              <span className="shrink-0 text-ink tabular">{fmtNum(i.value)}</span>
            </span>
          </li>
        ))}
      </ul>
      <figcaption className="mt-1 text-xs text-ink-3">{chart.label}</figcaption>
    </figure>
  );
}

// --------------------------------------------------------------------------- //
/** Ranked strength bars (0–1), one hue; value + strength word at the tip. */
export function StrengthBars({
  chart,
  onSelect,
  selected,
}: {
  chart: StrengthBarsChart;
  onSelect?: (col: string) => void;
  selected?: string;
}) {
  return (
    <ul className="space-y-1">
      {chart.bars.map((b) => {
        const content = (
          <>
            <span className="truncate text-left text-ink-2">{b.column}</span>
            <span className="flex min-w-0 items-center gap-2">
              <span
                className="h-2.5 shrink-0 rounded-r bg-accent"
                style={{ width: `calc((100% - 6.5rem) * ${b.value})`, minWidth: 2 }}
              />
              <span className="shrink-0 text-ink tabular">
                {b.value.toFixed(2)} <span className="text-ink-3">· {b.strength}</span>
              </span>
            </span>
          </>
        );
        const cls = "grid w-full grid-cols-[minmax(0,9rem)_1fr] items-center gap-2 rounded-md px-1.5 py-1 text-xs";
        return (
          <li key={b.column}>
            {onSelect ? (
              <button
                type="button"
                onClick={() => onSelect(b.column)}
                aria-pressed={selected === b.column}
                className={cx(cls, "hover:bg-surface-2", selected === b.column && "bg-accent-soft")}
              >
                {content}
              </button>
            ) : (
              <div className={cls}>{content}</div>
            )}
          </li>
        );
      })}
    </ul>
  );
}

// --------------------------------------------------------------------------- //
/** Dot plot: mean per group (dot) over its middle-50% range (track); hairline = overall mean. */
export function GroupStats({ chart }: { chart: GroupStatsChart }) {
  const groups = chart.groups.filter((g) => g.mean != null);
  const values = groups.flatMap((g) => [g.mean!, g.q1 ?? g.mean!, g.q3 ?? g.mean!]);
  if (chart.overall_mean != null) values.push(chart.overall_mean);
  const scale = makeScale(values);

  return (
    <figure aria-label={`${chart.value_column} by ${chart.group_column}`}>
      <div className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-ink-3">
        <span className="flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full bg-accent ring-2 ring-surface" /> average {chart.value_column}
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-1.5 w-4 rounded-full bg-accent-track" /> middle 50% of rows
        </span>
        {chart.overall_mean != null && (
          <span className="flex items-center gap-1.5">
            <span className="h-3 w-px bg-ink-3" /> overall {fmtNum(chart.overall_mean)}
          </span>
        )}
      </div>
      <ul className="space-y-1.5">
        {groups.map((g) => (
          <li
            key={g.group}
            className="grid grid-cols-[minmax(0,8rem)_1fr_3.5rem] items-center gap-2 text-xs"
            title={`${g.group}: average ${fmtNum(g.mean)}, median ${fmtNum(g.median)}, middle 50% ${fmtNum(g.q1)}–${fmtNum(g.q3)} (${fmtInt(g.n)} rows)`}
          >
            <span className="truncate text-ink-2">
              {g.group} <span className="text-ink-3">· {fmtInt(g.n)}</span>
            </span>
            <span className="relative h-4">
              {chart.overall_mean != null && (
                <span className="absolute top-0 bottom-0 w-px bg-ink-3" style={{ left: `${scale.pos(chart.overall_mean)}%` }} />
              )}
              <span
                className="absolute top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-accent-track"
                style={{
                  left: `${scale.pos(g.q1 ?? g.mean!)}%`,
                  width: `${Math.max(scale.pos(g.q3 ?? g.mean!) - scale.pos(g.q1 ?? g.mean!), 0.5)}%`,
                }}
              />
              <span
                className="absolute top-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-accent ring-2 ring-surface"
                style={{ left: `${scale.pos(g.mean!)}%` }}
              />
            </span>
            <span className="text-right font-medium text-ink tabular">{fmtNum(g.mean)}</span>
          </li>
        ))}
      </ul>
      <div className="mt-1 grid grid-cols-[minmax(0,8rem)_1fr_3.5rem] gap-2 text-[11px] text-ink-3 tabular">
        <span />
        <span className="flex justify-between">
          <span>{fmtNum(scale.min)}</span>
          <span>{fmtNum(scale.max)}</span>
        </span>
        <span />
      </div>
    </figure>
  );
}

// --------------------------------------------------------------------------- //
/** 100% stacked bars: share of each series class within every row level, plus an overall row. */
export function StackedShare({ chart }: { chart: StackedShareChart }) {
  const [showTable, setShowTable] = useState(false);
  const rows = [{ row: "All rows", n: chart.rows.reduce((a, r) => a + r.n, 0), shares: chart.overall, overall: true }, ...chart.rows];

  return (
    <figure aria-label={`${chart.series_column} within each ${chart.row_column}`}>
      <ul className="mb-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-ink-2" aria-label="Legend">
        {chart.series.map((s, i) => (
          <li key={s} className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm" style={{ background: catColor(i, s) }} />
            {s}
          </li>
        ))}
      </ul>
      <ul className="space-y-1.5">
        {rows.map((r) => (
          <li
            key={r.row}
            className={cx(
              "grid grid-cols-[minmax(0,8rem)_1fr] items-center gap-2 text-xs",
              "overall" in r && "border-b border-line pb-1.5",
            )}
          >
            <span className={cx("truncate", "overall" in r ? "font-medium text-ink" : "text-ink-2")}>
              {r.row} <span className="text-ink-3">· {fmtInt(r.n)}</span>
            </span>
            <span className="flex h-3.5 gap-[2px] overflow-hidden rounded">
              {r.shares.map((share, i) =>
                share ? (
                  <span
                    key={i}
                    className="h-full"
                    style={{ flexGrow: share, flexBasis: 0, background: catColor(i, chart.series[i]) }}
                    title={`${r.row} · ${chart.series[i]}: ${fmtPct(share * 100, 0)}`}
                  />
                ) : null,
              )}
            </span>
          </li>
        ))}
      </ul>
      <button
        type="button"
        onClick={() => setShowTable(!showTable)}
        className="mt-2 text-xs font-medium text-ink-3 hover:text-ink"
        aria-expanded={showTable}
      >
        {showTable ? "Hide numbers" : "Show numbers"}
      </button>
      {showTable && (
        <div className="mt-2 overflow-x-auto">
          <table className="w-full text-xs tabular">
            <thead>
              <tr className="text-ink-3">
                <th className="py-1 pr-3 text-left font-medium">{chart.row_column}</th>
                {chart.series.map((s) => (
                  <th key={s} className="px-2 py-1 text-right font-medium whitespace-nowrap">
                    {s}
                  </th>
                ))}
                <th className="py-1 pl-2 text-right font-medium">Rows</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.row} className="border-t border-line">
                  <td className="py-1 pr-3 text-ink-2">{r.row}</td>
                  {r.shares.map((s, i) => (
                    <td key={i} className="px-2 py-1 text-right">
                      {fmtPct((s ?? 0) * 100, 0)}
                    </td>
                  ))}
                  <td className="py-1 pl-2 text-right text-ink-3">{fmtInt(r.n)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </figure>
  );
}

// --------------------------------------------------------------------------- //
/** Average y across bands of x: 2px line, ≥8px ringed markers, crosshair + tooltip on hover. */
export function BinnedLine({ chart }: { chart: BinnedLineChart }) {
  const [hover, setHover] = useState<number | null>(null);
  const pts = chart.points;
  if (pts.length < 2) return null;
  const xs = makeScale(pts.map((p) => p.x), 0.04);
  const ys = makeScale(pts.map((p) => p.y), 0.12);
  const coords = pts.map((p) => ({ left: xs.pos(p.x), top: 100 - ys.pos(p.y) }));
  const band = (p: (typeof pts)[number]) =>
    p.x_min === p.x_max ? fmtNum(p.x) : `${fmtNum(p.x_min)} – ${fmtNum(p.x_max)}`;

  const onMove = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const fx = ((e.clientX - rect.left) / rect.width) * 100;
    let best = 0;
    coords.forEach((c, i) => {
      if (Math.abs(c.left - fx) < Math.abs(coords[best].left - fx)) best = i;
    });
    setHover(best);
  };

  return (
    <figure aria-label={`Average ${chart.y_column} by ${chart.x_column}`}>
      <div className="grid grid-cols-[2.75rem_1fr] gap-2">
        <div className="flex h-40 flex-col justify-between text-right text-[11px] text-ink-3 tabular">
          <span>{fmtNum(ys.max)}</span>
          <span>{fmtNum(ys.min)}</span>
        </div>
        <div className="relative h-40 border-b border-l border-line" onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
          <svg className="absolute inset-0 h-full w-full overflow-visible" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
            <polyline
              points={coords.map((c) => `${c.left},${c.top}`).join(" ")}
              fill="none"
              stroke="var(--accent)"
              strokeWidth={2}
              strokeLinejoin="round"
              strokeLinecap="round"
              vectorEffect="non-scaling-stroke"
            />
          </svg>
          {hover !== null && (
            <span className="absolute top-0 bottom-0 w-px bg-ink-3" style={{ left: `${coords[hover].left}%` }} />
          )}
          {coords.map((c, i) => (
            <span
              key={i}
              className="absolute h-2 w-2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-accent ring-2 ring-surface"
              style={{ left: `${c.left}%`, top: `${c.top}%` }}
            />
          ))}
          {hover !== null && (
            <div
              role="tooltip"
              className="pointer-events-none absolute -top-2 z-10 -translate-x-1/2 -translate-y-full rounded-md border border-line bg-surface px-2 py-1 text-xs whitespace-nowrap shadow-md"
              style={{ left: `clamp(5rem, ${coords[hover].left}%, calc(100% - 5rem))` }}
            >
              <div className="text-ink-2">
                {chart.x_column} {band(pts[hover])}
              </div>
              <div>
                avg {chart.y_column} <b className="tabular">{fmtNum(pts[hover].y)}</b>{" "}
                <span className="text-ink-3">({fmtInt(pts[hover].n)} rows)</span>
              </div>
            </div>
          )}
        </div>
        <span />
        <div className="flex justify-between text-[11px] text-ink-3 tabular">
          <span>{fmtNum(pts[0].x_min)}</span>
          <span className="truncate px-2 text-ink-2">{chart.x_column} →</span>
          <span>{fmtNum(pts[pts.length - 1].x_max)}</span>
        </div>
      </div>
      <figcaption className="mt-1 text-xs text-ink-3">Average {chart.y_column} in each band of {chart.x_column}</figcaption>
    </figure>
  );
}
