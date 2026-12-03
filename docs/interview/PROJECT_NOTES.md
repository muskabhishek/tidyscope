# Tidyscope: Complete Project Notes

These notes explain everything in the project: what it does, how each part works, why it was built that
way, and the numbers worth remembering. Read them before interviews; the matching question bank is in
[INTERVIEW_QA.md](INTERVIEW_QA.md).

---

## 1. The project in one minute (your elevator pitch)

**Tidyscope is a web app that does the first week of a data analyst's work automatically, and explains
every step.** You upload a CSV or Excel file and, in seconds, it:

1. **Explains what the data is about** in plain words, and suggests 10–15 questions that this specific dataset
   can answer. Every question has been checked before it's shown.
2. **Cleans the data** with a plan of steps you can review and switch off, each with its reason.
3. **Finds patterns**: relationships between columns, ranked insights with charts.
4. **Lets you filter everything** like a Superset dashboard, including click-to-filter on charts.
5. **Answers questions in plain English** and shows the exact **pandas and SQL** code behind each answer.
6. **Trains honest machine-learning baselines**, catches data leakage, and says so when a model is no better
   than guessing.
7. **Exports** a PowerPoint deck, a Jupyter notebook, an HTML report, cleaned CSV/Excel and Python scripts.

**What makes it different: there is no LLM / AI model reading the data.** Everything is rules and
statistics, so every number is explainable, repeatable and backed by code that tests run.

It explains everything in **three voices**: *Learn* (teaches the concept), *Analyst* (dense statistics and
code) and *Business* (plain takeaways for decision-makers).

**Tech stack:** Python (pandas, NumPy, SciPy, scikit-learn, RapidFuzz, python-pptx, nbformat, matplotlib),
FastAPI, React 18 + TypeScript + Vite + Tailwind + TanStack Query, Docker, GitHub Actions, Render.

---

## 2. The problem it solves

- Analysts spend most of their time on repetitive first steps: reading the file, fixing types, finding
  missing values and typos, basic charts, first questions. This is slow and easy to get wrong.
- Quick scripts make **silent mistakes**. For example, pandas turns the text `"None"` into a missing value
  by default, even when "None" means "no sleep disorder".
- Business users can't code, and data scientists don't trust black-box tools.
- AI chat tools can **make up numbers**. Tidyscope only shows numbers it actually computed, along with the code.

**Who it's for:**
- **Students and learners** (Learn mode teaches the reasoning).
- **Analysts and data scientists** (a fast, trustworthy first pass, plus code they can reuse).
- **Business users** (plain answers, filters and a ready-made PowerPoint).

---

## 3. Architecture overview

```
Browser (React)  ──REST / Server-Sent Events──▶  FastAPI (app/)
                                                   │
                                                   ├─ Job runner (thread pool): analyses and training run in the background
                                                   ├─ Session store: uploads/<id>/ (the file + session.json)
                                                   └─ Engine (engine/): pure Python, no web code
                                                        ingest → schema → cleaning plan → apply → profile + quality
                                                        → EDA → insights → description + questions
                                                        → chat (Ask) · filters/Explore · ML · exports
```

**Three layers, kept separate:**
1. **Engine** (`backend/engine/`) is all the data logic. It has no web code, so it can be tested on its own and
   used from a script.
2. **API** (`backend/app/`) handles HTTP, sessions, background jobs and progress events.
3. **UI** (`frontend/`) is a React single-page app. In production FastAPI serves its built files, so the whole
   app is **one Docker container**.

**Why this split?** It keeps the logic testable (most tests call the engine directly), lets the same engine
power exports and the API, and would make it easy to add a CLI or a different UI.

---

## 4. The analysis pipeline, step by step

### 4.1 Ingest (`ingest.py`)
- Reads CSV, TSV, TXT and Excel (`.xlsx`, `.xlsm`). The file limit is 100 MB in code (25 MB in the public container).
- **Everything is read as text, with pandas' automatic NA detection switched off.** This is the key design
  choice: the app, not pandas, decides what's missing.
