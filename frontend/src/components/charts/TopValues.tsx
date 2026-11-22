import { fmtInt, fmtPct } from "../../lib/format";
import type { TopValue } from "../../lib/types";

interface Props {
  values: TopValue[];
  totalUnique: number;
  limit?: number;
}

/** Horizontal bars for the most frequent labels; value at the bar tip. */
export function TopValues({ values, totalUnique, limit = 6 }: Props) {
  const shown = values.slice(0, limit);
  const max = Math.max(...shown.map((v) => v.count), 1);
  const hidden = totalUnique - shown.length;

  return (
    <div className="space-y-1.5">
      <ul className="space-y-1.5">
        {shown.map((v) => (
          <li
            key={v.value}
            className="grid grid-cols-[minmax(0,7.5rem)_1fr] items-center gap-2 text-xs"
            title={`${v.value}: ${fmtInt(v.count)} rows (${fmtPct(v.pct)})`}
          >
            <span className="truncate text-ink-2">{v.value}</span>
            <span className="flex min-w-0 items-center gap-1.5">
              <span
                className="h-2.5 shrink-0 rounded-r bg-accent"
                style={{ width: `calc((100% - 5.5rem) * ${v.count / max})`, minWidth: 2 }}
              />
              <span className="shrink-0 tabular text-ink">
                {fmtInt(v.count)} <span className="text-ink-3">· {fmtPct(v.pct, 0)}</span>
              </span>
            </span>
          </li>
        ))}
      </ul>
      {hidden > 0 && <div className="text-xs text-ink-3">+ {fmtInt(hidden)} more label{hidden === 1 ? "" : "s"}</div>}
    </div>
  );
}
