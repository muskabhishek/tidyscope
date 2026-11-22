import { describe, expect, it } from "vitest";

import fixture from "./__fixtures__/sleep_analysis.json";
import { buildSummary, collectFindings, groupSteps, stepImpact } from "./summary";
import type { Analysis } from "./types";

// Real backend output for the Kaggle sleep dataset (regenerate with backend/scripts if the API changes).
const analysis = fixture as unknown as Analysis;

describe("groupSteps", () => {
  it("separates suggestions from applied steps", () => {
    const { suggestions, applied, logById } = groupSteps(analysis.plan, analysis.log);
    expect(suggestions.map((s) => s.kind).sort()).toEqual(["drop_duplicate_rows", "merge_categories", "replace_with_missing"]);
    expect(applied.length + suggestions.length).toBe(analysis.plan.length);
    expect(Object.keys(logById)).toHaveLength(analysis.plan.length);
  });
});

describe("stepImpact", () => {
  it("describes what an applied step changed", () => {
    const merge = analysis.plan.find((s) => s.kind === "merge_categories" && s.enabled)!;
    const entry = analysis.log.find((l) => l.op_id === merge.op_id);
    expect(stepImpact(merge.kind, entry)).toBe("21 rows changed");
  });
  it("returns nothing for skipped steps", () => {
    const skipped = analysis.log.find((l) => l.status === "skipped")!;
    expect(stepImpact("merge_categories", skipped)).toBeNull();
  });
});

describe("collectFindings", () => {
  it("puts critical findings first and tags column warnings", () => {
    const findings = collectFindings(analysis);
    expect(findings[0].level).toBe("critical");
    expect(findings[0].code).toBe("duplicates");
    expect(findings.some((f) => f.column === "Heart Rate")).toBe(true);
  });
});

describe("buildSummary", () => {
  it("speaks plainly in business mode", () => {
    const text = buildSummary(analysis, "business").join(" ");
    expect(text).toContain("374 records");
    expect(text).toContain("good (84 out of 100)");
    expect(text).toContain("65% of records repeat");
    expect(text).not.toMatch(/column|row/);
  });

  it("teaches in learn mode", () => {
    const text = buildSummary(analysis, "learn").join(" ");
    expect(text).toContain("(observations)");
    expect(text).toContain("apart from the ID");
  });

  it("is terse in analyst mode", () => {
    const lines = buildSummary(analysis, "analyst");
    expect(lines[0]).toBe("374 rows × 13 columns. Quality 83.7 (B).");
    expect(lines).toContain("No missing values.");
  });

  it("reports pending suggestions", () => {
    expect(buildSummary(analysis, "analyst").at(-1)).toBe("2 issues fixed automatically, 3 suggestions waiting for your decision.");
  });
});
