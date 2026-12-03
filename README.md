# Tidyscope

**Upload a CSV or Excel file and get the first week of a data scientist's work, explained.**

Tidyscope tells you what your data is about and which questions it can answer. It cleans the data with steps
you can review and undo, finds the patterns that matter, lets you slice everything with dashboard filters,
trains honest baseline models and answers questions in plain English. Every answer comes with the exact pandas
and SQL code behind it. There is **no LLM**: every decision is a transparent rule or statistical test, and each
one shows its reasoning.

<!-- Live demo: add the public URL here once it is deployed (see docs/DEPLOY.md) -->

![Overview](docs/screenshots/overview.png)

---

## Why it's different

- **It starts with the questions, not the code.** The first screen explains the data in plain words: what each
  row is, what the columns cover, the outcome and how clean the data is. Below that are **10–15 questions this
  specific dataset can answer**. Every one has been run and checked before it's shown, so a click always gives
  a real answer. Nothing is hard-coded per dataset, so a file it has never seen gets its own questions.
- **It catches the traps a quick script misses.** On the Kaggle *Sleep Health* dataset it:
  - keeps `"None"` as a real category ("no sleep disorder"), which pandas would silently turn into a missing value
  - splits `"126/83"` into systolic and diastolic blood pressure
  - merges `"Normal Weight"` into `"Normal"`
  - flags that **65% of the rows are duplicates**
- **Its machine learning is honest.**
  - Preprocessing is learned inside each cross-validation fold.
  - Duplicate rows are kept together so the model is never graded on rows it memorised.
  - Classes are weighted so a rare outcome isn't ignored.
  - A leakage screen drops columns that predict the target suspiciously well on their own.
  - When a model doesn't beat guessing, the app says so.
- **One analysis, three audiences.** Every explanation exists in a *Learn* voice (teaches the concept), an
  *Analyst* voice (dense statistics and code) and a *Business* voice (plain takeaways).
- **Everything is reproducible.** Tests run the generated code and compare it with what the app shows: the
  pandas code against the answers, the SQL against pandas (in DuckDB), and the exported scripts and notebook
  against the app's own results.

## What you get

| | |
|---|---|
| **What this data is about + questions it can answer.** A plain-words summary, key numbers and verified questions. Click one to get the answer. | ![Overview](docs/screenshots/overview.png) |
| **Ask in plain English.** "What percentage of each Occupation have Insomnia?" gives the answer, a chart, a table and the **pandas and SQL** code, ready to copy. | ![Ask](docs/screenshots/ask.png) |
| **Explore with dashboard filters.** Like Superset's filter bar: filter by categories, number ranges or dates, and the key numbers and charts update together, each compared with the whole file. **Click any bar to filter by it.** The same filters apply to Ask (its code includes them) and the data preview. | ![Explore](docs/screenshots/explore.png) |
| **Timelines and cross-filtering.** Dates become a timeline; clicking a month filters to it. | ![Explore timeline](docs/screenshots/explore-timeline.png) |
| **Insights.** Ranked, specific findings with charts: *"Among Salespersons, 91% have Insomnia, vs 21% overall."* | ![Insights](docs/screenshots/insights.png) |
| **Relationship map.** One 0–1 strength scale across numbers and categories; click any pair to explore it. | ![Relationships](docs/screenshots/relationships-dark.png) |
| **Baseline models.** Leaderboard, honest-vs-naive score, feature importance, confusion matrix. | ![Models](docs/screenshots/models.png) |
| **Leakage detection.** A planted "refund amount" column is caught and excluded, with the reason. | ![Leakage](docs/screenshots/models-leakage.png) |
| **Data health and cleaning plan.** A quality score, the issues found, and every cleaning step explained, with a confidence level and an on/off switch. Risky changes are only suggested. | ![Cleaning](docs/screenshots/cleaning.png) |

**PowerPoint deck for your manager.** One click builds a 16:9 presentation:
- an executive summary
- data quality, and what was fixed
- one slide per key finding, with an action title
- what drives the outcome
- **which model works best** (comparison chart and table, plus importance and a confusion matrix)
- recommended next steps
- an appendix

Charts are **native, editable PowerPoint charts**, and every slide has speaker notes. Leaky columns are never
presented as findings or recommendations.

Plus:
- per-column profiles and a preview of the original vs the cleaned data
- light and dark themes, and a layout that works on phones
- exports: a runnable **Jupyter notebook**, a self-contained **HTML/PDF report**, cleaned **CSV/Excel** and
  **Python scripts**

## Try it

**With Docker** (one container serves the API and the UI):

