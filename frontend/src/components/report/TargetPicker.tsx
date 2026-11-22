import { useMutation, useQueryClient } from "@tanstack/react-query";

import { api } from "../../lib/api";
import { usePrefs } from "../../lib/prefs";
import type { Analysis } from "../../lib/types";
import { Badge, Card, ErrorBox, Spinner } from "../ui";

const AUTO = "__auto__";
const NONE = "__none__";

export function TargetPicker({ id, analysis }: { id: string; analysis: Analysis }) {
  const { mode } = usePrefs();
  const qc = useQueryClient();
  const t = analysis.eda.target;
  const set = useMutation({
    mutationFn: (value: string) =>
      api.setTarget(id, value === AUTO ? { auto: true } : { column: value === NONE ? null : value }),
    onSuccess: (data) => {
      qc.setQueryData(["analysis", id], data);
      qc.invalidateQueries({ queryKey: ["models", id] });
    },
  });

  const suggested = t.candidates.map((c) => c.column);
  const usable = Object.keys(analysis.profile.columns).filter(
    (c) => !(c in analysis.eda.skipped_columns) && !suggested.includes(c),
  );
  const value = t.mode === "auto" ? AUTO : t.mode === "none" ? NONE : (t.column ?? NONE);
  const best = t.candidates[0];
  const problem = t.analysis?.problem_type;

  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <label htmlFor="target" className="text-sm font-semibold">
          {mode === "business" ? "What do you want to understand?" : "Target column"}
        </label>
        <select
          id="target"
          value={value}
          disabled={set.isPending}
          onChange={(e) => set.mutate(e.target.value)}
          className="min-w-0 max-w-full rounded-lg border border-line bg-surface px-2.5 py-1.5 text-sm outline-none focus:border-accent"
        >
          <option value={AUTO}>Automatic{best && best.score >= 2.5 ? ` (${best.column})` : " (none found)"}</option>
          {suggested.length > 0 && (
            <optgroup label="Suggested">
              {suggested.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </optgroup>
          )}
          {usable.length > 0 && (
            <optgroup label="Other columns">
              {usable.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </optgroup>
          )}
          <option value={NONE}>No target — just explore</option>
        </select>
        {set.isPending && <Spinner />}
        {problem && (
          <Badge tone="accent">
            {problem === "classification"
              ? mode === "business"
                ? "Which group?"
                : "Classification"
              : mode === "business"
                ? "How much?"
                : "Regression"}
          </Badge>
        )}
      </div>
      {mode !== "analyst" && (
        <p className="mt-2 text-sm text-ink-2">
          {mode === "learn"
            ? "The target is the column you want to explain or later predict. Every other column is compared against it. A category target means a classification problem; a number target means regression."
            : "Pick the result you care about and we'll show which fields are most connected to it."}
          {t.mode === "auto" && best && best.score >= 2.5 && (
            <> {mode === "learn" ? "We picked" : "Suggested:"} “{best.column}” because {best.reasons.join(", ")}.</>
          )}
        </p>
      )}
      {analysis.eda.notes.map((n) => (
        <p key={n} className="mt-2 text-sm text-ink-2">
          {n}
        </p>
      ))}
      {set.error && (
        <div className="mt-3">
          <ErrorBox title="Couldn't change the target" message={(set.error as Error).message} />
        </div>
      )}
    </Card>
  );
}
