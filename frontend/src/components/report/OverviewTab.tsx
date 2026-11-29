import { useState } from "react";

import { fmtBytes, fmtCompact, fmtInt, fmtPct, scoreText, typeLabel } from "../../lib/format";
import { usePrefs } from "../../lib/prefs";
import { buildSummary, collectFindings, GRADE_WORDS, groupSteps } from "../../lib/summary";
import type { Analysis, Mode } from "../../lib/types";
import { Meter } from "../charts/Meter";
import { Badge, Button, Card, LevelIcon, LevelLabel, SectionTitle } from "../ui";
import { InsightCard } from "./InsightsTab";

const DIMENSIONS: { key: keyof Analysis["quality"]["dimensions"]; label: string; learn: string; business: string }[] = [
  {
    key: "completeness",
    label: "Completeness",
    learn: "Share of cells that contain a value.",
    business: "How much of the form is filled in.",
  },
  {
    key: "validity",
    label: "Validity",
    learn: "Share of values in the expected format — e.g. numbers that really are numbers.",
    business: "Entries that make sense for their field.",
  },
  {
    key: "consistency",
    label: "Consistency",
    learn: "The same thing written the same way (no “Male” vs “male ”, no stray spaces).",
    business: "The same answer always written the same way.",
  },
  {
    key: "uniqueness",
    label: "Uniqueness",
    learn: "Rows that are not a repeat of another row (ID columns ignored).",
    business: "Records that aren't copies of another record.",
  },
];

export function OverviewTab({ analysis: a, goTo }: { analysis: Analysis; goTo: (tab: string) => void }) {
  const { mode } = usePrefs();
  const p = a.profile;
  const { suggestions } = groupSteps(a.plan, a.log);

  return (
    <div className="space-y-6">
      <div className="grid gap-4 lg:grid-cols-[1fr_20rem]">
        <Card className="p-5">
          <SectionTitle>{mode === "business" ? "In short" : "Summary"}</SectionTitle>
          <ul className="space-y-2 text-[15px] leading-relaxed text-ink">
            {buildSummary(a, mode).map((s) => (
              <li key={s} className="flex gap-2">
                <span className="mt-2.5 h-1 w-1 shrink-0 rounded-full bg-ink-3" />
                <span>{s}</span>
              </li>
            ))}
          </ul>
          {suggestions.length > 0 && (
            <Button variant="primary" className="mt-4" onClick={() => goTo("cleaning")}>
              Review {suggestions.length} suggestion{suggestions.length === 1 ? "" : "s"}
            </Button>
          )}
        </Card>
        <QualityCard analysis={a} mode={mode} />
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Rows" value={fmtCompact(p.n_rows)} />
        <Stat label="Columns" value={fmtCompact(p.n_columns)} sub={p.identifier_columns.length ? `${p.identifier_columns.length} ID` : undefined} />
        <Stat label="Missing values" value={fmtCompact(p.missing_cells)} sub={fmtPct(p.missing_pct)} />
        <Stat
          label="Duplicate rows"
          value={fmtCompact(p.duplicate_rows_ignoring_ids)}
          sub={p.n_rows ? fmtPct((p.duplicate_rows_ignoring_ids / p.n_rows) * 100, 0) : undefined}
        />
      </div>

      {a.eda.insights.length > 0 && (
        <section>
          <SectionTitle
            hint={
              <Button variant="ghost" className="-mr-3" onClick={() => goTo("insights")}>
                All {a.eda.insights.length} insights →
              </Button>
            }
          >
            {mode === "business" ? "Top findings" : "Top insights"}
            {a.eda.target.column && (
              <span className="ml-2 text-sm font-normal text-ink-3">about {a.eda.target.column}</span>
            )}
          </SectionTitle>
          <div className="grid gap-4 md:grid-cols-3">
            {a.eda.insights.slice(0, 3).map((ins) => (
              <InsightCard key={ins.id} insight={ins} mode={mode} compact />
            ))}
          </div>
        </section>
      )}

      <Findings analysis={a} />

      <div className="grid gap-4 md:grid-cols-2">
        <Card className="p-5">
          <SectionTitle>Column types</SectionTitle>
          <div className="flex flex-wrap gap-2">
            {Object.entries(p.type_counts)
              .sort((x, y) => y[1] - x[1])
              .map(([t, n]) => (
                <Badge key={t}>
                  {typeLabel(t)} <span className="text-ink tabular">{n}</span>
                </Badge>
              ))}
          </div>
          {mode === "learn" && (
            <p className="mt-3 text-sm text-ink-2">
              Knowing each column's <em>kind</em> decides everything later: numbers get averages and histograms,
              categories get counts, IDs are left out because they carry no pattern.
            </p>
          )}
          <Button variant="ghost" className="mt-2 -ml-3" onClick={() => goTo("columns")}>
            Explore columns →
          </Button>
        </Card>

        {mode !== "business" && (
          <Card className="p-5">
            <SectionTitle>File details</SectionTitle>
            <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
              <dt className="text-ink-3">Format</dt>
              <dd>{a.meta.file_type === "excel" ? `Excel, sheet “${a.meta.sheet_name}”` : "Delimited text"}</dd>
              {a.meta.encoding && (
                <>
                  <dt className="text-ink-3">Encoding</dt>
                  <dd>{a.meta.encoding}</dd>
                </>
              )}
              {a.meta.delimiter && (
                <>
                  <dt className="text-ink-3">Delimiter</dt>
                  <dd>
                    <code className="rounded bg-surface-2 px-1">{a.meta.delimiter === "\t" ? "tab" : a.meta.delimiter}</code>
                  </dd>
                </>
              )}
              <dt className="text-ink-3">Size</dt>
              <dd>
                {fmtBytes(a.meta.size_bytes)} on disk · {fmtBytes(p.memory_bytes)} in memory
              </dd>
            </dl>
            {a.meta.notes.length > 0 && (
              <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-ink-2">
                {a.meta.notes.map((n) => (
                  <li key={n}>{n}</li>
                ))}
              </ul>
            )}
          </Card>
        )}
      </div>
    </div>
  );
}

