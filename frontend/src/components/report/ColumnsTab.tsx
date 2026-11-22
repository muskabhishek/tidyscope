import { useMemo, useState } from "react";

import { fmtInt, fmtNum, fmtPct, typeGroup, typeLabel, type TypeGroup } from "../../lib/format";
import { usePrefs } from "../../lib/prefs";
import type { Analysis, ColumnProfile, ColumnSchema, Mode } from "../../lib/types";
import { Histogram } from "../charts/Histogram";
import { TopValues } from "../charts/TopValues";
import { IconSearch } from "../icons";
import { Badge, Card, LevelIcon, Segmented } from "../ui";

type Filter = "all" | TypeGroup;

export function ColumnsTab({ analysis: a }: { analysis: Analysis }) {
  const { mode } = usePrefs();
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");

  const columns = Object.values(a.profile.columns);
  const counts = useMemo(() => {
    const c: Record<Filter, number> = { all: columns.length, numeric: 0, categorical: 0, other: 0 };
    for (const col of columns) c[typeGroup(col.semantic_type, col.role)]++;
    return c;
  }, [columns]);

  const visible = columns.filter(
    (c) =>
      (filter === "all" || typeGroup(c.semantic_type, c.role) === filter) &&
      c.name.toLowerCase().includes(query.trim().toLowerCase()),
  );

  return (
    <div className="space-y-4">
      {mode === "learn" && (
        <p className="text-sm text-ink-2">
          Each card shows how a column's values are spread out, plus the evidence we used to decide what kind of column it is.
          Hover over a histogram bar to see its exact count.
        </p>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <div className="max-w-full overflow-x-auto">
        <Segmented<Filter>
          label="Filter columns by type"
          value={filter}
          onChange={setFilter}
          options={(["all", "numeric", "categorical", "other"] as Filter[]).map((f) => ({
            value: f,
            label: (
              <>
                {f[0].toUpperCase() + f.slice(1)} <span className="text-ink-3 tabular">{counts[f]}</span>
              </>
            ),
          }))}
        />
        </div>
        <label className="relative w-full min-w-0 sm:w-auto sm:max-w-xs sm:flex-1">
          <span className="sr-only">Search columns</span>
          <IconSearch className="pointer-events-none absolute top-1/2 left-2.5 -translate-y-1/2 text-ink-3" size={15} />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search columns"
            className="w-full rounded-lg border border-line bg-surface py-1.5 pr-3 pl-8 text-sm outline-none placeholder:text-ink-3 focus:border-accent"
          />
        </label>
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {visible.map((c) => (
          <ColumnCard key={c.name} col={c} schema={a.schema[c.name]} mode={mode} />
        ))}
      </div>
      {!visible.length && <p className="py-8 text-center text-sm text-ink-3">No columns match.</p>}
    </div>
  );
}

function ColumnCard({ col, schema, mode }: { col: ColumnProfile; schema?: ColumnSchema; mode: Mode }) {
  const isId = col.role === "identifier";
  const numeric = col.histogram && !isId;
  const integer = col.dtype.toLowerCase().startsWith("int");

  return (
    <Card className="flex min-w-0 flex-col p-4">
      <div className="flex items-start justify-between gap-2">
        <h3 className="min-w-0 font-semibold break-words">{col.name}</h3>
        <Badge tone={isId ? "neutral" : "accent"}>{typeLabel(isId ? "identifier" : col.semantic_type)}</Badge>
      </div>
      <div className="mt-1 text-xs text-ink-3 tabular">
        {fmtInt(col.count)} values · {fmtInt(col.unique)} unique ·{" "}
        {col.missing ? (
          <span className="text-ink-2">
            {fmtInt(col.missing)} missing ({fmtPct(col.missing_pct)})
          </span>
        ) : (
          "none missing"
        )}
        {mode === "analyst" && <> · {col.dtype}</>}
      </div>

      <div className="mt-3 flex-1">
        {isId ? (
          <p className="text-sm text-ink-2">
            {mode === "business"
              ? "A reference number for each record — not used in the analysis."
              : "Identifier — every value is unique, so it carries no pattern. Excluded from statistics and modelling."}
          </p>
        ) : numeric ? (
          <>
            <Histogram counts={col.histogram!.counts} edges={col.histogram!.edges} label={col.name} integer={integer} />
            <NumericStats col={col} mode={mode} />
          </>
        ) : col.top_values ? (
          <TopValues values={col.top_values} totalUnique={col.unique} />
        ) : col.range_days != null ? (
          <p className="text-sm text-ink-2">
            From <b className="text-ink">{String(col.min).slice(0, 10)}</b> to <b className="text-ink">{String(col.max).slice(0, 10)}</b>{" "}
            ({fmtInt(col.range_days)} days)
          </p>
        ) : col.avg_length != null ? (
          <p className="text-sm text-ink-2">Free text, about {fmtInt(col.avg_length)} characters per entry.</p>
        ) : null}
      </div>

      {col.warnings.length > 0 && (
        <ul className="mt-3 space-y-1.5">
          {col.warnings.map((w) => (
            <li key={w.code} className="flex gap-2 text-sm text-ink-2">
              <span className="mt-0.5">
                <LevelIcon level={w.level} size={14} />
              </span>
              {w.message}
            </li>
          ))}
        </ul>
      )}

      {schema && mode !== "business" && schema.evidence.length > 0 && (
        <details className="group mt-3 border-t border-line pt-2" open={mode === "learn"}>
          <summary className="cursor-pointer text-xs font-medium text-ink-3 select-none hover:text-ink">
            Why we think it's “{typeLabel(schema.semantic_type)}”
          </summary>
          <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-ink-2">
            {schema.evidence.map((e) => (
              <li key={e}>{e}</li>
            ))}
          </ul>
        </details>
      )}
    </Card>
  );
}

function NumericStats({ col, mode }: { col: ColumnProfile; mode: Mode }) {
  const items: [string, string][] =
    mode === "business"
      ? [
          ["Typical", fmtNum(col.median)],
          ["Average", fmtNum(col.mean)],
          ["Lowest", fmtNum(col.min)],
          ["Highest", fmtNum(col.max)],
        ]
      : [
          ["Mean", fmtNum(col.mean)],
          ["Median", fmtNum(col.median)],
          ["Std dev", fmtNum(col.std)],
          ["Min – max", `${fmtNum(col.min)} – ${fmtNum(col.max)}`],
          ...(mode === "analyst"
            ? ([
                ["IQR", `${fmtNum(col.p25)} – ${fmtNum(col.p75)}`],
                ["Skew", fmtNum(col.skew)],
              ] as [string, string][])
            : []),
          ["Outliers", fmtInt(col.outliers_iqr ?? 0)],
        ];
  return (
    <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-1 text-sm">
      {items.map(([k, v]) => (
        <div key={k} className="flex justify-between gap-2">
          <dt className="text-ink-3">{k}</dt>
          <dd className="font-medium tabular">{v}</dd>
        </div>
      ))}
    </dl>
  );
}
