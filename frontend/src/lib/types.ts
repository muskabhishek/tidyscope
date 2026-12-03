// Mirrors the JSON returned by the FastAPI backend (backend/app/api.py).

export type Mode = "learn" | "analyst" | "business";
export type Level = "info" | "warning" | "critical";
export type Status = "queued" | "running" | "ready" | "error";

export interface Warning {
  level: Level;
  code: string;
  message: string;
}

export interface Quality {
  score: number;
  grade: "A" | "B" | "C" | "D" | "F";
  dimensions: { completeness: number; validity: number; consistency: number; uniqueness: number };
  details: { missing_cells: number; invalid_cells: number; inconsistent_cells: number; duplicate_rows: number };
}

export interface SessionSummary {
  id: string;
  filename: string;
  sheet_name: string | null;
  created_at: number;
  status: Status;
  stage: string | null;
  message: string;
  progress: number;
  error: string | null;
  n_rows?: number;
  n_columns?: number;
  clean_shape?: [number, number];
  quality?: Quality;
  warnings?: Warning[];
}

export interface Meta {
  filename: string;
  file_type: "csv" | "excel";
  size_bytes: number;
  n_rows: number;
  n_columns: number;
  encoding: string | null;
  delimiter: string | null;
  sheet_name: string | null;
  sheet_names: string[];
  renamed_columns: Record<string, string>;
  empty_rows_removed: number;
  empty_columns_removed: string[];
  notes: string[];
}

export interface PlanStep {
  op_id: string;
  kind: string;
  title: string;
  column: string | null;
  reason: string;
  confidence: "high" | "medium" | "low";
  enabled: boolean;
  explanation: Record<Mode, string>;
  code: string;
}

export interface LogEntry {
  op_id: string;
  title: string;
  status: "applied" | "skipped" | "error";
  stats: Record<string, number>;
  error: string | null;
}

export interface ColumnSchema {
  name: string;
  semantic_type: string;
  target_dtype: string;
  role: "feature" | "identifier" | "constant";
  n_rows: number;
  n_values: number;
  n_unique: number;
  missing_count: number;
  evidence: string[];
}

export interface TopValue {
  value: string;
  count: number;
  pct: number;
}

export interface ColumnProfile {
  name: string;
  dtype: string;
  semantic_type: string;
  role: string;
  count: number;
  missing: number;
  missing_pct: number;
  unique: number;
  warnings: Warning[];
  summary?: string;
  // numeric
  mean?: number | null;
  std?: number | null;
  min?: number | string | null;
  p25?: number | null;
  median?: number | null;
  p75?: number | null;
  max?: number | string | null;
  skew?: number | null;
  outliers_iqr?: number;
  histogram?: { counts: number[]; edges: number[] };
  // categorical
  top_values?: TopValue[];
  n_rare_labels?: number;
  other_count?: number;
  imbalance_ratio?: number | null;
  // datetime / text
  range_days?: number;
  avg_length?: number;
}

export interface Profile {
  n_rows: number;
  n_columns: number;
  memory_bytes: number;
  missing_cells: number;
  missing_pct: number;
  duplicate_rows: number;
  duplicate_rows_ignoring_ids: number;
  identifier_columns: string[];
  type_counts: Record<string, number>;
  warnings: Warning[];
  columns: Record<string, ColumnProfile>;
}

export interface Analysis {
  session: SessionSummary;
  meta: Meta;
  quality: Quality;
  schema: Record<string, ColumnSchema>;
  plan: PlanStep[];
  log: LogEntry[];
  profile: Profile;
  eda: Eda;
  about: About;
  code: string;
}

/** Plain-language "what is this data about", built from the data's own columns (backend/engine/describe.py). */
export interface About {
  about: Record<Mode, string>;
  entity: string;
  themes: { name: string; columns: string[] }[];
}

/** A question about this dataset that the Ask engine has verified it can answer. */
export interface SuggestedQuestion {
  question: string;
  category: "outcome" | "compare" | "relationship" | "explore" | "quality";
  intent: string;
}

export interface Rows {
  stage: "raw" | "clean";
  total: number;
  offset: number;
  columns: string[];
  dtypes: Record<string, string>;
  index: number[];
  rows: unknown[][];
}

export interface Sample {
  id: string;
  title: string;
  description: string;
  source: string | null;
  size_bytes: number;
}

// ------------------------------------------------------------------ EDA
export type Measure = "pearson" | "cramers_v" | "eta";

export interface PairStat {
  measure: Measure;
  value: number;
  signed?: number;
  spearman?: number;
  p_value: number | null;
  n: number;
  strength: "strong" | "moderate" | "weak" | "negligible";
}

export interface GroupStatsChart {
  type: "group_stats";
  value_column: string;
  group_column: string;
  overall_mean: number | null;
  groups: { group: string; n: number; mean: number | null; median: number | null; q1: number | null; q3: number | null; min: number | null; max: number | null }[];
}

export interface StackedShareChart {
  type: "stacked_share";
  row_column: string;
  series_column: string;
  series: string[];
  overall: (number | null)[];
  rows: { row: string; n: number; shares: (number | null)[] }[];
}

