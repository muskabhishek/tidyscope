import { fmtPct, plural, scoreText } from "./format";
import type { Analysis, LogEntry, Mode, PlanStep, Warning } from "./types";

export const GRADE_WORDS: Record<string, string> = {
  A: "excellent",
  B: "good",
  C: "fair",
  D: "poor",
  F: "very poor",
};

const LEVEL_ORDER: Record<string, number> = { critical: 0, warning: 1, info: 2 };

export interface StepGroups {
  suggestions: PlanStep[];
  applied: PlanStep[];
  logById: Record<string, LogEntry>;
}

export function groupSteps(plan: PlanStep[], log: LogEntry[]): StepGroups {
  return {
    suggestions: plan.filter((s) => !s.enabled),
    applied: plan.filter((s) => s.enabled),
    logById: Object.fromEntries(log.map((l) => [l.op_id, l])),
  };
}

/** Human description of what a log entry changed, e.g. "21 rows changed". */
export function stepImpact(kind: string, entry: LogEntry | undefined): string | null {
  if (!entry || entry.status !== "applied") return null;
  const s = entry.stats;
  if (kind === "drop_duplicate_rows") return `${plural(s.rows_affected ?? 0, "row")} removed`;
  if (kind === "convert_type")
    return s.coerced_to_missing ? `${plural(s.coerced_to_missing, "invalid value")} became missing` : null;
  if (kind === "split_compound")
    return s.unparsed_rows ? `${plural(s.unparsed_rows, "row")} could not be split` : null;
  if (kind === "drop_column") return null;
  if (s.rows_affected != null) return `${plural(s.rows_affected, "row")} changed`;
  return null;
}

export interface Finding extends Warning {
  column?: string;
}

/** Dataset + column warnings, most severe first. */
export function collectFindings(a: Analysis): Finding[] {
  const out: Finding[] = [...a.profile.warnings];
  for (const [name, col] of Object.entries(a.profile.columns)) {
    for (const w of col.warnings) out.push({ ...w, column: name });
  }
  return out.sort((x, y) => LEVEL_ORDER[x.level] - LEVEL_ORDER[y.level]);
}

/** A short narrative of the dataset, phrased for the selected audience. */
export function buildSummary(a: Analysis, mode: Mode): string[] {
  const p = a.profile;
  const q = a.quality;
  const { suggestions, applied } = groupSteps(a.plan, a.log);
  const nonTrivial = applied.filter((s) => s.kind !== "convert_type");
  const out: string[] = [];

  if (mode === "business") {
    out.push(`This file has ${plural(a.meta.n_rows, "record")} with ${plural(a.meta.n_columns, "field")} each.`);
    out.push(`Overall data quality is ${GRADE_WORDS[q.grade]} (${scoreText(q.score)} out of 100).`);
  } else if (mode === "learn") {
    out.push(
      `The table has ${plural(a.meta.n_rows, "row")} (observations) and ${plural(a.meta.n_columns, "column")} (variables).`,
    );
    out.push(
      `Its data-quality score is ${scoreText(q.score)} out of 100 (grade ${q.grade}): a weighted mix of completeness, validity, consistency and uniqueness.`,
    );
  } else {
    out.push(`${plural(a.meta.n_rows, "row")} × ${plural(a.meta.n_columns, "column")}. Quality ${q.score} (${q.grade}).`);
  }

  if (p.missing_cells === 0) {
    out.push(mode === "analyst" ? "No missing values." : "Nothing is missing — every field is filled in.");
  } else {
    const worst = Object.values(p.columns).sort((x, y) => y.missing_pct - x.missing_pct)[0];
    out.push(
      `${fmtPct(p.missing_pct)} of all values are missing; the most affected column is “${worst.name}” (${fmtPct(worst.missing_pct)}).`,
    );
  }

  const dups = p.duplicate_rows_ignoring_ids;
  if (dups > 0) {
    const share = fmtPct((dups / p.n_rows) * 100, 0);
    if (mode === "business") {
      out.push(`Watch out: ${share} of records repeat another record exactly, so totals and averages may be inflated.`);
    } else if (mode === "learn") {
      out.push(
        `${plural(dups, "row")} (${share}) are exact repeats of another row${p.identifier_columns.length ? " apart from the ID" : ""}. Repeats can mislead averages and make a model look more accurate than it is.`,
      );
    } else {
      out.push(`${plural(dups, "duplicate row")} (${share})${p.identifier_columns.length ? " excluding ID columns" : ""}.`);
    }
  }

  if (nonTrivial.length || suggestions.length) {
    const fixed = nonTrivial.length ? `${plural(nonTrivial.length, "issue")} fixed automatically` : "No issues needed fixing";
    const pending = suggestions.length ? `, ${plural(suggestions.length, "suggestion")} waiting for your decision` : "";
    out.push(`${fixed}${pending}.`);
  }
  return out;
}