- **Encoding detection:** tries `utf-8-sig`, `cp1252`, then `latin-1`.
- **Delimiter detection:** sniffs `,` `;` tab and `|`.
- Removes fully empty rows and columns and tidies the header names.

### 4.2 Schema inference (`schema.py`)
For every column it decides the **semantic type**: identifier, numeric (continuous or discrete), binary,
categorical, boolean, date, duration, free text, **compound** (like `126/83`) or constant.

- **Missing tokens:** `"", NA, N/A, null, ?, -, missing, #N/A…` are treated as missing.
- **Ambiguous tokens** (`None`, `nil`) are decided per column. In a categorical column where "None" is common
  (at least 2% of rows, or 5 or more rows), it's kept as a **real category** ("no disorder"). Otherwise it's missing.
- A type is accepted only if **95% of values parse** (90% for dates). Detection uses a sample of up to 5,000
  values for speed.
- Numbers with **currency signs** (`$ € £ ₹ ¥`), **thousands separators** (`1,200.50`) and **percent signs**
  are recognised and converted.
- **Compound values** like `126/83` (blood pressure) are detected with a regex and become two columns.
- **Identifier** columns are detected by name (`id`, `code`, `pincode`…) and by uniqueness. They're excluded
  from analysis.
- **Category variants** that should be merged:
  - **High confidence:** identical after normalising case, spacing and punctuation (`New York` vs `new york `).
  - **Medium:** typos, where the RapidFuzz similarity is at least 90% (`Bostn` → `Boston`), or swapped letters
    (anagrams).
  - **Medium or low:** one label is the other plus a generic word (`Normal Weight` → `Normal`).
  - **Safety rules:** never merge labels whose numbers differ (`Type 1` vs `Type 2`), or that differ by a short
    code (`A-Very Low Risk` vs `C-Very Low Risk`).
- **Every decision records its evidence** (human-readable reasons), which the UI shows.

### 4.3 Cleaning plan (`operations.py`, `cleaner.py`)
Cleaning is a list of **Operation objects**. Each one can:
- `apply()` itself to the data,
- `explain()` itself in the three voices,
- `to_code()`, which generates its own pandas code.

| Operation | Example |
|---|---|
| StripWhitespace | `" Boston "` → `"Boston"` |
| ReplaceWithMissing | `"?"`, `"N/A"` → missing |
| MergeCategories | `"Bostn"` → `"Boston"` |
| SplitCompound | `"126/83"` → Systolic BP = 126, Diastolic BP = 83 |
| ConvertType | text → number or date, removing `$`, `,` or `%` |
| ConvertDuration | `"11yrs 3mon"` → months |
| DeriveAge | date of birth + event date → age at that date |
| DropColumn | constant or empty columns |
| DropDuplicateRows | exact repeats |

- **Safe fixes are on by default. Risky ones are only *suggestions* (off)** that the user can turn on.
  High- and medium-confidence merges are applied automatically; low-confidence ones are only suggested.
- **Step IDs come from what the step does**, so a user's on/off choices survive a server restart.
- Turning a step on or off **re-runs the analysis** from that point.

### 4.4 Profiling and quality score (`profiler.py`)
- Per column: missing %, number of unique values, top values, histogram, mean/median/min/max, outlier bounds
  (IQR), warnings (such as high missing or high cardinality).
- **Quality score (0–100)**, a weighted average of four dimensions:
  - **Completeness** (30%): share of cells that aren't missing.
  - **Validity** (25%): share of cells that parse as their type.
  - **Consistency** (20%): no stray spaces, no category variants.
  - **Uniqueness** (25%): no duplicate rows (ignoring ID columns).
- **Grades:** A ≥ 90, B ≥ 80, C ≥ 70, D ≥ 60, otherwise F.
- **A file with any problem never shows 100.** It's capped at 99.9, so "perfect" is never shown falsely.

### 4.5 EDA: relationships between columns (`eda.py`)
Every pair of columns gets **one strength from 0 to 1**, so all pairs can share one heatmap:

