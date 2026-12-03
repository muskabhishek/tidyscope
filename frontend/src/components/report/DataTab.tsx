import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../../lib/api";
import { filterText, useFilters } from "../../lib/filters";
import { fmtInt, fmtNum } from "../../lib/format";
import { usePrefs } from "../../lib/prefs";
import type { Analysis } from "../../lib/types";
import { Button, Card, cx, ErrorBox, Segmented, Spinner } from "../ui";

const PAGE = 50;

export function DataTab({ id, analysis }: { id: string; analysis: Analysis }) {
  const { mode } = usePrefs();
  const [stage, setStage] = useState<"clean" | "raw">("clean");
  const [page, setPage] = useState(0);
  const { filters } = useFilters();
  const used = stage === "clean" ? filters : [];
  // new filters → back to the first page
  const filterKey = JSON.stringify(used);
  const [seenKey, setSeenKey] = useState(filterKey);
  if (seenKey !== filterKey) {
    setSeenKey(filterKey);
    setPage(0);
  }

  const rows = useQuery({
    queryKey: ["rows", id, stage, page, used],
    queryFn: () => api.rows(id, stage, page * PAGE, PAGE, used),
    placeholderData: keepPreviousData,
  });
  const total = rows.data?.total ?? (stage === "clean" ? analysis.profile.n_rows : analysis.meta.n_rows);
  const pages = Math.max(1, Math.ceil(total / PAGE));
  const ids = new Set(analysis.profile.identifier_columns);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Segmented<"clean" | "raw">
          label="Which version of the data"
          value={stage}
          onChange={(s) => {
            setStage(s);
            setPage(0);
          }}
          options={[
            { value: "clean", label: "Cleaned" },
            { value: "raw", label: "Original" },
          ]}
        />
        {mode === "learn" && (
          <p className="text-sm text-ink-2">Switch between Original and Cleaned to see exactly what changed.</p>
        )}
        {rows.isFetching && <Spinner />}
      </div>
      {filters.length > 0 && (
        <p className="text-sm text-ink-2">
          {stage === "clean"
            ? `${fmtInt(total)} rows match the filters: ${filters.map(filterText).join(" · ")}.`
            : "Filters apply to the cleaned data only — switch to Cleaned to see them."}
        </p>
      )}

      {rows.isError && <ErrorBox title="Couldn't load rows" message={(rows.error as Error).message} />}

      {rows.data && (
        <Card className="overflow-hidden">
          <div className="max-h-[65vh] overflow-auto">
            <table className="w-full border-collapse text-sm">
              <thead className="sticky top-0 z-10 bg-surface-2">
                <tr>
                  <th className="border-b border-line px-3 py-2 text-right text-xs font-medium text-ink-3">#</th>
                  {rows.data.columns.map((c) => (
                    <th key={c} className="border-b border-line px-3 py-2 text-left align-bottom font-medium whitespace-nowrap">
                      <div className={cx(ids.has(c) && "text-ink-3")}>{c}</div>
                      {mode !== "business" && <div className="text-xs font-normal text-ink-3">{rows.data!.dtypes[c]}</div>}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.data.rows.map((r, i) => (
                  <tr key={rows.data!.index[i]} className="hover:bg-surface-2/60">
                    <td className="border-b border-line px-3 py-1.5 text-right text-xs text-ink-3 tabular">
                      {fmtInt(rows.data!.offset + i + 1)}
                    </td>
                    {r.map((v, j) => (
                      <Cell key={j} value={v} />
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <div className="flex items-center justify-between gap-3 text-sm text-ink-3">
        <span className="tabular">
          Rows {fmtInt(Math.min(page * PAGE + 1, total))}–{fmtInt(Math.min((page + 1) * PAGE, total))} of {fmtInt(total)}
        </span>
        <div className="flex items-center gap-2">
          <Button disabled={page === 0} onClick={() => setPage(page - 1)}>
            Previous
          </Button>
          <span className="tabular">
            {page + 1} / {pages}
          </span>
          <Button disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>
            Next
          </Button>
        </div>
      </div>
    </div>
  );
}

function Cell({ value }: { value: unknown }) {
  if (value === null || value === undefined) {
    return (
      <td className="border-b border-line px-3 py-1.5">
        <span className="rounded bg-surface-2 px-1 text-xs text-ink-3 italic">missing</span>
      </td>
    );
  }
  const isNum = typeof value === "number";
  const text = isNum ? fmtNum(value, 4) : typeof value === "boolean" ? (value ? "true" : "false") : String(value);
  return (
    <td
      className={cx("max-w-xs truncate border-b border-line px-3 py-1.5 whitespace-nowrap", isNum && "text-right tabular")}
      title={text.length > 40 ? text : undefined}
    >
      {text === "" ? <span className="text-xs text-ink-3 italic">(blank)</span> : text}
    </td>
  );
}
