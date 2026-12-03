import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { api } from "../../lib/api";
import { filterText, periodRange, setRange, toggleValue, useFilters } from "../../lib/filters";
import { fmtInt, fmtNum, fmtPct } from "../../lib/format";
import { usePrefs } from "../../lib/prefs";
import type { Dashboard, DashboardPanel } from "../../lib/types";
import { ChartView } from "../charts/RelationCharts";
import { IconX } from "../icons";
import { Badge, Button, Card, cx, ErrorBox, Spinner } from "../ui";

/** A dashboard of the filtered rows: key numbers and one chart per important column. Click a bar to filter by it. */
export function ExploreTab({ id }: { id: string }) {
  const { mode } = usePrefs();
  const { filters, setFilters } = useFilters();
  const dash = useQuery({
    queryKey: ["explore", id, filters],
    queryFn: () => api.explore(id, filters),
    placeholderData: keepPreviousData,
  });
  const d = dash.data;

  return (
    <div className="space-y-5">
      {/* what is being shown */}
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="mr-1 text-lg font-semibold">Explore</h2>
        {d && (
          <span className="text-sm text-ink-2 tabular">
            {d.n === d.total ? `All ${fmtInt(d.total)} rows` : `${fmtInt(d.n)} of ${fmtInt(d.total)} rows (${fmtPct((d.n / d.total) * 100, 0)})`}
          </span>
        )}
        {dash.isFetching && <Spinner size={14} />}
        <div className="flex flex-wrap gap-1.5 sm:ml-auto">
          {filters.map((f) => (
            <span key={f.column} className="inline-flex items-center gap-1 rounded-full bg-accent-soft py-0.5 pr-1 pl-2.5 text-xs">
              {filterText(f)}
              <button
                type="button"
                onClick={() => setFilters(filters.filter((x) => x.column !== f.column))}
                className="rounded-full p-0.5 text-ink-3 hover:bg-surface hover:text-ink"
                aria-label={`Remove filter ${filterText(f)}`}
              >
                <IconX size={12} />
              </button>
            </span>
          ))}
        </div>
      </div>
      {mode !== "analyst" && (
        <p className="-mt-3 text-sm text-ink-2">
          {filters.length
            ? "Every number and chart below uses only the filtered rows. The small grey figures are for the whole file, for comparison."
            : "Add filters on the left, or click any bar below to filter by it — every chart updates together."}
        </p>
      )}

      {dash.isError && <ErrorBox title="Couldn't build the dashboard" message={(dash.error as Error).message} />}
      {!d && dash.isLoading && (
        <Card className="flex items-center gap-2 p-5 text-sm text-ink-2">
          <Spinner size={14} /> Building the dashboard…
        </Card>
      )}

      {d && d.n === 0 && (
        <Card className="p-6 text-sm">
          No rows match these filters.{" "}
          <Button variant="secondary" className="ml-2" onClick={() => setFilters([])}>
            Clear filters
          </Button>
        </Card>
      )}

      {d && d.n > 0 && (
        <div className={cx("space-y-5 transition-opacity", dash.isFetching && "opacity-60")}>
          <Kpis d={d} filtered={filters.length > 0} />
          <div className="grid gap-4 md:grid-cols-2">
            {d.panels.map((p) => (
              <Panel key={p.column} p={p} />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function fmtKpi(v: number | null, unit: Dashboard["kpis"][number]["unit"]) {
  if (v === null) return "—";
  if (unit === "%") return fmtPct(v, 1);
  if (unit === "rows") return fmtInt(v);
  return fmtNum(v);
}

function Kpis({ d, filtered }: { d: Dashboard; filtered: boolean }) {
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {d.kpis.map((k) => {
        const diff = k.value !== null && k.overall !== null && k.unit !== "rows" ? k.value - k.overall : null;
        return (
          <Card key={k.label} className="min-w-0 px-4 py-3">
            <div className="truncate text-sm text-ink-3" title={k.label}>
              {k.label}
            </div>
            <div className="mt-0.5 text-2xl font-semibold tabular">{fmtKpi(k.value, k.unit)}</div>
            {filtered && (
              <div className="text-xs text-ink-3 tabular">
                {k.unit === "rows"
                  ? `of ${fmtInt(k.overall ?? 0)}`
                  : `whole file ${fmtKpi(k.overall, k.unit)}` +
                    (diff !== null && Math.abs(diff) > 1e-9
                      ? ` · ${diff > 0 ? "▲" : "▼"} ${k.unit === "%" ? `${fmtNum(Math.abs(diff), 1)} pts` : fmtNum(Math.abs(diff))}`
                      : "")}
              </div>
            )}
          </Card>
        );
      })}
    </div>
  );
}

function Panel({ p }: { p: DashboardPanel }) {
  const { filters, setFilters } = useFilters();
  const chart = p.chart;
  const current = filters.find((f) => f.column === p.column);

  let body = null;
  if (chart?.type === "class_balance") {
    const selected = current?.values ?? [];
    body = (
      <ClickBars
        column={p.column}
        items={chart.classes.map((c) => ({ label: c.value, count: c.count, pct: c.pct }))}
        selected={selected}
        onPick={(v) => setFilters(toggleValue(filters, p.column, v))}
      />
    );
  } else if (chart?.type === "value_bars") {
    // a timeline: clicking a period filters to its dates
    const total = chart.items.reduce((s, i) => s + i.value, 0) || 1;
    const sel = current && current.min && current.max ? `${current.min}|${current.max}` : null;
    body = (
      <ClickBars
        column={p.column}
        label={chart.label}
        items={chart.items.map((i) => ({ label: i.label, count: i.value, pct: (i.value / total) * 100 }))}
        selected={chart.items.filter((i) => periodRange(i.label)?.join("|") === sel).map((i) => i.label)}
        onPick={(label) => {
          const r = periodRange(label);
          if (!r) return;
          setFilters(sel === r.join("|") ? filters.filter((f) => f.column !== p.column) : setRange(filters, p.column, r[0], r[1]));
        }}
      />
    );
  } else if (chart) {
    body = <ChartView chart={chart} />;
  }

  return (
    <Card className={cx("min-w-0 p-5", p.is_target && "md:col-span-2")}>
      <div className="mb-3 flex flex-wrap items-baseline gap-x-2 gap-y-1">
        <h3 className="font-semibold">{p.column}</h3>
        {p.is_target && <Badge tone="accent">Outcome</Badge>}
        {current && <Badge>filtered</Badge>}
        <span className="ml-auto text-xs text-ink-3 tabular">{p.summary}</span>
      </div>
      {body}
      {!!p.more && <div className="mt-1.5 text-xs text-ink-3">+ {fmtInt(p.more)} more — use the filter panel to pick them</div>}
    </Card>
  );
}

/** Horizontal bars you can click to filter by that label (Superset-style cross-filtering). */
function ClickBars({
  column,
  label,
  items,
  selected,
  onPick,
}: {
  column: string;
  label?: string;
  items: { label: string; count: number; pct: number }[];
  selected: string[];
  onPick: (label: string) => void;
}) {
  const max = Math.max(...items.map((i) => i.count), 1);
  const any = selected.length > 0;
  return (
    <figure aria-label={label ?? `${column} counts`}>
      {label && <figcaption className="mb-1.5 text-xs text-ink-3">{label}</figcaption>}
      <ul className="space-y-0.5">
        {items.map((i) => {
          const on = selected.includes(i.label);
          return (
            <li key={i.label}>
              <button
                type="button"
                onClick={() => onPick(i.label)}
                aria-pressed={on}
                title={`${on ? "Remove filter" : "Filter to"} ${column} = ${i.label}`}
                className="grid w-full grid-cols-[minmax(0,8rem)_1fr] items-center gap-2 rounded px-1 py-0.5 text-left text-xs hover:bg-surface-2"
              >
                <span className={cx("truncate", on ? "font-semibold text-ink" : "text-ink-2")}>{i.label}</span>
                <span className="flex min-w-0 items-center gap-1.5">
                  <span
                    className={cx("h-2.5 shrink-0 rounded-r", !any || on ? "bg-accent" : "bg-accent-track")}
                    style={{ width: `calc((100% - 5.5rem) * ${i.count / max})`, minWidth: 2 }}
                  />
                  <span className="shrink-0 tabular text-ink">
                    {fmtInt(i.count)} <span className="text-ink-3">· {fmtPct(i.pct, 0)}</span>
                  </span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </figure>
  );
}
