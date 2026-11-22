import { describe, expect, it } from "vitest";

import fixture from "./__fixtures__/sleep_analysis.json";
import type { Analysis } from "./types";
import { catColor, INSIGHT_KIND_LABEL, makeScale, seqColor, seqInk, strengthWord } from "./viz";

const analysis = fixture as unknown as Analysis;

describe("colour scales", () => {
  it("maps strength to the sequential ramp, with negligible values on the surface", () => {
    expect(seqColor(0.05)).toBe("var(--surface-2)");
    expect(seqColor(0.1)).toBe("var(--seq-0)");
    expect(seqColor(1)).toBe("var(--seq-6)");
    expect(seqColor(null)).toBe("transparent");
  });

  it("picks readable ink for both themes", () => {
    expect(seqInk(0.15, false)).toBe("#0b0b0b"); // pale cell, light theme
    expect(seqInk(0.95, false)).toBe("#ffffff"); // dark cell, light theme
    expect(seqInk(0.95, true)).toBe("#0b0b0b"); // dark theme ramp is reversed
  });

  it("uses fixed categorical slots and folds overflow into Other", () => {
    expect(catColor(0)).toBe("var(--cat-1)");
    expect(catColor(7)).toBe("var(--cat-8)");
    expect(catColor(8)).toBe("var(--cat-other)");
    expect(catColor(2, "Other")).toBe("var(--cat-other)");
  });

  it("builds padded linear scales", () => {
    const s = makeScale([0, 100], 0);
    expect(s.pos(50)).toBe(50);
    expect(makeScale([5, 5]).pos(5)).toBeGreaterThan(0); // flat data doesn't divide by zero
    expect(strengthWord(0.77)).toBe("strong");
  });
});

describe("EDA payload from the real backend", () => {
  it("has a label for every insight kind and well-formed charts", () => {
    for (const ins of analysis.eda.insights) {
      expect(INSIGHT_KIND_LABEL[ins.kind]).toBeDefined();
      if (ins.chart?.type === "stacked_share") {
        expect(ins.chart.series.length).toBeLessThanOrEqual(8);
        for (const r of ins.chart.rows) expect(r.shares).toHaveLength(ins.chart.series.length);
      }
    }
  });

  it("has a square, symmetric association matrix", () => {
    const { matrix, columns } = analysis.eda.associations;
    expect(matrix).toHaveLength(columns.length);
    matrix.forEach((row, i) => row.forEach((v, j) => expect(v).toBe(matrix[j][i])));
  });
});