function QualityCard({ analysis: a, mode }: { analysis: Analysis; mode: Mode }) {
  const q = a.quality;
  return (
    <Card className="p-5">
      <SectionTitle>Data quality</SectionTitle>
      <div className="flex items-baseline gap-2">
        <span className="text-4xl font-semibold tracking-tight tabular">{scoreText(q.score)}</span>
        <span className="text-ink-3">/ 100</span>
        <span className="ml-auto text-sm text-ink-2">
          Grade <span className="font-semibold text-ink">{q.grade}</span> · {GRADE_WORDS[q.grade]}
        </span>
      </div>
      <div className="mt-4 space-y-3">
        {DIMENSIONS.map((d) => (
          <Meter
            key={d.key}
            label={d.label}
            value={q.dimensions[d.key]}
            hint={mode === "learn" ? d.learn : mode === "business" ? d.business : undefined}
          />
        ))}
      </div>
    </Card>
  );
}

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <Card className="px-4 py-3">
      <div className="text-sm text-ink-3">{label}</div>
      <div className="mt-0.5 flex items-baseline gap-2">
        <span className="text-2xl font-semibold tabular">{value}</span>
        {sub && <span className="text-sm text-ink-3 tabular">{sub}</span>}
      </div>
    </Card>
  );
}

function Findings({ analysis }: { analysis: Analysis }) {
  const all = collectFindings(analysis);
  const [expanded, setExpanded] = useState(false);
  const shown = expanded ? all : all.slice(0, 5);
  if (!all.length) return null;

  return (
    <Card className="p-5">
      <SectionTitle hint={`${fmtInt(all.length)} found`}>Things to know</SectionTitle>
      <ul className="divide-y divide-line">
        {shown.map((f, i) => (
          <li key={i} className="flex gap-3 py-2.5 first:pt-0 last:pb-0">
            <span className="mt-0.5">
              <LevelIcon level={f.level} />
            </span>
            <div className="min-w-0 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <LevelLabel level={f.level} />
                {f.column && <Badge>{f.column}</Badge>}
              </div>
              <p className="mt-0.5 text-ink">{f.message}</p>
            </div>
          </li>
        ))}
      </ul>
      {all.length > 5 && (
        <Button variant="ghost" className="mt-2 -ml-3" onClick={() => setExpanded(!expanded)}>
          {expanded ? "Show fewer" : `Show all ${all.length}`}
        </Button>
      )}
    </Card>
  );
}
