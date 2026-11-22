# Architecture

```mermaid
flowchart LR
    U[Browser<br/>React + TanStack Query] -- REST / SSE --> A[FastAPI<br/>app/]
    A --> J[Job runner<br/>thread pool]
    J --> E
    A --> E[Engine<br/>engine/ — pure Python]
    A --> S[(uploads/&lt;id&gt;/<br/>source file + session.json)]
    subgraph E [Engine]
      direction LR
      I[ingest] --> SC[schema] --> P[cleaning plan] --> C[apply] --> PR[profile + quality]
      PR --> EDA[EDA + insights] --> ML[baseline models]
      EDA --> CH[chat]
      P --> CG[codegen / notebook / report]
    end
```

The **engine** has no web code, so it can be tested on its own and used from a script
(`backend/scripts/run_engine.py`). The **API** owns sessions, background jobs and HTTP. The **UI** is a
static React build that the API serves in production.

## Engine modules (`backend/engine/`)

| Module | Responsibility |
|---|---|
| `ingest.py` | Reads CSV/TSV/Excel **as text**, with pandas' NA guessing switched off so `"None"` survives. Detects encoding and delimiter; removes empty rows and columns; cleans up headers. |
| `schema.py` | Works out each column's semantic type (ID, numeric continuous or discrete, binary, category, boolean, date, text, compound such as `126/83`, constant). Decides whether ambiguous tokens are missing values or real categories. Finds category variants (case/spacing, typos, swapped letters, generic extra words). Every decision records its evidence. |
| `operations.py` | Cleaning steps as objects. Each one can `apply()`, `explain()` itself (learn / analyst / business) and generate its own pandas code (`to_code()`). |
| `cleaner.py` | Builds the ordered plan (safe fixes on, risky ones offered as suggestions) and applies it. Step IDs are derived from what a step does, so a user's on/off choices survive restarts. |
| `profiler.py` | Per-column statistics, histograms, warnings and a 0–100 quality score (completeness, validity, consistency, uniqueness). |
| `eda.py` | One 0–1 relationship strength for every pair of columns: \|Pearson r\| for number × number, bias-corrected Cramér's V for category × category, correlation ratio η for number × category, each with a p-value. Suggests a target, ranks what relates to it, and prepares chart data. |
| `insights.py` | Turns statistics into ranked, specific findings ("91% of Salespersons have Insomnia vs 21% overall") in three voices. Tiny groups are never quoted as extremes. |
| `ml.py` | Leak-free sklearn `Pipeline`s, cross-validation that keeps identical rows in the same fold, a single-column leakage screen, baseline / linear / random forest / gradient boosting, permutation importance, and a confusion matrix or predicted-vs-actual. `ML_CORE` is executed by the engine **and** pasted into the exported script. |
| `chat.py` | Rule-based Q&A built from the dataset's own vocabulary (columns, unique words, category values). Extracts entities, picks an intent, runs pandas, and returns interpretation + answer + chart + code. |
| `codegen.py`, `notebook.py`, `report.py` | Cleaning script, runnable Jupyter notebook, and a self-contained HTML report (inline SVG, no scripts). |
| `narrative.py` | The shared plain-language summary used by the exports. |

## Reproducibility guarantees (enforced by tests)

- The generated cleaning script rebuilds the cleaned DataFrame **exactly** (`pd.testing.assert_frame_equal`).
- The generated training script reproduces every leaderboard score to within 1e-6.
- The exported notebook is executed cell by cell in all three modes and must match the app's data and scores.
- Chat answers' pandas code is executed and must reproduce the number in the answer.

## API (`backend/app/`)

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness |
| GET | `/api/samples` | Built-in demo datasets |
| POST | `/api/samples/{id}/sessions` | Start an analysis of a sample |
| POST | `/api/sessions` | Upload a file (multipart `file`, optional `sheet_name`) → 202 |
| GET | `/api/sessions/{id}` | Status, progress, quality score, warnings |
| GET | `/api/sessions/{id}/events` | Server-Sent Events: `progress` … then `done` / `failed` |
| GET | `/api/sessions/{id}/analysis` | Full result: schema, plan, log, profile, EDA, code |
| PATCH | `/api/sessions/{id}/plan/{op_id}` | `{"enabled": bool}`: switch a cleaning step on or off and re-run |
| POST | `/api/sessions/{id}/plan/reset` | Restore the default plan |
| PUT | `/api/sessions/{id}/target` | `{"auto": true}` or `{"column": "name" \| null}` |
| GET | `/api/sessions/{id}/relationship?a=&b=` | Statistic, chart data and an explanation for any two columns |
| POST | `/api/sessions/{id}/models` | Start training baseline models → 202 |
| GET | `/api/sessions/{id}/models` | Training status, progress and results (`stale` after target or cleaning changes) |
| GET | `/api/sessions/{id}/models/code` | Reproducible training script |
| POST | `/api/sessions/{id}/chat` | `{"question": "..."}` → interpretation, answer, chart/table, pandas code |
| GET | `/api/sessions/{id}/chat/suggestions` | Questions the assistant can answer for this dataset |
| GET | `/api/sessions/{id}/export/notebook?mode=` | Runnable Jupyter notebook |
| GET | `/api/sessions/{id}/export/report?mode=&download=` | Self-contained HTML report |
| GET | `/api/sessions/{id}/rows?stage=clean\|raw&offset&limit` | Paged data preview |
| GET | `/api/sessions/{id}/code` | Cleaning script |
| GET | `/api/sessions/{id}/download?format=csv\|xlsx` | Cleaned data |
| DELETE | `/api/sessions/{id}` | Delete a session and its files |

Interactive docs: `/docs` on a running server.

## Sessions and jobs

- A session is the uploaded file plus `session.json`, which holds the user's cleaning toggles and target choice.
  The analysis is deterministic, so after a restart it is simply recomputed when the session is next opened.
- Analyses and trainings run in a small thread pool. Progress is pushed to the browser over Server-Sent Events,
  with polling as a fallback.
- Sessions older than `SESSION_TTL_HOURS` are deleted at startup and periodically after that.

## Frontend (`frontend/`)

React 18, TypeScript, Vite 5, Tailwind 4 and TanStack Query.

- Hash routing (`#/s/<session>/<tab>`), so session links can be shared and no server rewrites are needed.
- Three explanation modes (Learn / Analyst / Business), and light and dark themes from the same design tokens.
- Charts are CSS or percentage-based SVG with no JavaScript measuring, so they fit any width. They follow a
  validated, colour-blind-safe categorical palette with legends and table views.
- An error boundary keeps one broken view from blanking the app.
