import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";

import { api } from "../../lib/api";
import { activeFilters, isActive, useFilters } from "../../lib/filters";
import { fmtInt, fmtNum } from "../../lib/format";
import type { Filter, FilterOption } from "../../lib/types";
import { IconFilter, IconX } from "../icons";
import { Button, cx, Spinner } from "../ui";

/**
 * Superset-style filter bar: pick columns, set values or ranges, then Apply.
 * Edits are a draft until applied, so the dashboard doesn't recompute on every keystroke.
 */
export function FilterPanel({ id }: { id: string }) {
  const { filters, setFilters } = useFilters();
  const options = useQuery({ queryKey: ["filter-options", id], queryFn: () => api.filterOptions(id), staleTime: Infinity });
  const [draft, setDraft] = useState<Filter[]>(filters);
  // a cross-filter click (or Clear) elsewhere changes the applied filters: show them here too
  useEffect(() => setDraft(filters), [filters]);

  const byColumn = useMemo(() => new Map((options.data ?? []).map((o) => [o.column, o])), [options.data]);
  const dirty = JSON.stringify(activeFilters(draft)) !== JSON.stringify(activeFilters(filters));
  const nActive = activeFilters(filters).length;
  const unused = (options.data ?? []).filter((o) => !draft.some((f) => f.column === o.column));

  const update = (column: string, next: Filter | null) =>
    setDraft((d) => (next ? d.map((f) => (f.column === column ? next : f)) : d.filter((f) => f.column !== column)));
  const add = (column: string) => {
    const o = byColumn.get(column);
    if (!o) return;
    setDraft((d) => [...d, o.kind === "values" || o.values ? { column, values: [] } : { column, min: null, max: null }]);
  };

  return (
    <section aria-label="Filters" className="rounded-xl border border-line bg-surface p-3">
      <div className="mb-2 flex items-center gap-2">
        <IconFilter size={15} className="text-ink-3" />
        <h2 className="flex-1 text-sm font-semibold">Filters</h2>
        {nActive > 0 && <span className="rounded-full bg-accent-soft px-1.5 text-xs text-ink tabular">{nActive}</span>}
      </div>
      <p className="mb-2 text-[11px] leading-snug text-ink-3">Apply to Explore, Ask and the data preview.</p>

      {options.isLoading && <Spinner size={14} />}
      <div className="space-y-2">
        {draft.map((f) => {
          const o = byColumn.get(f.column);
          return o ? <FilterEditor key={f.column} option={o} filter={f} onChange={(n) => update(f.column, n)} /> : null;
        })}
      </div>

      {unused.length > 0 && (
        <label className="mt-2 block">
          <span className="sr-only">Add a filter</span>
          <select
            value=""
            onChange={(e) => add(e.target.value)}
            className="w-full rounded-lg border border-dashed border-line bg-surface px-2 py-1.5 text-xs text-ink-2 hover:border-accent"
          >
            <option value="">+ Add filter…</option>
            {unused.map((o) => (
              <option key={o.column} value={o.column}>
                {o.column}
              </option>
            ))}
          </select>
        </label>
      )}

      {(draft.length > 0 || nActive > 0) && (
        <div className="mt-3 flex gap-2">
          <Button variant="primary" className="flex-1 justify-center" disabled={!dirty} onClick={() => setFilters(activeFilters(draft))}>
            Apply
          </Button>
          <Button
            variant="ghost"
            onClick={() => {
              setDraft([]);
              setFilters([]);
            }}
          >
            Clear
          </Button>
        </div>
      )}
    </section>
  );
}

function FilterEditor({ option: o, filter: f, onChange }: { option: FilterOption; filter: Filter; onChange: (f: Filter | null) => void }) {
  return (
    <div className={cx("rounded-lg border p-2", isActive(f) ? "border-accent/50 bg-accent-soft/40" : "border-line")}>
      <div className="mb-1.5 flex items-center gap-1">
        <span className="min-w-0 flex-1 truncate text-xs font-semibold" title={o.column}>
          {o.column}
        </span>
        <button
          type="button"
          onClick={() => onChange(null)}
          className="rounded p-0.5 text-ink-3 hover:bg-surface-2 hover:text-ink"
          aria-label={`Remove the ${o.column} filter`}
        >
          <IconX size={13} />
        </button>
      </div>
      {f.values !== undefined && o.values ? (
        <ValuePicker option={o} selected={f.values} onChange={(values) => onChange({ column: o.column, values })} />
      ) : (
        <RangePicker option={o} filter={f} onChange={onChange} />
      )}
    </div>
  );
}

function ValuePicker({ option: o, selected, onChange }: { option: FilterOption; selected: string[]; onChange: (v: string[]) => void }) {
  const [search, setSearch] = useState("");
  const all = o.values ?? [];
  const shown = all.filter((v) => v.value.toLowerCase().includes(search.toLowerCase())).slice(0, 50);
  const toggle = (v: string) => onChange(selected.includes(v) ? selected.filter((s) => s !== v) : [...selected, v]);
  return (
    <div>
      {all.length > 8 && (
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder={`Search ${all.length} values`}
          aria-label={`Search values of ${o.column}`}
          className="mb-1 w-full rounded border border-line bg-surface px-1.5 py-1 text-xs outline-none focus:border-accent"
        />
      )}
      <ul className="max-h-44 space-y-0.5 overflow-y-auto">
        {shown.map((v) => (
          <li key={v.value}>
            <label className="flex cursor-pointer items-center gap-1.5 rounded px-1 py-0.5 text-xs hover:bg-surface-2">
              <input type="checkbox" checked={selected.includes(v.value)} onChange={() => toggle(v.value)} className="accent-[var(--accent)]" />
              <span className="min-w-0 flex-1 truncate" title={v.value}>
                {v.value}
              </span>
              <span className="text-ink-3 tabular">{fmtInt(v.count)}</span>
            </label>
          </li>
        ))}
      </ul>
    </div>
  );
}

function RangePicker({ option: o, filter: f, onChange }: { option: FilterOption; filter: Filter; onChange: (f: Filter) => void }) {
  const dates = o.kind === "dates";
  const set = (key: "min" | "max", raw: string) => {
    const v = raw === "" ? null : dates ? raw : Number(raw);
    onChange({ column: o.column, min: f.min ?? null, max: f.max ?? null, [key]: v });
  };
  const input = (key: "min" | "max") => (
    <input
      type={dates ? "date" : "number"}
      value={f[key] ?? ""}
      min={dates ? String(o.min) : undefined}
      max={dates ? String(o.max) : undefined}
      step={dates ? undefined : o.integer ? 1 : "any"}
      onChange={(e) => set(key, e.target.value)}
      placeholder={key === "min" ? `from ${fmtNum(o.min as number)}` : `to ${fmtNum(o.max as number)}`}
      aria-label={`${o.column} ${key === "min" ? "from" : "to"}`}
      className="w-full min-w-0 rounded border border-line bg-surface px-1.5 py-1 text-xs tabular outline-none focus:border-accent"
    />
  );
  return (
    <div>
      <div className={cx("grid gap-1", dates ? "grid-cols-1" : "grid-cols-2")}>
        {input("min")}
        {input("max")}
      </div>
      <div className="mt-1 text-[11px] text-ink-3 tabular">
        {dates ? `${o.min} to ${o.max}` : `${fmtNum(o.min as number)} to ${fmtNum(o.max as number)}`}
      </div>
    </div>
  );
}
