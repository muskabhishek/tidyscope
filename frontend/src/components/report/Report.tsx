import type { ComponentType } from "react";

import { fmtBytes, fmtInt } from "../../lib/format";
import { FiltersContext, useSessionFilters } from "../../lib/filters";
import { usePrefs } from "../../lib/prefs";
import type { Analysis } from "../../lib/types";
import {
  IconBulb,
  IconChart,
  IconChat,
  IconHome,
  IconTable,
  IconTarget,
} from "../icons";
import { cx } from "../ui";
import { AskTab } from "./AskTab";
import { DATA_SECTIONS, DataHubTab, type DataSection } from "./DataHubTab";
import { ExploreTab } from "./ExploreTab";
import { ExportMenu } from "./ExportMenu";
import { FilterPanel } from "./FilterPanel";
import { InsightsTab } from "./InsightsTab";
import { ModelsTab } from "./ModelsTab";
import { OverviewTab } from "./OverviewTab";

interface Props {
  id: string;
  analysis: Analysis;
  tab: string | null;
  sub: string | null;
  navigate: (path: string) => void;
}

type Section = "overview" | "ask" | "explore" | "insights" | "models" | "data";

/** Old links (#/s/<id>/columns, …/cleaning, …) still land in the right place. */
const LEGACY: Record<string, [Section, DataSection | null]> = {
  relationships: ["insights", null],
  columns: ["data", "columns"],
  cleaning: ["data", "health"],
  code: ["data", "code"],
};

export function Report({ id, analysis, tab, sub, navigate }: Props) {
  const { mode } = usePrefs();
  const a = analysis;
  const pending = a.plan.filter((s) => !s.enabled).length;
  const [filters, setFilters] = useSessionFilters(id);

  const items: {
    key: Section;
    label: string;
    icon: ComponentType<{ size?: number }>;
    count?: number;
    hint: string;
  }[] = [
    {
      key: "overview",
      label: "Overview",
      icon: IconHome,
      hint: "What this data is about",
    },
    {
      key: "ask",
      label: "Ask",
      icon: IconChat,
      hint: "Ask questions in plain words",
    },
    {
      key: "explore",
      label: "Explore",
      icon: IconChart,
      count: filters.length || undefined,
      hint: "Dashboard with filters",
    },
    {
      key: "insights",
      label: "Insights",
      icon: IconBulb,
      count: a.eda.insights.length || undefined,
      hint: "Findings and relationships",
    },
    {
      key: "models",
      label: mode === "business" ? "Prediction" : "Models",
      icon: IconTarget,
      hint: "Which model predicts best",
    },
    {
      key: "data",
      label: "Data",
      icon: IconTable,
      count: pending || undefined,
      hint: "Health, fixes, columns, rows, code",
    },
  ];

  let active: Section = "overview";
  let dataSection: DataSection = (DATA_SECTIONS as readonly string[]).includes(
    sub ?? "",
  )
    ? (sub as DataSection)
    : "health";
  if (tab && tab in LEGACY) {
    const [s, d] = LEGACY[tab];
    active = s;
    if (d) dataSection = d;
  } else if (items.some((i) => i.key === tab)) {
    active = tab as Section;
  } else if (tab === "data" || tab === "preview") {
    active = "data";
    if (tab === "preview") dataSection = "preview";
  }

  return (
    <FiltersContext.Provider value={{ filters, setFilters }}>
      <div className="space-y-5">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="min-w-0">
            <h1 className="truncate text-2xl font-semibold tracking-tight">
              {a.meta.filename}
            </h1>
            <p className="mt-0.5 text-sm text-ink-3 tabular">
              {fmtInt(a.meta.n_rows)} rows × {fmtInt(a.meta.n_columns)} columns
              · {a.meta.file_type.toUpperCase()} · {fmtBytes(a.meta.size_bytes)}
            </p>
          </div>
          <ExportMenu id={id} />
        </div>

        <div className="grid gap-6 lg:grid-cols-[13rem_minmax(0,1fr)]">
          {/* Section navigation: vertical on wide screens, a scrollable row on phones */}
          <aside className="min-w-0 space-y-4 lg:sticky lg:top-20 lg:max-h-[calc(100vh-6rem)] lg:self-start lg:overflow-y-auto">
            <nav
              aria-label="Report sections"
              className="-mx-4 overflow-x-auto px-4 lg:mx-0 lg:overflow-visible lg:px-0"
            >
              <ul className="flex gap-1 lg:flex-col">
                {items.map((it) => {
                  const Icon = it.icon;
                  const on = active === it.key;
                  return (
                    <li key={it.key}>
                      <a
                        href={`#/s/${id}/${it.key}`}
                        aria-current={on ? "page" : undefined}
                        title={it.hint}
                        className={cx(
                          "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium whitespace-nowrap transition-colors",
                          on
                            ? "bg-accent-soft text-ink"
                            : "text-ink-2 hover:bg-surface-2 hover:text-ink",
                        )}
                      >
                        <span className={on ? "text-accent" : "text-ink-3"}>
                          <Icon size={17} />
                        </span>
                        <span className="flex-1">{it.label}</span>
                        {it.count !== undefined && (
                          <span className="rounded-full bg-surface-2 px-1.5 text-xs text-ink-2 tabular">
                            {it.count}
                          </span>
                        )}
                      </a>
                    </li>
                  );
                })}
              </ul>
            </nav>
            {(active === "explore" ||
              active === "ask" ||
              (active === "data" && dataSection === "preview") ||
              filters.length > 0) && <FilterPanel id={id} />}
          </aside>

          <div className="min-w-0">
            {active === "overview" && (
              <OverviewTab id={id} analysis={a} navigate={navigate} />
            )}
            {active === "ask" && <AskTab id={id} />}
            {active === "explore" && <ExploreTab id={id} />}
            {active === "insights" && <InsightsTab id={id} analysis={a} />}
            {active === "models" && <ModelsTab id={id} analysis={a} />}
            {active === "data" && (
              <DataHubTab id={id} analysis={a} section={dataSection} />
            )}
          </div>
        </div>
      </div>
    </FiltersContext.Provider>
  );
}
