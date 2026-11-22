import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../../lib/api";
import { fmtInt, fmtNum } from "../../lib/format";
import { usePrefs } from "../../lib/prefs";
import type { Analysis, LeaderboardRow, Mode, ModelResult } from "../../lib/types";
import { seqColor, seqInk } from "../../lib/viz";
import { useDarkTheme } from "../charts/Heatmap";
import { BinnedLine } from "../charts/RelationCharts";
import { IconDownload } from "../icons";
import { Badge, Button, Card, cx, ErrorBox, LevelIcon, LinkButton, SectionTitle, Spinner } from "../ui";
import { TargetPicker } from "./TargetPicker";

export function ModelsTab({ id, analysis }: { id: string; analysis: Analysis }) {
  const { mode } = usePrefs();
  const qc = useQueryClient();
  const state = useQuery({
    queryKey: ["models", id],
    queryFn: () => api.models(id),
    staleTime: 0, // "stale" is decided by the server from the current target/cleaning — always ask
    refetchInterval: (q) => (q.state.data?.status === "running" ? 600 : false),
  });
  const train = useMutation({
    mutationFn: () => api.trainModels(id),
    onSuccess: (data) => qc.setQueryData(["models", id], data),
  });

  const target = analysis.eda.target.analysis;
  if (!target) {
    return (
      <div className="space-y-4">
        <TargetPicker id={id} analysis={analysis} />
        <Card className="p-5 text-sm text-ink-2">
          {mode === "business"
            ? "Pick what you'd like to predict above, then we'll test how well it can be predicted."
            : "Choose a target column above to train baseline models."}
        </Card>
      </div>
    );
  }

  const s = state.data;
  const running = s?.status === "running" || train.isPending;
  const result = s?.result;

  return (
    <div className="space-y-6">
      <SetupCard
        analysis={analysis}
        mode={mode}
        running={running}
        hasResult={!!result}
        onTrain={() => train.mutate()}
      />

      {train.error && <ErrorBox title="Couldn't start training" message={(train.error as Error).message} />}
      {s?.status === "error" && <ErrorBox title="Training failed" message={s.error ?? "Unknown error"} />}

      {running && (
        <Card className="p-5">
          <div className="mb-2 flex items-center gap-2 text-sm">
            <Spinner size={15} /> {s?.message || "Starting"}…
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-accent-track">
            <div className="h-full rounded-full bg-accent transition-[width] duration-300" style={{ width: `${Math.max((s?.progress ?? 0) * 100, 3)}%` }} />
          </div>
        </Card>
      )}

      {result && !running && (
        <>
          {s?.stale && (
            <Card className="flex flex-wrap items-center gap-3 p-4">
              <LevelIcon level="warning" />
              <span className="flex-1 text-sm">
                These results were trained before you changed the target or the cleaning steps.
              </span>
              <Button variant="primary" onClick={() => train.mutate()}>
                Retrain
              </Button>
            </Card>
          )}
          <Results id={id} r={result} mode={mode} />
        </>
      )}
    </div>
  );
}

// --------------------------------------------------------------------------- //
function SetupCard({
  analysis,
  mode,
  running,
  hasResult,
  onTrain,
}: {
  analysis: Analysis;
  mode: Mode;
  running: boolean;
  hasResult: boolean;
  onTrain: () => void;
}) {
  const t = analysis.eda.target.analysis!;
  const p = analysis.profile;
  const dups = p.duplicate_rows_ignoring_ids;
  const features = Object.keys(p.columns).filter((c) => c !== t.column && !(c in analysis.eda.skipped_columns));

  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1">
          <SectionTitle>{mode === "business" ? `Can we predict ${t.column}?` : `Predict ${t.column}`}</SectionTitle>
          <div className="flex flex-wrap gap-1.5">
            <Badge tone="accent">{t.problem_type === "classification" ? "Classification" : "Regression"}</Badge>
            <Badge>{fmtInt(p.n_rows)} rows</Badge>
            <Badge>{features.length} input columns</Badge>
            {Object.keys(analysis.eda.skipped_columns).length > 0 && (
              <Badge title={Object.entries(analysis.eda.skipped_columns).map(([c, r]) => `${c}: ${r}`).join("\n")}>
                {Object.keys(analysis.eda.skipped_columns).length} excluded
              </Badge>
            )}
          </div>
          <p className="mt-3 max-w-3xl text-sm leading-relaxed text-ink-2">
            {mode === "learn" && (
              <>
                We'll compare a do-nothing baseline with three common models. Each is tested with 5-fold cross-validation:
                the model learns from 80% of the rows and is graded on the 20% it hasn't seen, five times over. Missing
                values are filled and categories encoded <em>inside</em> each round, so the test rows never leak into
                training.
                {dups > 0 && ` Because ${fmtInt(dups)} rows repeat others, copies are always kept in the same round — otherwise the model would be graded on rows it memorised.`}
              </>
            )}
            {mode === "analyst" &&
              `Pipeline(impute → scale/one-hot → model) · ${t.problem_type === "classification" ? "StratifiedGroupKFold" : "GroupKFold"}(5) grouped by duplicate rows · permutation importance on held-out folds.`}
            {mode === "business" &&
              "We'll test a few prediction methods fairly — always on records they haven't seen — and tell you how often they're right and what drives the result."}
          </p>
        </div>
        <Button variant={hasResult ? "secondary" : "primary"} disabled={running} onClick={onTrain}>
          {running && <Spinner size={14} />}
          {hasResult ? "Retrain" : "Train models"}
        </Button>
      </div>
    </Card>
  );
}

