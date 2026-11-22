import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../../lib/api";
import { usePrefs } from "../../lib/prefs";
import type { Analysis } from "../../lib/types";
import { MEASURE_LABEL, pValueText } from "../../lib/viz";
import { Heatmap } from "../charts/Heatmap";
import { ChartView, StrengthBars } from "../charts/RelationCharts";
import { Badge, Card, ErrorBox, SectionTitle, Spinner } from "../ui";

export function RelationshipsTab({ id, analysis }: { id: string; analysis: Analysis }) {
  const { mode } = usePrefs();
  const assoc = analysis.eda.associations;
  const t = analysis.eda.target.analysis;
  const strongest = assoc.pairs[0];
  const [pair, setPair] = useState<[string, string] | null>(
    t?.drivers[0] ? [t.drivers[0].column, t.column] : strongest ? [strongest.a, strongest.b] : null,
  );

  if (assoc.columns.length < 2) {
    return <Card className="p-5 text-sm text-ink-2">At least two analysable columns are needed to look for relationships.</Card>;
  }

  return (
    <div className="space-y-6">
      {mode !== "analyst" && (
        <p className="max-w-3xl text-sm text-ink-2">
          {mode === "learn"
            ? "Every pair of columns gets a strength score from 0 (unrelated) to 1 (perfectly linked). The measure depends on the column types: correlation for two numbers, Cramér's V for two categories, and the correlation ratio η for a number against a category. Click any cell to see what the relationship looks like."
            : "The further a square is along the colour key (below the map), the more closely those two fields are linked. Click one to see the details."}
        </p>
      )}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,26rem)]">
        <Card className="min-w-0 p-5">
          <SectionTitle hint={assoc.truncated ? `First ${assoc.columns.length} columns` : undefined}>Relationship map</SectionTitle>
          <Heatmap assoc={assoc} selected={pair} onSelect={(a, b) => setPair([a, b])} />
        </Card>

        {t && (
          <Card className="min-w-0 p-5">
            <SectionTitle>What relates to {t.column}</SectionTitle>
            <StrengthBars
              chart={{
                type: "strength_bars",
                target: t.column,
                bars: t.drivers.map((d) => ({ column: d.column, value: d.value, measure: d.measure, strength: d.strength })),
              }}
              selected={pair && pair[1] === t.column ? pair[0] : undefined}
              onSelect={(c) => setPair([c, t.column])}
            />
          </Card>
        )}
      </div>

      {pair && <PairDetail id={id} a={pair[0]} b={pair[1]} />}
    </div>
  );
}

function PairDetail({ id, a, b }: { id: string; a: string; b: string }) {
  const { mode } = usePrefs();
  const q = useQuery({ queryKey: ["relationship", id, a, b], queryFn: () => api.relationship(id, a, b) });

  return (
    <Card className="p-5">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Badge>{a}</Badge>
        <span className="text-ink-3">×</span>
        <Badge>{b}</Badge>
        {q.isFetching && <Spinner size={14} />}
      </div>
      {q.isError && <ErrorBox title="Couldn't load this relationship" message={(q.error as Error).message} />}
      {q.data && (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,22rem)_minmax(0,1fr)]">
          <div>
            {q.data.title && <h3 className="font-semibold text-pretty">{q.data.title[mode]}</h3>}
            {q.data.body && <p className="mt-1.5 text-sm leading-relaxed text-ink-2">{q.data.body[mode]}</p>}
            {q.data.stat?.measure && q.data.stat.value != null && mode !== "business" && (
              <p className="mt-3 text-xs text-ink-3 tabular">
                {MEASURE_LABEL[q.data.stat.measure]} {q.data.stat.value.toFixed(2)} · {q.data.stat.strength} ·{" "}
                {pValueText(q.data.stat.p_value)} · n = {q.data.stat.n}
              </p>
            )}
          </div>
          <div className="min-w-0">{q.data.chart && <ChartView chart={q.data.chart} />}</div>
        </div>
      )}
    </Card>
  );
}
