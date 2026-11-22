import { fmtBytes, fmtInt } from "../../lib/format";
import { usePrefs } from "../../lib/prefs";
import type { Analysis } from "../../lib/types";
import { cx } from "../ui";
import { AskTab } from "./AskTab";
import { CleaningTab } from "./CleaningTab";
import { CodeTab } from "./CodeTab";
import { ColumnsTab } from "./ColumnsTab";
import { DataTab } from "./DataTab";
import { ExportMenu } from "./ExportMenu";
import { InsightsTab } from "./InsightsTab";
import { ModelsTab } from "./ModelsTab";
import { OverviewTab } from "./OverviewTab";
import { RelationshipsTab } from "./RelationshipsTab";

interface Props {
  id: string;
  analysis: Analysis;
  tab: string | null;
  navigate: (path: string) => void;
}

export function Report({ id, analysis, tab, navigate }: Props) {
  const { mode } = usePrefs();
  const a = analysis;
  const suggestions = a.plan.filter((s) => !s.enabled).length;

  const tabs = [
    { key: "overview", label: "Overview" },
    { key: "ask", label: "Ask" },
    { key: "insights", label: "Insights", count: a.eda.insights.length || undefined, countLabel: "insights" },
    { key: "relationships", label: "Relationships" },
    { key: "models", label: mode === "business" ? "Prediction" : "Models" },
    { key: "columns", label: "Columns", count: a.profile.n_columns },
    { key: "cleaning", label: "Cleaning", count: suggestions || undefined, countLabel: "suggestions to review" },
    { key: "data", label: "Data" },
    ...(mode === "business" ? [] : [{ key: "code", label: "Code" }]),
  ];
  const active = tabs.some((t) => t.key === tab) ? tab! : "overview";
  const [rows, cols] = [a.profile.n_rows, a.profile.n_columns];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h1 className="truncate text-2xl font-semibold tracking-tight">{a.meta.filename}</h1>
          <p className="mt-0.5 text-sm text-ink-3 tabular">
            {fmtInt(a.meta.n_rows)} rows × {fmtInt(a.meta.n_columns)} columns · {a.meta.file_type.toUpperCase()} ·{" "}
            {fmtBytes(a.meta.size_bytes)}
            {(rows !== a.meta.n_rows || cols !== a.meta.n_columns) && (
              <>
                {" "}
                → <span className="text-ink-2">{fmtInt(rows)} × {fmtInt(cols)} after cleaning</span>
              </>
            )}
          </p>
        </div>
        <ExportMenu id={id} />
      </div>

      <nav className="-mx-4 overflow-x-auto border-b border-line px-4 sm:mx-0 sm:px-0" aria-label="Report sections">
        <ul className="flex gap-1">
          {tabs.map((t) => (
            <li key={t.key}>
              <a
                href={`#/s/${id}/${t.key}`}
                aria-current={active === t.key ? "page" : undefined}
                className={cx(
                  "-mb-px inline-flex items-center gap-1.5 border-b-2 px-3 py-2 text-sm font-medium whitespace-nowrap transition-colors",
                  active === t.key ? "border-accent text-ink" : "border-transparent text-ink-3 hover:text-ink",
                )}
              >
                {t.label}
                {t.count !== undefined && (
                  <span
                    className="rounded-full bg-surface-2 px-1.5 text-xs text-ink-2 tabular"
                    aria-label={t.countLabel ? `${t.count} ${t.countLabel}` : undefined}
                  >
                    {t.count}
                  </span>
                )}
              </a>
            </li>
          ))}
        </ul>
      </nav>

      {active === "overview" && <OverviewTab analysis={a} goTo={(t) => navigate(`/s/${id}/${t}`)} />}
      {active === "ask" && <AskTab id={id} />}
      {active === "insights" && <InsightsTab id={id} analysis={a} />}
      {active === "relationships" && <RelationshipsTab id={id} analysis={a} />}
      {active === "models" && <ModelsTab id={id} analysis={a} />}
      {active === "columns" && <ColumnsTab analysis={a} />}
      {active === "cleaning" && <CleaningTab id={id} analysis={a} />}
      {active === "data" && <DataTab id={id} analysis={a} />}
      {active === "code" && <CodeTab id={id} analysis={a} />}
    </div>
  );
}