// --------------------------------------------------------------------------- //
function Results({ id, r, mode }: { id: string; r: ModelResult; mode: Mode }) {
  const primary = r.metrics.find((m) => m.key === r.primary_metric)!;
  const best = r.leaderboard.find((m) => m.is_best)!;
  const baseline = r.leaderboard.find((m) => m.is_baseline)!;
  const honest = best.scores[r.primary_metric].mean ?? 0;
  const leaky = r.best.leaky_score;
  const isClass = r.problem_type === "classification";

  const headline = isClass ? best.scores.accuracy.mean ?? 0 : honest;
  const headlineLabel = isClass ? (mode === "business" ? "Predicted correctly" : "Accuracy") : mode === "business" ? "Explained" : "R²";

  return (
    <div className="space-y-6">
      <div className="grid gap-4 lg:grid-cols-[1fr_20rem]">
        <Card className="p-5">
          <SectionTitle>{mode === "business" ? "The answer" : "Result"}</SectionTitle>
          <p className="text-[15px] leading-relaxed">{r.summary[mode]}</p>
          {r.notes.map((n) => (
            <p key={n} className="mt-2 text-sm text-ink-3">
              {n}
            </p>
          ))}
          {r.excluded.length > 0 && (
            <div className="mt-4 border-t border-line pt-3">
              <div className="mb-1.5 text-xs font-semibold tracking-wide text-ink-3 uppercase">Not used as inputs</div>
              <ul className="space-y-1 text-sm">
                {r.excluded.map((e) => (
                  <li key={e.column} className="flex gap-2">
                    {e.reason.includes("leakage") && (
                      <span className="mt-0.5">
                        <LevelIcon level="warning" size={14} />
                      </span>
                    )}
                    <span>
                      <span className="font-medium">{e.column}</span> <span className="text-ink-2">— {e.reason}</span>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <div className="mt-4 flex flex-wrap gap-2">
            <LinkButton href={api.modelCodeUrl(id)}>
              <IconDownload size={14} /> {mode === "business" ? "Download the method (Python)" : "Download training script"}
            </LinkButton>
          </div>
        </Card>
        <Card className="p-5">
          <div className="text-sm text-ink-3">Best: {best.label}</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-4xl font-semibold tracking-tight tabular">{Math.round(Math.max(headline, 0) * 100)}%</span>
            <span className="text-sm text-ink-3">{headlineLabel}</span>
          </div>
          <div className="mt-1 text-sm text-ink-2">
            vs {Math.round(Math.max((isClass ? baseline.scores.accuracy.mean : baseline.scores[r.primary_metric].mean) ?? 0, 0) * 100)}% for
            the baseline
          </div>
          {leaky != null && leaky - honest > 0.005 && mode !== "business" && (
            <div className="mt-4 border-t border-line pt-3">
              <div className="mb-2 text-xs font-medium text-ink-3">{primary.label}: honest vs naive split</div>
              <CompareBar label="Duplicates kept together" value={honest} />
              <CompareBar label="Naive split (leaky)" value={leaky} muted />
              <p className="mt-2 text-xs text-ink-3">
                The naive score is {((leaky - honest) * 100).toFixed(1)} points too optimistic because duplicate rows land in
                both training and test.
              </p>
            </div>
          )}
        </Card>
      </div>

      <Leaderboard r={r} mode={mode} />

      <div className="grid gap-4 lg:grid-cols-2">
        <Importance r={r} mode={mode} />
        {r.best.confusion ? <Confusion r={r} mode={mode} /> : <RegressionFit r={r} mode={mode} />}
      </div>
    </div>
  );
}

function CompareBar({ label, value, muted }: { label: string; value: number; muted?: boolean }) {
  return (
    <div className="mb-1.5 grid grid-cols-[minmax(0,9rem)_1fr_3rem] items-center gap-2 text-xs">
      <span className="truncate text-ink-2">{label}</span>
      <span className="h-2.5 overflow-hidden rounded-full bg-accent-track">
        <span
          className={cx("block h-full rounded-full", muted ? "bg-ink-3" : "bg-accent")}
          style={{ width: `${Math.max(value, 0) * 100}%` }}
        />
      </span>
      <span className="text-right tabular">{(value * 100).toFixed(1)}%</span>
    </div>
  );
}

// --------------------------------------------------------------------------- //
function Leaderboard({ r, mode }: { r: ModelResult; mode: Mode }) {
  const metrics = mode === "business" ? r.metrics.filter((m) => m.primary) : r.metrics;
  const fmtScore = (key: string, v: number | null) =>
    v == null ? "—" : key.startsWith("neg_") ? fmtNum(v) : `${(v * 100).toFixed(1)}%`;
  const primary = r.primary_metric;

  return (
    <Card className="overflow-hidden">
      <div className="p-5 pb-2">
        <SectionTitle hint={`${r.evaluation.folds}-fold cross-validation, mean ± spread`}>Model comparison</SectionTitle>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-y border-line bg-surface-2 text-left text-xs text-ink-3">
              <th className="px-5 py-2 font-medium">Model</th>
              {metrics.map((m) => (
                <th key={m.key} className={cx("px-3 py-2 font-medium whitespace-nowrap", m.key === primary ? "min-w-[12rem]" : "text-right")}>
                  {m.label}
                  {m.key === primary && mode !== "business" && " (ranking)"}
                  {!m.higher_is_better && <span className="ml-1 text-ink-3">↓ better</span>}
                </th>
              ))}
              {mode === "analyst" && <th className="px-5 py-2 text-right font-medium">Time</th>}
            </tr>
          </thead>
          <tbody>
            {r.leaderboard.map((row) => (
              <LeaderRow key={row.model} row={row} metrics={metrics} primary={primary} mode={mode} fmtScore={fmtScore} />
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function LeaderRow({
  row,
  metrics,
  primary,
  mode,
  fmtScore,
}: {
  row: LeaderboardRow;
  metrics: ModelResult["metrics"];
  primary: string;
  mode: Mode;
  fmtScore: (k: string, v: number | null) => string;
}) {
  return (
    <tr className={cx("border-b border-line last:border-0", row.is_best && "bg-accent-soft/60")}>
      <td className="px-5 py-2.5 align-top">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className={cx("font-medium", row.is_baseline && "text-ink-2")}>{row.label}</span>
          {row.is_best && <Badge tone="accent">Best</Badge>}
        </div>
        {mode === "learn" && <div className="mt-0.5 max-w-sm text-xs text-ink-3">{row.description}</div>}
      </td>
      {metrics.map((m) => {
        const sc = row.scores[m.key];
        if (m.key === primary) {
          const v = Math.max(sc.mean ?? 0, 0);
          return (
            <td key={m.key} className="px-3 py-2.5 align-top">
              <div className="flex items-center gap-2">
                <span className="h-2.5 flex-1 overflow-hidden rounded-full bg-accent-track">
                  <span
                    className={cx("block h-full rounded-full", row.is_baseline ? "bg-ink-3" : "bg-accent")}
                    style={{ width: `${v * 100}%` }}
                  />
                </span>
                <span className="w-24 shrink-0 text-right tabular">
                  {fmtScore(m.key, sc.mean)}
                  {mode !== "business" && sc.std != null && <span className="text-xs text-ink-3"> ±{(sc.std * 100).toFixed(1)}</span>}
                </span>
              </div>
            </td>
          );
        }
        return (
          <td key={m.key} className="px-3 py-2.5 text-right align-top tabular">
            {fmtScore(m.key, sc.mean)}
          </td>
        );
      })}
      {mode === "analyst" && <td className="px-5 py-2.5 text-right align-top text-ink-3 tabular">{row.seconds}s</td>}
    </tr>
  );
}

// --------------------------------------------------------------------------- //
function Importance({ r, mode }: { r: ModelResult; mode: Mode }) {
  const items = r.best.importance.slice(0, 12);
  const max = Math.max(...items.map((i) => i.mean ?? 0), 1e-9);
  return (
    <Card className="p-5">
      <SectionTitle>{mode === "business" ? "What drives the prediction" : "Feature importance"}</SectionTitle>
      <p className="mb-3 text-sm text-ink-2">
        {mode === "learn"
          ? `How much ${r.best.label.toLowerCase()}'s score drops when one column is randomly shuffled (breaking its link to ${r.target}). Bigger drop = the model relies on it more.`
          : mode === "analyst"
            ? `Permutation importance (Δ ${r.metrics.find((m) => m.primary)!.label}), mean over held-out folds.`
            : "The longer the bar, the more the prediction depends on that field."}
      </p>
      <ul className="space-y-1.5">
        {items.map((i) => {
          const v = i.mean ?? 0;
          return (
            <li key={i.column} className="grid grid-cols-[minmax(0,9rem)_1fr] items-center gap-2 text-xs">
              <span className="truncate text-ink-2">{i.column}</span>
              <span className="flex min-w-0 items-center gap-2">
                <span
                  className="h-2.5 shrink-0 rounded-r bg-accent"
                  style={{ width: `calc((100% - 4rem) * ${Math.max(v, 0) / max})`, minWidth: v > 0 ? 2 : 0 }}
                />
                <span className="shrink-0 tabular text-ink">{v <= 0 ? "none" : (v * 100).toFixed(1)}</span>
              </span>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

function Confusion({ r, mode }: { r: ModelResult; mode: Mode }) {
  const dark = useDarkTheme();
  const { labels, matrix } = r.best.confusion!;
  const perClass = r.best.per_class ?? [];
  return (
    <Card className="min-w-0 p-5">
      <SectionTitle>{mode === "business" ? "Where it gets it right and wrong" : "Confusion matrix"}</SectionTitle>
      <p className="mb-3 text-sm text-ink-2">
        {mode === "learn"
          ? "Rows are the true answer, columns are what the model predicted (on rows it hadn't seen). The diagonal counts correct predictions; everything else is a mistake."
          : mode === "analyst"
            ? "Out-of-fold predictions; shading is row-normalised (recall)."
            : "Each row is the real answer; the darker the square on the diagonal, the more often we got that group right."}
      </p>
      <div className="overflow-x-auto">
        <table className="text-xs tabular">
          <thead>
            <tr>
              <th className="pr-2 text-right font-normal text-ink-3">actual ↓ / predicted →</th>
              {labels.map((l) => (
                <th key={l} className="max-w-[6rem] truncate px-1 pb-1 text-center font-medium text-ink-2">
                  {l}
                </th>
              ))}
              <th className="pl-3 text-right font-medium text-ink-3">Correct</th>
            </tr>
          </thead>
          <tbody>
            {matrix.map((row, i) => {
              const total = row.reduce((a, b) => a + b, 0) || 1;
              return (
                <tr key={labels[i]}>
                  <th className="max-w-[8rem] truncate pr-2 text-right font-medium text-ink-2">{labels[i]}</th>
                  {row.map((v, j) => {
                    const share = v / total;
                    return (
                      <td key={j} className="p-[1px]">
                        <div
                          className="flex h-10 min-w-[3.5rem] items-center justify-center rounded-[3px]"
                          style={{ background: seqColor(share), color: seqInk(share, dark) }}
                          title={`Actual ${labels[i]}, predicted ${labels[j]}: ${v} rows (${Math.round(share * 100)}%)`}
                        >
                          {v}
                        </div>
                      </td>
                    );
                  })}
                  <td className="pl-3 text-right text-ink">
                    {perClass[i]?.recall != null ? `${Math.round(perClass[i].recall! * 100)}%` : "—"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function RegressionFit({ r, mode }: { r: ModelResult; mode: Mode }) {
  const reg = r.best.regression!;
  return (
    <Card className="min-w-0 p-5">
      <SectionTitle>{mode === "business" ? "How close the predictions are" : "Predicted vs actual"}</SectionTitle>
      <p className="mb-3 text-sm text-ink-2">
        {mode === "learn"
          ? `Rows grouped by their true ${r.target}; the line shows the average prediction for each group. A perfect model would predict exactly the true value. Typical error: ${fmtNum(reg.median_abs_error)}.`
          : `Typical error ${fmtNum(reg.median_abs_error)} (median), average ${fmtNum(reg.mae)}.`}
      </p>
      <BinnedLine
        chart={{
          type: "binned_line",
          x_column: `actual ${r.target}`,
          y_column: `predicted ${r.target}`,
          overall_y: null,
          points: reg.points.map((p) => ({ x: p.actual, x_min: p.actual, x_max: p.actual, y: p.predicted, n: p.n })),
        }}
      />
    </Card>
  );
}
