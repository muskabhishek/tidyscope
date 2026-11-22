import { useEffect, useState } from "react";

import type { Eda } from "../../lib/types";
import { MEASURE_LABEL, seqColor, seqInk, strengthWord } from "../../lib/viz";
import { cx } from "../ui";

export function useDarkTheme(): boolean {
  const query = () =>
    document.documentElement.dataset.theme === "dark" ||
    (document.documentElement.dataset.theme !== "light" && window.matchMedia("(prefers-color-scheme: dark)").matches);
  const [dark, setDark] = useState(query);
  useEffect(() => {
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const update = () => setDark(query());
    mq.addEventListener("change", update);
    const obs = new MutationObserver(update);
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => {
      mq.removeEventListener("change", update);
      obs.disconnect();
    };
  }, []);
  return dark;
}

interface Props {
  assoc: Eda["associations"];
  selected: [string, string] | null;
  onSelect: (a: string, b: string) => void;
}

/** Association-strength matrix on one sequential blue ramp (0 = none, 1 = perfect). */
export function Heatmap({ assoc, selected, onSelect }: Props) {
  const dark = useDarkTheme();
  const [hover, setHover] = useState<[number, number] | null>(null);
  const cols = assoc.columns;
  const n = cols.length;
  const pairInfo = new Map(assoc.pairs.map((p) => [`${p.a}\u0000${p.b}`, p]));
  const info = (a: string, b: string) => pairInfo.get(`${a}\u0000${b}`) ?? pairInfo.get(`${b}\u0000${a}`);
  const showNumbers = n <= 14;
  const cell = n <= 10 ? "2.5rem" : n <= 16 ? "2rem" : "1.5rem";

  const hovered = hover && hover[0] !== hover[1] ? info(cols[hover[0]], cols[hover[1]]) : undefined;

  return (
    <div>
      <div className="overflow-x-auto pb-1">
        <div
          className="inline-grid gap-[2px]"
          style={{ gridTemplateColumns: `minmax(6rem, 11rem) repeat(${n}, ${cell})` }}
          role="grid"
          aria-label="Relationship strength between columns"
          onMouseLeave={() => setHover(null)}
        >
          {/* column headers */}
          <span />
          {cols.map((c, j) => (
            <span
              key={c}
              className={cx(
                "flex h-28 items-end justify-center pb-1 text-[11px] whitespace-nowrap",
                hover?.[1] === j ? "text-ink" : "text-ink-3",
              )}
            >
              <span className="block max-h-28 truncate [writing-mode:vertical-rl] rotate-180">{c}</span>
            </span>
          ))}
          {cols.map((row, i) => (
            <div key={row} className="contents" role="row">
              <span className={cx("truncate pr-2 text-right text-xs leading-[inherit] self-center", hover?.[0] === i ? "text-ink" : "text-ink-2")}>
                {row}
              </span>
              {cols.map((col, j) => {
                const v = assoc.matrix[i][j];
                const diag = i === j;
                const isSel = !!selected && ((selected[0] === row && selected[1] === col) || (selected[0] === col && selected[1] === row));
                return (
                  <button
                    key={col}
                    type="button"
                    role="gridcell"
                    disabled={diag || v == null}
                    onMouseEnter={() => setHover([i, j])}
                    onFocus={() => setHover([i, j])}
                    onClick={() => onSelect(row, col)}
                    aria-label={diag ? row : `${row} and ${col}: strength ${v?.toFixed(2) ?? "n/a"}`}
                    className={cx(
                      "flex items-center justify-center rounded-[3px] text-[10px] tabular transition-shadow",
                      !diag && v != null && "cursor-pointer hover:ring-2 hover:ring-ink",
                      isSel && "ring-2 ring-ink",
                    )}
                    style={{
                      height: cell,
                      background: diag ? "var(--surface-2)" : seqColor(v),
                      color: seqInk(v, dark),
                    }}
                  >
                    {!diag && showNumbers && v != null && v >= 0.1 ? v.toFixed(1).replace(/^0/, "") : ""}
                  </button>
                );
              })}
            </div>
          ))}
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs text-ink-3">
          <span>none</span>
          <span className="flex gap-[2px]">
            {[0.05, 0.15, 0.3, 0.45, 0.6, 0.75, 0.9, 1].map((v) => (
              <span key={v} className="h-3 w-5 rounded-[2px]" style={{ background: seqColor(v) }} />
            ))}
          </span>
          <span>strong</span>
        </div>
        <div className="min-h-[1.25rem] text-xs text-ink-2" aria-live="polite">
          {hovered && hover ? (
            <>
              <b className="text-ink">{cols[hover[0]]}</b> × <b className="text-ink">{cols[hover[1]]}</b>: {hovered.value.toFixed(2)} (
              {strengthWord(hovered.value)}) · {MEASURE_LABEL[hovered.measure]}
              {hovered.signed != null && ` r = ${hovered.signed.toFixed(2)}`}
            </>
          ) : (
            "Hover a cell for details, click to explore"
          )}
        </div>
      </div>
    </div>
  );
}
