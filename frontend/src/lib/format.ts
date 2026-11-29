const nf = new Intl.NumberFormat("en-US");

export const fmtInt = (n: number | null | undefined) => (n == null ? "—" : nf.format(Math.round(n)));

/** In full under 10,000; compact above (12.9K, 4.2M). */
export function fmtCompact(n: number | null | undefined): string {
  if (n == null) return "—";
  const a = Math.abs(n);
  if (a < 10_000) return fmtNum(n);
  const units: [number, string][] = [
    [1e9, "B"],
    [1e6, "M"],
    [1e3, "K"],
  ];
  for (const [v, s] of units) if (a >= v) return `${trim((n / v).toFixed(1))}${s}`;
  return fmtNum(n);
}

/** Sensible precision: integers stay integers, small numbers get up to `digits` decimals. */
export function fmtNum(n: number | string | null | undefined, digits = 2): string {
  if (n == null || n === "") return "—";
  if (typeof n === "string") return n;
  if (!Number.isFinite(n)) return "—";
  if (Number.isInteger(n) || Math.abs(n) >= 1000) return nf.format(Math.round(n * 10) / 10);
  return trim(n.toFixed(digits));
}

/** `value` is already a percentage (0–100). */
export function fmtPct(value: number | null | undefined, digits = 1): string {
  if (value == null) return "—";
  if (value === 0) return "0%";
  if (value > 0 && value < 0.1) return "<0.1%";
  return `${trim(value.toFixed(digits))}%`;
}

export function fmtBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 ** 2) return `${trim((bytes / 1024).toFixed(1))} KB`;
  return `${trim((bytes / 1024 ** 2).toFixed(1))} MB`;
}

function trim(s: string): string {
  return s.includes(".") ? s.replace(/\.?0+$/, "") : s;
}

export const TYPE_LABELS: Record<string, string> = {
  numeric_continuous: "Numeric",
  numeric_discrete: "Scale / count",
  duration: "Duration",
  code: "Code / ID",
  binary: "Two values",
  categorical: "Category",
  boolean: "Yes / no",
  datetime: "Date",
  text: "Free text",
  identifier: "ID",
  constant: "Constant",
  compound: "Combined values",
  empty: "Empty",
};

export const typeLabel = (t: string) => TYPE_LABELS[t] ?? t;

export type TypeGroup = "numeric" | "categorical" | "other";

export function typeGroup(semantic: string, role?: string): TypeGroup {
  if (role === "identifier") return "other";
  if (semantic.startsWith("numeric") || semantic === "duration") return "numeric";
  if (["categorical", "binary", "boolean", "code"].includes(semantic)) return "categorical";
  return "other";
}

export const plural = (n: number, one: string, many = `${one}s`) => `${fmtInt(n)} ${n === 1 ? one : many}`;

/** 84.3 -> "84"; 99.9 -> "99.9": a score that isn't perfect must never display as 100. */
export function scoreText(score: number): string {
  return Math.round(score) === 100 && score < 100 ? score.toFixed(1) : String(Math.round(score));
}
