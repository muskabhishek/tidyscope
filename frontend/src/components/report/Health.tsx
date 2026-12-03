import { useState } from "react";

import { fmtBytes, fmtInt, scoreText } from "../../lib/format";
import { collectFindings, GRADE_WORDS } from "../../lib/summary";
import type { Analysis, Mode } from "../../lib/types";
import { Meter } from "../charts/Meter";
import { Badge, Button, Card, LevelIcon, LevelLabel, SectionTitle } from "../ui";

const DIMENSIONS: { key: keyof Analysis["quality"]["dimensions"]; label: string; learn: string; business: string }[] = [
  { key: "completeness", label: "Completeness", learn: "Share of cells that contain a value.", business: "How much of the form is filled in." },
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

export function QualityCard({ analysis: a, mode }: { analysis: Analysis; mode: Mode }) {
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

export function Findings({ analysis }: { analysis: Analysis }) {
  const all = collectFindings(analysis);
  const [expanded, setExpanded] = useState(false);
  const shown = expanded ? all : all.slice(0, 5);
  if (!all.length) {
    return (
      <Card className="p-5">
        <SectionTitle>Things to know</SectionTitle>
        <p className="text-sm text-ink-2">No data issues stood out.</p>
      </Card>
    );
  }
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

export function FileDetails({ analysis: a }: { analysis: Analysis }) {
  return (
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
          {fmtBytes(a.meta.size_bytes)} on disk · {fmtBytes(a.profile.memory_bytes)} in memory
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
  );
}