| Pair type | Measure | Test |
|---|---|---|
| number × number | **\|Pearson r\|** (Spearman ρ kept as detail) | correlation test |
| category × category | **Cramér's V**, bias-corrected (Bergsma 2013) | chi-squared |
| number × category | **correlation ratio η (eta)** | one-way ANOVA |

- **Strength labels:** ≥ 0.5 strong, ≥ 0.3 moderate, ≥ 0.1 weak, otherwise negligible.
- **Limits for speed and sense:**
  - sample 50,000 rows on big files
  - skip categories with more than 50 labels
  - heatmap capped at 30 columns
  - at least 10 rows needed
- **Target suggestion**, a score from:
  - the column's name (`target`, `label`, `class`, `outcome` count most; outcome words like `default`,
    `churn`, `disorder`, `fraud` next; amounts like `price` or `salary` for regression)
  - being the last column
  - having 2–10 classes
  - a penalty for many missing values
  The user can override it.
- **Target analysis:** class balance or summary, and **drivers** (columns ranked by strength with the target).

### 4.6 Insights (`insights.py`)
- Turns statistics into **ranked, specific findings** in three voices, for example *"Among Salespersons, 91% have
  Insomnia, vs 21% overall."*
- **Rules:**
  - at most 15 insights, at most 2 per column (to keep variety)
  - pairs need strength ≥ 0.4, drivers ≥ 0.3, significance α = 0.01
  - near-duplicate pairs (≥ 0.9) are flagged as "carry the same information"
- **Tiny groups are never quoted as extremes.** Lift insights ignore groups smaller than max(10 rows, 5% of the
  data), and group-average comparisons ignore groups smaller than max(5 rows, 2%). This stops "100% of 2 people"
  from becoming a headline.
- **Lift insights** compare a group's rate with the overall rate (best_lift).
- Text comes from templates filled with real numbers, never generic filler.

### 4.7 Description and suggested questions (`describe.py`, `questions.py`)
- **Description:**
  - guesses what one row is (loans, people, orders, trips…) from keywords in the file and column names
  - groups the columns into themes (money, health, credit history, personal details, time, location…)
  - adds the outcome, the date span and a quality verdict
- **Questions:**
  1. **Templates** are filled with the dataset's own vocabulary: the target and its classes, numeric and
     category columns, the strongest drivers, the most striking finding and data issues.
  2. **Every question is run through the Ask engine** and kept only if it's answered with the intended
     *kind* of answer. A percentage-per-group question must come back as a `rate_by` answer, for example.
  3. Near-duplicate columns (strength ≥ 0.9, like Systolic vs Diastolic BP) and repeated questions are
     skipped. At most 15 questions are kept, grouped as outcome, compare, relationship, explore and quality.
- **Nothing is hard-coded per dataset.** A test checks that a brand-new file still gets working questions.

---

## 5. Ask: plain-English questions without an LLM (`chat.py`)

### How a question is understood
1. **The vocabulary is built from the data:** column names (and their words, singular and plural), category
   values, and number labels (like `loan_default 1`).
2. **Parsing:** the question is normalised and tokenised, then matched against the vocabulary, using
   **RapidFuzz** for small typos. It picks out:
   - columns
   - value filters (`nurses`, `Sleep Disorder Insomnia`)
   - numeric filters (`age over 40`)
   - an aggregation word (average, total, max…)
   - grouping words (`by`, `each`, `per`)
   - question words (`how many`, `what percentage`, `which`, `what affects`)
3. **An intent is chosen** by ordered rules:

| Intent | Example question |
|---|---|
| count | "How many nurses have insomnia?" |
| count_by | "How many records per Occupation?" |
| rate_by | "What percentage of each Occupation have Insomnia?" |
| group_aggregate | "Average sleep duration by occupation" |
| aggregate | "Average age of nurses" |
| top_values | "Most common occupation" |
| describe | "Distribution of age" |
| relationship | "Relationship between stress and sleep quality" |
| drivers | "What affects Sleep Disorder?" |
| outliers | "Outliers in heart rate" (IQR rule) |
| missing / duplicates / quality / overview / columns / models | data-level questions |
| unknown | "I couldn't match that", **never a guess** |