export interface BinnedLineChart {
  type: "binned_line";
  x_column: string;
  y_column: string;
  overall_y: number | null;
  points: { x: number; x_min: number; x_max: number; y: number; n: number }[];
}

export interface StrengthBarsChart {
  type: "strength_bars";
  target: string;
  bars: { column: string; value: number; measure: Measure; strength: string }[];
}

export interface ClassBalanceChart {
  type: "class_balance";
  column: string;
  classes: TopValue[];
}

export type Chart = GroupStatsChart | StackedShareChart | BinnedLineChart | StrengthBarsChart | ClassBalanceChart;

export interface Insight {
  id: string;
  kind: string;
  score: number;
  columns: string[];
  title: Record<Mode, string>;
  body: Record<Mode, string>;
  stat: Partial<PairStat> | null;
  chart: Chart | null;
}

export interface Driver extends PairStat {
  column: string;
  kind: "numeric" | "categorical";
  chart: Chart;
}

export interface TargetAnalysis {
  column: string;
  problem_type: "classification" | "regression";
  n: number;
  missing: number;
  classes?: TopValue[];
  majority_share?: number;
  minority_share?: number;
  summary?: { mean: number; median: number; std: number; min: number; max: number };
  drivers: Driver[];
}

export interface Eda {
  target: {
    column: string | null;
    mode: "auto" | "user" | "none";
    candidates: { column: string; score: number; kind: string; reasons: string[] }[];
    analysis: TargetAnalysis | null;
  };
  associations: {
    columns: string[];
    kinds: ("numeric" | "categorical")[];
    matrix: (number | null)[][];
    pairs: (PairStat & { a: string; b: string })[];
    truncated: boolean;
  };
  skipped_columns: Record<string, string>;
  sampled: boolean;
  notes: string[];
  caveats: string[];
  insights: Insight[];
}

export interface PairExplanation {
  a: string;
  b: string;
  stat: Partial<PairStat> | null;
  chart: Chart | null;
  title: Record<Mode, string> | null;
  body: Record<Mode, string> | null;
}

// ------------------------------------------------------------------ models
export interface ModelScore {
  mean: number | null;
  std: number | null;
  folds: (number | null)[];
}

export interface LeaderboardRow {
  model: string;
  label: string;
  description: string;
  is_baseline: boolean;
  is_best: boolean;
  seconds: number;
  scores: Record<string, ModelScore>;
}

export interface MetricInfo {
  key: string;
  label: string;
  higher_is_better: boolean;
  primary?: boolean;
}

export interface ModelResult {
  target: string;
  problem_type: "classification" | "regression";
  n_rows: number;
  sampled: boolean;
  features: { column: string; kind: "numeric" | "categorical" }[];
  excluded: { column: string; reason: string }[];
  evaluation: { method: string; folds: number; unique_rows: number; duplicate_rows: number };
  metrics: MetricInfo[];
  primary_metric: string;
  leaderboard: LeaderboardRow[];
  best: {
    model: string;
    label: string;
    leaky_score: number | null;
    importance: { column: string; mean: number | null; std: number | null }[];
    confusion?: { labels: string[]; matrix: number[][] };
    per_class?: { label: string; support: number; recall: number | null; precision: number | null }[];
    regression?: { points: { actual: number; predicted: number; n: number }[]; mae: number; median_abs_error: number };
  };
  notes: string[];
  summary: Record<Mode, string>;
}

export interface ModelState {
  status: "idle" | "running" | "ready" | "error";
  message: string;
  progress: number;
  error: string | null;
  stale: boolean;
  result: ModelResult | null;
}

// ------------------------------------------------------------------ chat
export interface HistogramChart {
  type: "histogram";
  column: string;
  counts: number[];
  edges: number[];
}

export interface ValueBarsChart {
  type: "value_bars";
  label: string;
  items: { label: string; value: number; n: number }[];
}

export interface ChatAnswer {
  intent: string;
  ok: boolean;
  understood: string;
  answer: Record<Mode, string>;
  chart: Chart | HistogramChart | ValueBarsChart | null;
  table: { columns: string[]; rows: (string | number)[][] } | null;
  /** set when the answer used only the rows passing the dashboard filters */
  filters?: string;
  code: string | null;
  /** Equivalent SQL over a table named `data` (standard SQL: DuckDB / PostgreSQL). */
  sql: string | null;
  suggestions: string[];
}

// ------------------------------------------------------------------ dashboard filters
/** A dashboard filter: `values` keeps those labels; `min`/`max` keep a number or date (YYYY-MM-DD) range. */
export interface Filter {
  column: string;
  values?: string[];
  min?: number | string | null;
  max?: number | string | null;
}

export interface FilterOption {
  column: string;
  kind: "values" | "range" | "dates";
  semantic_type: string;
  values?: { value: string; count: number }[];
  min?: number | string;
  max?: number | string;
  integer?: boolean;
}

export interface DashboardPanel {
  column: string;
  kind: "values" | "range" | "dates";
  chart: ClassBalanceChart | HistogramChart | ValueBarsChart | null;
  summary: string;
  more?: number;
  is_target: boolean;
}

export interface Dashboard {
  n: number;
  total: number;
  filters: string;
  kpis: { label: string; value: number | null; overall: number | null; unit: "rows" | "%" | null }[];
  panels: DashboardPanel[];
}
