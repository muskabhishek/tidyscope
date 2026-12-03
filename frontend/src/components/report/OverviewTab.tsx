import { useQuery } from "@tanstack/react-query";

import { api } from "../../lib/api";
import { fmtCompact, scoreText } from "../../lib/format";
import { writeSession } from "../../lib/hooks";
import { usePrefs } from "../../lib/prefs";
import { GRADE_WORDS } from "../../lib/summary";
import type { Analysis, SuggestedQuestion } from "../../lib/types";
import { IconArrowRight, IconChat } from "../icons";
import { Badge, Button, Card, LevelIcon, SectionTitle, Spinner } from "../ui";
import { InsightCard } from "./InsightsTab";

const CATEGORY_LABEL: Record<SuggestedQuestion["category"], string> = {
  outcome: "About the outcome",
  compare: "Comparing groups",
  relationship: "How things relate",
  explore: "Exploring the data",
  quality: "Data quality",
};

/** Hand a question to the Ask section, which answers it on arrival. */
export function askQuestion(id: string, question: string, navigate: (path: string) => void) {
  writeSession(`chat-pending:${id}`, question);
  navigate(`/s/${id}/ask`);
}

export function OverviewTab({
  id,
  analysis: a,
  navigate,
}: {
  id: string;
  analysis: Analysis;
  navigate: (path: string) => void;
}) {
  const { mode } = usePrefs();
  const p = a.profile;
  const questions = useQuery({ queryKey: ["questions", id], queryFn: () => api.questions(id), staleTime: 5 * 60_000 });
  const pending = a.plan.filter((s) => !s.enabled).length;
  const critical = p.warnings.filter((w) => w.level === "critical");
  const target = a.eda.target.column;

  // group the verified questions under small headings, keeping their order
  const groups: [SuggestedQuestion["category"], SuggestedQuestion[]][] = [];
  for (const q of questions.data ?? []) {
    const g = groups.find(([c]) => c === q.category);
    if (g) g[1].push(q);
    else groups.push([q.category, [q]]);
  }

  return (
    <div className="space-y-6">
      {/* 1. What this data is about */}
      <Card className="p-6">
        <h2 className="text-lg font-semibold">What this data is about</h2>
        <p className="mt-2 max-w-4xl text-[15px] leading-relaxed text-ink">{a.about.about[mode]}</p>
        <div className="mt-3 flex flex-wrap gap-1.5">
          {a.about.themes
            .filter((t) => t.name !== "other details")
            .map((t) => (
              <Badge key={t.name} title={t.columns.join(", ")}>
                {t.name} <span className="text-ink tabular">{t.columns.length}</span>
              </Badge>
            ))}
        </div>
        {(pending > 0 || critical.length > 0) && (
          <div className="mt-4 flex flex-wrap items-center gap-3 rounded-lg bg-surface-2 px-3 py-2 text-sm">
            <LevelIcon level={critical.length ? "critical" : "warning"} />
            <span className="flex-1">
              {[
                ...critical.map((w) => w.message),
                pending ? `${pending} cleaning decision${pending === 1 ? "" : "s"} waiting for you.` : "",
              ]
                .filter(Boolean)
                .join(" ")}
            </span>
            <Button variant="secondary" onClick={() => navigate(`/s/${id}/data/health`)}>
              Review
            </Button>
          </div>
        )}
      </Card>

      {/* 2. Key numbers */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label={a.about.entity === "records" ? "Rows" : a.about.entity[0].toUpperCase() + a.about.entity.slice(1)} value={fmtCompact(p.n_rows)} />
        <Stat label="Columns" value={fmtCompact(a.meta.n_columns)} sub={p.n_columns !== a.meta.n_columns ? `${p.n_columns} after cleaning` : undefined} />
        <Stat label="Data quality" value={`${scoreText(a.quality.score)}/100`} sub={GRADE_WORDS[a.quality.grade]} />
        <Stat label="Outcome" value={target ?? "—"} small sub={a.eda.target.analysis?.problem_type} />
      </div>

      {/* 3. Questions this data can answer */}
      <Card className="p-6">
        <SectionTitle hint={questions.data ? `${questions.data.length} questions · click one to get the answer` : undefined}>
          Questions you can ask this data
        </SectionTitle>
        {questions.isLoading && (
          <div className="flex items-center gap-2 text-sm text-ink-2">
            <Spinner size={14} /> Finding questions this data can answer…
          </div>
        )}
        {questions.isError && <p className="text-sm text-ink-2">Couldn't load questions — you can still ask in the Ask section.</p>}
        <div className="grid gap-x-8 gap-y-5 md:grid-cols-2">
          {groups.map(([cat, qs]) => (
            <div key={cat}>
              <div className="mb-1.5 text-xs font-semibold tracking-wide text-ink-3 uppercase">{CATEGORY_LABEL[cat]}</div>
              <ul className="space-y-1">
                {qs.map((q) => (
                  <li key={q.question}>
                    <button
                      type="button"
                      onClick={() => askQuestion(id, q.question, navigate)}
                      className="group flex w-full items-start gap-2 rounded-lg px-2 py-1.5 text-left text-sm hover:bg-accent-soft"
                    >
                      <IconChat size={15} className="mt-0.5 shrink-0 text-accent" />
                      <span className="flex-1 text-ink">{q.question}</span>
                      <IconArrowRight size={15} className="mt-0.5 shrink-0 text-ink-3 opacity-0 transition-opacity group-hover:opacity-100" />
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
        <p className="mt-4 text-xs text-ink-3">
          Every question here was checked against the data before being shown. Ask anything else in the Ask section.
        </p>
      </Card>

      {/* 4. Top findings */}
      {a.eda.insights.length > 0 && (
        <section>
          <SectionTitle
            hint={
              <Button variant="ghost" className="-mr-3" onClick={() => navigate(`/s/${id}/insights`)}>
                All {a.eda.insights.length} insights →
              </Button>
            }
          >
            Top findings
          </SectionTitle>
          <div className="grid gap-4 md:grid-cols-3">
            {a.eda.insights.slice(0, 3).map((ins) => (
              <InsightCard key={ins.id} insight={ins} mode={mode} compact />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

function Stat({ label, value, sub, small }: { label: string; value: string; sub?: string; small?: boolean }) {
  return (
    <Card className="min-w-0 px-4 py-3">
      <div className="text-sm text-ink-3">{label}</div>
      <div className={small ? "mt-1 truncate text-lg font-semibold" : "mt-0.5 text-2xl font-semibold tabular"} title={value}>
        {value}
      </div>
      {sub && <div className="text-xs text-ink-3">{sub}</div>}
    </Card>
  );
}