4. **The answer:** pandas computes it, and the reply contains:
   - *how the question was read* ("I read this as…")
   - the answer in three voices
   - a chart and a table
   - **pandas code and SQL**
   - follow-up suggestions

### Why rule-based?
- Numbers are always correct and reproducible; it can't make things up.
- It runs offline, instantly and for free, and data never leaves the server.
- Every answer can be tested: tests run the shown pandas code and compare the result.
- **Trade-off:** it understands fewer phrasings than an LLM, and follow-ups ("and for doctors?") aren't
  supported. That's why it says "I couldn't match that" instead of guessing.

### SQL (`sqlgen.py`)
- Every answer also includes **standard SQL** on a table called `data`:
  - double-quoted identifiers
  - `CASE` instead of `FILTER`
  - `PERCENTILE_CONT` for medians
  - `STDDEV_SAMP`
- It runs in **DuckDB and PostgreSQL**.
- **Every SQL query shown is executed in DuckDB in the tests and must match pandas.**
- `Where` builds WHERE conditions that match the pandas filters exactly, given the column types (for example,
  booleans compared as real booleans).
- **Why SQL:** analysts can paste it into their database or BI tool (Superset, Metabase, pgAdmin), and it's the
  basis of a future large-file mode that runs queries directly on big files.

---

## 6. Explore and dashboard filters (`filters.py`, `explore.py`)

Modelled on **Apache Superset's native filters**:

- **Filter kinds:**
  - **values** (pick labels): `{"column": "Region", "values": ["North", "South"]}`
  - **range** (numbers): `{"column": "Age", "min": 30, "max": 50}`
  - **dates**: `{"column": "Order Date", "min": "2025-03-01", "max": "2025-03-31"}`. The "to" day counts in full.
- All filters are **combined with AND**. Rows with a missing value in a filtered column are left out, the same
  way in pandas and SQL.
- **Each filter becomes three things at once:**
  - a pandas boolean **mask** (what the app computes with)
  - readable **pandas code**
  - a **SQL condition**
  Tests check all three keep **exactly the same rows**.
- **Ask with filters:** the engine creates a copy of itself over only the filtered rows (keeping the full
  vocabulary, and re-profiling the subset). Its SQL is wrapped as
  `WITH data AS (SELECT * FROM data WHERE …) <query>`. The CTE named `data` shadows the table, so any query runs
  on the filtered rows without being rewritten. Answers about the whole file (quality, overview) say
  "filters don't change this".
- **The Explore dashboard:**
  - **4 key numbers:** rows; the outcome rate (the smallest class with at least 5% of rows); the averages of the
    top numeric drivers. Each is compared with the whole file (▲/▼ points).
  - **Up to 8 charts:** the outcome first, then one event timeline (birth dates excluded), then the columns ranked
    by how strongly they drive the outcome, skipping near-copies.
  - The **timeline adapts**: per day for spans of 2 months or less, per month up to 3 years, otherwise per year.
- **Cross-filtering:** clicking a bar toggles that value as a filter. Clicking a month on the timeline filters to
  that month.
- **UX:** edits in the filter panel are a draft until **Apply** (like Superset), so nothing recomputes on every
  keystroke. Filters are kept per report in the browser tab (sessionStorage) and survive reloads.
- **Performance fix:** on the 233k-row loan file, a filter change took 5–6 s. A near-duplicate-column check was
  running once per column (36 times) instead of once, and each pair lookup scanned a list. After computing it
  once, indexing the pairs in a dictionary and caching the filter options, it takes **about 0.5 s**.

---

## 7. Machine learning (`ml.py`)

### What happens
1. **Feature selection:**
   - drop IDs, constants, dates and free text
   - **drop columns that are near-identical to the target** (strength ≥ 0.95: likely leakage)
2. **Train these models with cross-validation:**

| Classification | Regression |
|---|---|
| Baseline: always predict the most common class (DummyClassifier) | Baseline: always predict the mean (DummyRegressor) |
| Logistic regression (`class_weight="balanced"`) | Ridge regression (α = 1) |
| Random forest (100 trees, min leaf 2, `balanced_subsample`) | Random forest (100 trees) |
| HistGradientBoosting (`class_weight="balanced"`) | HistGradientBoosting |

