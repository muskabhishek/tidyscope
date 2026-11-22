import { describe, expect, it } from "vitest";

import { fmtBytes, fmtCompact, fmtNum, fmtPct, typeGroup, typeLabel } from "./format";

describe("number formatting", () => {
  it("keeps values in full under 10,000 and compacts above", () => {
    expect(fmtCompact(1284)).toBe("1,284");
    expect(fmtCompact(12_900)).toBe("12.9K");
    expect(fmtCompact(4_200_000)).toBe("4.2M");
    expect(fmtCompact(20_000)).toBe("20K");
  });

  it("trims needless decimals", () => {
    expect(fmtNum(7.1)).toBe("7.1");
    expect(fmtNum(7.0)).toBe("7");
    expect(fmtNum(0.123456)).toBe("0.12");
    expect(fmtNum(null)).toBe("—");
  });

  it("formats percentages and bytes", () => {
    expect(fmtPct(64.7)).toBe("64.7%");
    expect(fmtPct(0)).toBe("0%");
    expect(fmtPct(0.01)).toBe("<0.1%");
    expect(fmtBytes(24137)).toBe("23.6 KB");
  });
});

describe("column types", () => {
  it("labels and groups semantic types", () => {
    expect(typeLabel("numeric_discrete")).toBe("Scale / count");
    expect(typeGroup("numeric_continuous")).toBe("numeric");
    expect(typeGroup("binary")).toBe("categorical");
    expect(typeGroup("numeric_continuous", "identifier")).toBe("other");
  });
});
