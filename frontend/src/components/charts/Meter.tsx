import { LevelIcon } from "../ui";

interface Props {
  label: string;
  value: number; // 0–100
  hint?: string;
}

/** Fill carries severity (accent → warning → critical); track is a lighter step of the same ramp. */
export function Meter({ label, value, hint }: Props) {
  const level = value >= 90 ? null : value >= 70 ? "warning" : "critical";
  const fill = level === null ? "var(--accent)" : level === "warning" ? "var(--warning)" : "var(--critical)";
  return (
    <div>
      <div className="mb-1 flex items-baseline justify-between gap-2 text-sm">
        <span className="flex items-center gap-1.5 text-ink-2">
          {label}
          {level && <LevelIcon level={level} size={14} />}
        </span>
        <span className="font-semibold tabular text-ink">{Math.round(value)}%</span>
      </div>
      <div
        className="h-2 overflow-hidden rounded-full bg-accent-track"
        role="meter"
        aria-label={label}
        aria-valuenow={Math.round(value)}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div className="h-full rounded-full" style={{ width: `${Math.max(value, 1)}%`, background: fill }} />
      </div>
      {hint && <p className="mt-1 text-xs text-ink-3">{hint}</p>}
    </div>
  );
}