3. **Metrics:**
   - classification: **balanced accuracy** (primary), accuracy, macro-F1
   - regression: **R²** (primary), MAE, RMSE
4. For the best model: **permutation importance on held-out folds**, plus a confusion matrix or
   predicted-vs-actual.
5. A reproducible **training script** is generated.

### The honesty features (great interview talking points)
- **No preprocessing leakage:** imputation, scaling and one-hot encoding live **inside an sklearn Pipeline**,
  so each CV fold learns them from its own training rows only.
- **Grouped cross-validation for duplicates:** identical rows get the same group ID (a hash of the row), and
  `StratifiedGroupKFold` keeps them in the same fold. Otherwise a model is tested on rows it memorised in
  training. When duplicates exist, the app also shows the **"naive" score** you'd get with ordinary KFold, to
  show how inflated it would be.
- **Leakage screen:** each column alone is scored with a shallow tree (on at most 5,000 rows, 3 folds). A
  column that predicts the target almost perfectly (≥ 0.98) on its own is flagged and excluded. Example: the
  synthetic retail file's planted "Refund Amount" predicts "Returned" 100%, because a refund only exists after a
  return.
- **Class weighting** for imbalanced targets (like 22% loan defaults). Without it, models "win" by always
  predicting "no default".
- **Balanced accuracy, not accuracy.** On retail, the best model has 77% accuracy, which is *lower* than the
  baseline's 81%, yet its balanced accuracy is 63% vs 50%. Plain accuracy rewards ignoring the rare class; the
  app explains this.
- **It says so when a model doesn't beat the baseline.**
- **Limits for speed:** at most 20,000 rows for ML (sampled), at most 5 folds, and fewer if a class is tiny.
  Permutation importance uses 3 folds and up to 2,000 rows.
- **Reproducible:** the model-building code (`ML_CORE`) is **executed by the engine and pasted word for word
  into the exported script**, so the script reproduces every leaderboard score to within 1e-6 (tested).

---

## 8. Exports
| Export | How | Guarantee |
|---|---|---|
| **Cleaning script** (`codegen.py`) | Each operation's `to_code()` | Rebuilds the cleaned DataFrame **exactly** (`assert_frame_equal` in tests) |
| **Training script** | `ML_CORE` + chosen features | Reproduces scores within 1e-6 |
| **Jupyter notebook** (`notebook.py`, nbformat) | Markdown in the chosen voice + code cells | Executed cell by cell in all 3 modes in tests |
| **HTML report** (`report.py`) | Self-contained page, inline SVG charts, **no scripts** | Served with a `default-src 'none'` security policy; all text HTML-escaped |
| **PowerPoint deck** (`deck.py`, python-pptx) | 16:9: title, executive summary, data, preparation, one slide per finding, drivers, best model, importance, next steps, appendix | **Native editable charts**, **action titles** (the conclusion, not the topic), **speaker notes**; leaky columns are never shown as findings |
| Cleaned data | CSV / Excel download | n/a |

---

## 9. Backend: the API server (`backend/app/`)

- **FastAPI.**
  - Uploads return **202 Accepted**, and the analysis runs in the **background thread pool** (`JobRunner`).
  - **Progress is pushed with Server-Sent Events** (`/events`), with polling as a fallback.
