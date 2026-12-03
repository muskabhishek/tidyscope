import { usePrefs } from "../../lib/prefs";
import type { Analysis } from "../../lib/types";
import { cx } from "../ui";
import { CleaningTab } from "./CleaningTab";
import { CodeTab } from "./CodeTab";
import { ColumnsTab } from "./ColumnsTab";
import { DataTab } from "./DataTab";
import { FileDetails, Findings, QualityCard } from "./Health";

export const DATA_SECTIONS = ["health", "columns", "preview", "code"] as const;
export type DataSection = (typeof DATA_SECTIONS)[number];

/** One place for everything about the data itself: health + fixes, columns, the rows, and the code. */
export function DataHubTab({
  id,
  analysis: a,
  section,
}: {
  id: string;
  analysis: Analysis;
  section: DataSection;
}) {
  const { mode } = usePrefs();
  const pending = a.plan.filter((s) => !s.enabled).length;
  const sections: { key: DataSection; label: string; count?: number }[] = [
    { key: "health", label: "Health & fixes", count: pending || undefined },
    { key: "columns", label: "Columns", count: a.profile.n_columns },
    { key: "preview", label: "Preview" },
    ...(mode === "business" ? [] : [{ key: "code" as const, label: "Code" }]),
  ];
  const active = sections.some((s) => s.key === section) ? section : "health";

  return (
    <div className="space-y-5">
      <nav className="-mx-1 overflow-x-auto px-1" aria-label="Data sections">
        <ul className="inline-flex gap-1 rounded-xl border border-line bg-surface-2 p-1">
          {sections.map((s) => (
            <li key={s.key}>
              <a
                href={`#/s/${id}/data/${s.key}`}
                aria-current={active === s.key ? "page" : undefined}
                className={cx(
                  "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium whitespace-nowrap transition-colors",
                  active === s.key ? "bg-surface text-ink shadow-sm" : "text-ink-2 hover:text-ink",
                )}
              >
                {s.label}
                {s.count !== undefined && <span className="rounded-full bg-surface-2 px-1.5 text-xs text-ink-2 tabular">{s.count}</span>}
              </a>
            </li>
          ))}
        </ul>
      </nav>

      {active === "health" && (
        <div className="space-y-6">
          <div className="grid gap-4 lg:grid-cols-[20rem_minmax(0,1fr)]">
            <QualityCard analysis={a} mode={mode} />
            <Findings analysis={a} />
          </div>
          <CleaningTab id={id} analysis={a} />
          {mode !== "business" && <FileDetails analysis={a} />}
        </div>
      )}
      {active === "columns" && <ColumnsTab analysis={a} />}
      {active === "preview" && <DataTab id={id} analysis={a} />}
      {active === "code" && <CodeTab id={id} analysis={a} />}
    </div>
  );
}
