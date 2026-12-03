import { fmtNum } from "../../lib/format";
import { usePrefs } from "../../lib/prefs";
import type { Analysis, Insight, Mode } from "../../lib/types";
import { INSIGHT_KIND_LABEL, MEASURE_LABEL, pValueText } from "../../lib/viz";
import { ChartView } from "../charts/RelationCharts";
import { TopValues } from "../charts/TopValues";
import { Badge, Card, LevelIcon, SectionTitle } from "../ui";
import { RelationshipsTab } from "./RelationshipsTab";
import { TargetPicker } from "./TargetPicker";

export function InsightsTab({ id, analysis }: { id: string; analysis: Analysis }) {
  const { mode } = usePrefs();
  const eda = analysis.eda;
  const t = eda.target.analysis;

  return (
    <div className="space-y-6">
      <TargetPicker id={id} analysis={analysis} />
      <Caveats caveats={eda.caveats} />

      {t && (
        <Card className="p-5">
          <SectionTitle hint={`${t.n.toLocaleString()} rows with a value`}>
            {t.problem_type === "classification" ? `How ${t.column} is split` : `${t.column} at a glance`}
          </SectionTitle>
          {t.classes ? (
            <TopValues values={t.classes} totalUnique={t.classes.length} limit={8} />
          ) : (
            t.summary && (
              <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-5">
                {(["mean", "median", "std", "min", "max"] as const).map((k) => (
                  <div key={k}>
                    <dt className="text-ink-3">{{ mean: "Average", median: "Median", std: "Spread (std)", min: "Lowest", max: "Highest" }[k]}</dt>
                    <dd className="text-lg font-semibold tabular">{fmtNum(t.summary![k])}</dd>
                  </div>
                ))}
              </dl>
            )
          )}
        </Card>
      )}

      <section>
        <SectionTitle hint={`${eda.insights.length} found, most important first`}>
          {mode === "business" ? "What the data says" : "Insights"}
        </SectionTitle>
        {mode === "learn" && (
          <p className="mb-3 text-sm text-ink-2">
            Each insight comes from a statistical test run on the cleaned data, ranked by how strong the effect is. They
            describe patterns — not proof that one thing causes another.
          </p>
        )}
        {eda.insights.length === 0 ? (
          <Card className="p-5 text-sm text-ink-2">No strong patterns stood out in this data.</Card>
        ) : (
          <div className="grid gap-4 lg:grid-cols-2">
            {eda.insights.map((ins) => (
              <InsightCard key={ins.id} insight={ins} mode={mode} />
            ))}
          </div>
        )}
      </section>

      <section>
        <SectionTitle>How the columns relate</SectionTitle>
        <RelationshipsTab id={id} analysis={analysis} />
      </section>
    </div>
  );
}

export function Caveats({ caveats }: { caveats: string[] }) {
  if (!caveats.length) return null;
  return (
    <Card className="p-4">
      <ul className="space-y-2">
        {caveats.map((c) => (
          <li key={c} className="flex gap-2.5 text-sm">
            <span className="mt-0.5">
              <LevelIcon level="warning" />
            </span>
            <span>
              <span className="mr-1.5 text-xs font-semibold tracking-wide text-ink-2 uppercase">Caveat</span>
              {c}
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

export function InsightCard({ insight, mode, compact = false }: { insight: Insight; mode: Mode; compact?: boolean }) {
  const s = insight.stat;
  return (
    <Card className="flex min-w-0 flex-col p-5">
      <div className="mb-2 flex flex-wrap items-center gap-1.5">
        <Badge tone="accent">{INSIGHT_KIND_LABEL[insight.kind] ?? insight.kind}</Badge>
        {mode === "analyst" && <span className="text-xs text-ink-3 tabular">score {insight.score.toFixed(2)}</span>}
      </div>
      <h3 className="font-semibold text-pretty">{insight.title[mode]}</h3>
      <p className="mt-1.5 text-sm leading-relaxed text-ink-2">{insight.body[mode]}</p>
      {!compact && insight.chart && (
        <div className="mt-4">
          <ChartView chart={insight.chart} />
        </div>
      )}
      {mode !== "business" && s?.measure && s.value != null && (
        <div className="mt-3 border-t border-line pt-2 text-xs text-ink-3 tabular">
          {MEASURE_LABEL[s.measure]} {s.value.toFixed(2)} · {s.strength} · {pValueText(s.p_value)} · n = {s.n}
        </div>
      )}
    </Card>
  );
}