- **Sessions** (`SessionStore`):
  - Each session is a random 32-hex-character ID with a folder holding the uploaded file and `session.json` (the
    user's toggles and target choice).
  - Up to 20 sessions are kept in memory, least recently used first out.
  - The analysis is **deterministic**, so after a restart it's simply recomputed from the file and the choices.
  - **Sessions expire** after `SESSION_TTL_HOURS` (24 by default, 6 on Render); cleanup runs at startup and
    periodically.
- **Caching:**
  - the Ask engine is cached per (analysis result, model result)
  - the suggested questions and filter options are computed once
  - the last filtered sub-engine is reused while the filters stay the same
- **Errors:**
  - 404 for unknown sessions (IDs are validated with a regex)
  - 409 while the analysis is still running
  - 422 with a readable message for bad input (bad filters, too-long questions)
  - a catch-all 404 for unknown `/api` paths
- **Main endpoints:**
  - upload or sample session
  - status and events
  - analysis
  - plan toggle and reset
  - target choice
  - relationship
  - models (start, status, code)
  - chat
  - questions
  - filters
  - explore
  - rows (with filters)
  - exports (notebook, report, deck, code, CSV/Excel)
  - delete

---

## 10. Frontend (`frontend/`)

- **React 18 + TypeScript + Vite + Tailwind CSS 4 + TanStack Query** (server state, caching, background refetch).
- **Layout:** a left sidebar with Overview → Ask → Explore → Insights → Models (called "Prediction" in Business
  mode) → Data. On phones it becomes a horizontal scroll row. The filter panel sits under the menu.
- **Data hub:** Health & fixes (quality, findings, cleaning plan), Columns, Preview (original vs cleaned) and
  Code. It combines what used to be 4 separate tabs.
- **Hash routing** (`#/s/<id>/<section>/<sub>`): shareable links with no server rewrites. Old links are mapped to
  the new sections.
- **Handing a question from the Overview to Ask:** the question is stored in sessionStorage and Ask answers it on
  arrival, exactly once (a ref guard protects against React's double effects in development).
- **Three modes** (Learn/Analyst/Business) and **light/dark themes** from the same design tokens.
- **Charts** are CSS/SVG with no JavaScript measuring, so they fit any width. They use a colour-blind-safe palette.
- An **error boundary** stops one broken view from blanking the app.
- **Security:** the UI is served with a strict Content-Security-Policy (`script-src 'self'`, no inline scripts).

---

## 11. Testing and quality

- **172 backend tests** (pytest) in 15 files, plus **18 frontend unit tests** (Vitest).
- **What the tests prove:**
  - the generated cleaning script rebuilds the cleaned data exactly
  - the training script reproduces scores (within 1e-6)
  - the notebook runs cell by cell in all three modes
  - every pandas snippet in Ask reproduces its number
  - **every SQL query matches pandas** (run in DuckDB)
  - every suggested question is answered with the intended kind of answer, including on an unseen file
  - filters keep the same rows in the pandas mask, the shown pandas code and SQL
  - planted problems in the synthetic dataset (typos, placeholders, leakage) are detected
  - real-world files (messy encodings, Indian loan data) work end to end
  - API behaviour: status codes, errors, sessions
- **Browser checks** with Playwright (Edge, headless): navigation, question click-through, filters,
  cross-filtering, phone layout with no sideways overflow, no console errors.
- **CI (GitHub Actions)** on every push: backend tests, frontend tests and build, and a Docker build with a
  smoke test.

---

## 12. Deployment and operations

- **One multi-stage Docker image:**
  1. a Node stage builds the frontend
  2. a Python stage runs FastAPI, which serves both the API and the static UI
  3. it runs as a **non-root** user
- **Render blueprint** (`render.yaml`): free plan, `MAX_UPLOAD_MB=25`, `SESSION_TTL_HOURS=6`, `WORKER_THREADS=1`,
  `MAX_SESSIONS_IN_MEMORY=8`, health check at `/api/health`.
- **Free-plan limits:** 512 MB of memory, it sleeps after about 15 minutes idle (the first request then takes
  30–60 s), and its disk is temporary (fine, because uploads are temporary anyway).
- **Configuration through environment variables** (port, upload size, TTL, threads, CORS, data folder).
- **Security for a public demo:**
  - non-root container
  - size limits
  - random IDs (the user's file name is never used as a path)
  - TTL deletion
  - strict CSP
  - escaped HTML
  - no authentication (anyone with a session link can open that session), so the demo should say "don't upload
    sensitive data"

---

## 13. Datasets used to demonstrate it

| Dataset | Size | What it shows |
|---|---|---|
| **Sleep Health & Lifestyle** (Kaggle) | 374 rows × 13 columns | `"None"` kept as a category, `126/83` split, `Normal Weight` merged into `Normal`, 65% duplicate rows flagged, quality 84/100 (B). Insight: Salespersons 91% insomnia vs 21% overall. |
| **Synthetic messy retail** (made by `make_demo_dataset.py`) | 605 rows (600 after removing duplicates) × 13 columns | Planted problems: typos, placeholders, `$1,200.50`, `10%`, duplicates, and a **leaky "Refund Amount"** column that the leakage screen catches |
| **Indian vehicle-loan default** (L&T-style data) | **233,154 loans × 41 columns**, ~42 MB | Analysed in about 30 s. Default rate 21.7%. Filters: LTV ≥ 85 → 26.3%; plus a recent delinquency → **30.9%**; salaried + LTV ≤ 60 + top credit score → **9.5%** (a 3× difference). Credit-score groups: M-Very High Risk 30% vs B-Very Low Risk 13%. Date of birth → **age at disbursal** derived automatically. |

---

## 14. Key design decisions and trade-offs

| Decision | Why | Trade-off |
|---|---|---|
| No LLM; rules + statistics | Trustworthy, explainable, free, offline, testable | Understands fewer phrasings; no follow-up questions |
| Read everything as text first | Keeps information ("None" as a category); the app decides types with evidence | A slightly slower first pass |
| Risky cleaning only suggested | The user stays in control; no silent data changes | The user has to review suggestions |
| One 0–1 strength scale | Compare all column pairs on one heatmap | Different statistics behind the same scale need explaining |
| Grouped CV + Pipelines | Honest scores; no leakage | Lower (realistic) scores than naive tutorials |
| Sampling (50k EDA / 20k ML) | Speed and memory on free hosting | Very rare patterns could be missed |
| Generated code executed in tests | The code shown is guaranteed to be right | More test code to maintain |
| One container, no database | Simple to deploy and run | Sessions are temporary; no user accounts |
| SQL alongside pandas | Fits BI tools and databases; a step towards big files | Every intent needs SQL kept in step |
| Filters as a draft + Apply | Matches Superset; avoids recomputing on every keystroke | One extra click |

---

## 15. Limitations and what I'd build next

**Current limitations:**
- no time-series forecasting
- no follow-up questions in Ask
- filters don't change Insights or Models
- in-memory analysis with sampling, so a 1.9 GB file isn't supported yet
- no user accounts

**Roadmap ideas:**
1. **A large-file mode with DuckDB:** query the file without loading it into memory, reusing the existing SQL
   generator. This would handle the 1.9 GB NYC taxi file.
2. **Optional AI help in Ask:** a small local model (via Ollama) that only *translates* a messy question into a
   structured instruction for the existing engine, so numbers are still computed transparently. The host would
   be chosen by a setting (local model on a laptop, an API or off on the server).
3. Saved dashboards and shareable filter links; charts by any column in Explore.
4. Time-series analysis (trends, seasonality) and a model for dates.
5. User accounts and saved projects; a database connection (Postgres) as a data source.
6. SHAP explanations for individual predictions; hyperparameter tuning; model export.

---

## 16. Numbers worth remembering

| Fact | Value |
|---|---|
| Backend tests / frontend tests | 172 / 18 |
| Quality score weights | completeness 30, validity 25, consistency 20, uniqueness 25 |
| Type detection threshold | 95% parse (dates 90%) |
| Strength labels | 0.1 weak, 0.3 moderate, 0.5 strong |
| Insight thresholds | pair ≥ 0.4, driver ≥ 0.3, α = 0.01, max 15 |
| Leakage thresholds | driver strength ≥ 0.95 (pre-filter), single-column score ≥ 0.98 (screen) |
| ML limits | 20k rows, 5 folds, 4 models + a baseline |
| EDA sample | 50k rows; categories ≤ 50 labels |
| Suggested questions | 10–15, all verified |
| Explore | 4 key numbers, up to 8 charts, ~0.5 s per filter change on 233k rows |
| Loan dataset | 233,154 rows analysed in ~30 s |
| Upload limit | 100 MB local, 25 MB on Render |