```bash
docker compose up --build
# open http://localhost:8000 and click "Analyse" on a sample dataset
```

**For development** (hot reload; two terminals):

```bash
# backend: Python 3.12
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt   # macOS/Linux: .venv/bin/python
.venv/Scripts/python -m uvicorn app.main:app --reload          # http://127.0.0.1:8000/docs

# frontend: Node 20+
cd frontend
npm install
npm run dev                                                    # http://localhost:5173
```

> Windows: `--reload` stops the old server with Ctrl+C, so run it in a normal terminal window.

Two sample datasets are built in:
- [Sleep Health & Lifestyle](https://www.kaggle.com/datasets/uom190346a/sleep-health-and-lifestyle-dataset) (Kaggle)
- a **synthetic** messy retail file whose problems were planted on purpose, generated by
  `backend/scripts/make_demo_dataset.py`

## How it works

```mermaid
flowchart LR
    F[CSV / Excel] --> I[Ingest<br/>read as text] --> S[Schema<br/>semantic types + evidence]
    S --> P[Cleaning plan<br/>toggleable steps] --> C[Clean data]
    C --> Q[Profile +<br/>quality score] --> E[EDA +<br/>ranked insights] --> M[Baseline models]
    C --> D[Description +<br/>verified questions]
    C --> X2[Filters → Explore dashboard]
    E --> A[Rule-based Ask<br/>pandas + SQL]
    X2 --> A
    P & E & M --> X[Exports: deck, notebook, report, scripts]
```

**How the suggested questions work on any file:**
1. The app reads the file's own vocabulary: column names, the values in each column, which column is the
   outcome, and which columns are numbers, categories or dates.
2. It fills question templates with those words, using the strongest drivers and relationships first and
   skipping near-duplicate columns.
3. It runs every question through the Ask engine and keeps it only if it's answered with the right kind of
   answer. A "percentage per group" question must return percentages per group, for example.

**How filters work:** each filter becomes a pandas mask (what the app computes with), plus readable pandas code
and a standard SQL condition (what you see). Ask wraps its SQL as `WITH data AS (SELECT * FROM data WHERE …)`,
so every query runs on the filtered rows. Tests check that pandas and SQL keep exactly the same rows.

| Layer | Stack |
|---|---|
| Engine | pandas, NumPy, SciPy, scikit-learn, RapidFuzz, matplotlib, nbformat, python-pptx (pure Python, no web code) |
| API | FastAPI, background thread pool, Server-Sent Events for live progress |
| UI | React 18, TypeScript, Vite, Tailwind CSS, TanStack Query |
| Ops | Multi-stage Docker image (non-root), GitHub Actions CI, Render blueprint |

The module-by-module design, reproducibility guarantees and full API reference are in
**[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**.

## Tests

```bash
cd backend && .venv/Scripts/python -m pytest -q     # 172 tests: engine, statistics, ML, chat, SQL, filters, API, exports
cd frontend && npm test                             # unit tests for formatting, summaries, colour scales
```

Highlights:
- generated pandas code is executed and compared with the app's output
- every SQL query shown in Ask is run in DuckDB and must match pandas
- every suggested question must be answered by Ask with the intended kind of answer, including on a file the
  app has never seen
- filters must keep the same rows in pandas, the shown pandas code and SQL
- the notebook is run cell by cell in all three modes
- planted problems in the synthetic dataset (typos, placeholders, leakage) must be detected

CI runs the backend tests, the frontend tests and build, and a Docker smoke test on every push
(`.github/workflows/ci.yml`).

## Deploy

The image runs anywhere containers do. See **[docs/DEPLOY.md](docs/DEPLOY.md)** for Render (blueprint
included), Hugging Face Spaces, configuration variables and security notes.

## Project layout

```
backend/
  engine/      analysis engine (ingest → schema → clean → profile → EDA → ML → describe/questions → chat → filters → exports)
  app/         FastAPI app: routes, sessions, background jobs, config
  tests/       pytest suite
  scripts/     CLI runner, demo-dataset generator
frontend/      React app (src/components/report/* = one file per section)
data/samples/  built-in datasets
docs/          architecture, deployment, screenshots
```

## Limitations

- Dates are detected, cleaned, filtered and shown as a timeline, but there is no forecasting or time-series modelling yet.
- Ask answers one question at a time; follow-ups like "and for doctors?" aren't supported.
- Filters apply to Explore, Ask and the data preview. Insights, relationships and models always describe the whole file.
- Analyses run in memory and large files are sampled for EDA and modelling (50k and 20k rows). The default upload
  limit is 25 MB in the container.
- There are no user accounts: anyone with a session link can open that session.
