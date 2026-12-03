import { createContext, useContext, useEffect, useState } from "react";

import { readSession, writeSession } from "./hooks";
import type { Filter } from "./types";

/** The applied dashboard filters of the open report (Explore, Ask and Data → Preview use them). */
export const FiltersContext = createContext<{ filters: Filter[]; setFilters: (f: Filter[]) => void }>({
  filters: [],
  setFilters: () => {},
});

export const useFilters = () => useContext(FiltersContext);

/** Filters kept per report for this browser tab, so they survive moving between sections and reloads. */
export function useSessionFilters(id: string) {
  const key = `filters:${id}`;
  const [filters, setFilters] = useState<Filter[]>(() => readSession<Filter[]>(key, []));
  useEffect(() => {
    writeSession(key, filters);
  }, [key, filters]);
  return [filters, setFilters] as const;
}

const blank = (v: unknown) => v === undefined || v === null || v === "";

/** Does this filter actually remove anything? (A freshly added, empty filter doesn't.) */
export function isActive(f: Filter): boolean {
  return f.values ? f.values.length > 0 : !blank(f.min) || !blank(f.max);
}

/** Only the filters worth sending to the server. */
export const activeFilters = (fs: Filter[]) => fs.filter(isActive);

export function filterText(f: Filter): string {
  if (f.values) {
    if (f.values.length <= 2) return `${f.column}: ${f.values.join(", ")}`;
    return `${f.column}: ${f.values[0]} +${f.values.length - 1}`;
  }
  if (!blank(f.min) && !blank(f.max)) return `${f.column}: ${f.min} – ${f.max}`;
  if (!blank(f.min)) return `${f.column} ≥ ${f.min}`;
  return `${f.column} ≤ ${f.max}`;
}

/** Cross-filter: clicking a label toggles it in that column's filter. */
export function toggleValue(fs: Filter[], column: string, value: string): Filter[] {
  const cur = fs.find((f) => f.column === column && f.values);
  const others = fs.filter((f) => f.column !== column);
  if (!cur) return [...others, { column, values: [value] }];
  const values = cur.values!.includes(value) ? cur.values!.filter((v) => v !== value) : [...cur.values!, value];
  return values.length ? fs.map((f) => (f.column === column ? { column, values } : f)) : others;
}

export function setRange(fs: Filter[], column: string, min: number | string | null, max: number | string | null): Filter[] {
  const others = fs.filter((f) => f.column !== column);
  return [...others, { column, min, max }];
}

/** "2025", "2025-03" or "2025-03-14" (a bar on the timeline) → the dates it covers. */
export function periodRange(label: string): [string, string] | null {
  const pad = (n: number) => String(n).padStart(2, "0");
  let m = label.match(/^(\d{4})$/);
  if (m) return [`${m[1]}-01-01`, `${m[1]}-12-31`];
  m = label.match(/^(\d{4})-(\d{2})$/);
  if (m) {
    const last = new Date(Number(m[1]), Number(m[2]), 0).getDate();
    return [`${m[1]}-${m[2]}-01`, `${m[1]}-${m[2]}-${pad(last)}`];
  }
  m = label.match(/^(\d{4}-\d{2}-\d{2})$/);
  return m ? [m[1], m[1]] : null;
}
