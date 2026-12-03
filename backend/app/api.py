"""HTTP routes."""

from __future__ import annotations

import asyncio
import io
import json
import re
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel

from engine.eda import AUTO
from engine.ingest import SUPPORTED_EXTENSIONS

from .jobs import JobRunner, reset_plan, set_step_enabled, set_target
from .store import ERROR, READY, Session, SessionStore

router = APIRouter(prefix="/api")

SESSION_ID = r"^[0-9a-f]{32}$"
UPLOAD_CHUNK = 1024 * 1024

SAMPLE_INFO = {
    "sleep_health.csv": {
        "title": "Sleep Health & Lifestyle",
        "description": "374 people: sleep duration & quality, stress, activity, BMI, blood pressure and sleep disorders.",
        "source": "https://www.kaggle.com/datasets/uom190346a/sleep-health-and-lifestyle-dataset",
    },
    "retail_orders_messy.csv": {
        "title": "Messy retail orders (synthetic)",
        "description": "605 made-up orders with planted problems — currency strings, typos, missing-value "
        "placeholders, duplicates and a leaky column — to show what the cleaning and modelling catch.",
        "source": None,
    },
}


# --------------------------------------------------------------------------- #
# Dependencies
# --------------------------------------------------------------------------- #
def get_store(request: Request) -> SessionStore:
    return request.app.state.store


def get_jobs(request: Request) -> JobRunner:
    return request.app.state.jobs


Store = Annotated[SessionStore, Depends(get_store)]
Jobs = Annotated[JobRunner, Depends(get_jobs)]


def get_session(
    session_id: str,
    store: Store,
    jobs: Jobs,
) -> Session:
    if not re.match(SESSION_ID, session_id):
        raise HTTPException(404, "Session not found.")
    session = store.get(session_id)
    if session is None:
        raise HTTPException(404, "Session not found.")
    if session.result is None and session.status != ERROR:
        jobs.submit(session)  # e.g. reloaded from disk after a restart
    return session


SessionDep = Annotated[Session, Depends(get_session)]


def ready(session: Session) -> Session:
    if session.status == ERROR:
        raise HTTPException(422, session.error or "Analysis failed.")
    if session.status != READY or session.result is None:
        raise HTTPException(409, "Analysis is still running.")
    return session


# --------------------------------------------------------------------------- #
# Health & samples
# --------------------------------------------------------------------------- #
@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/limits")
def limits(request: Request) -> dict:
    """Limits the UI should show and check before uploading (they differ between local and hosted setups)."""
    return {"max_upload_mb": request.app.state.settings.max_upload_mb}


def _samples(request: Request) -> dict[str, Path]:
    folder: Path = request.app.state.settings.samples_dir
    if not folder.exists():
        return {}
    return {p.name: p for p in sorted(folder.iterdir()) if p.suffix.lower() in SUPPORTED_EXTENSIONS}


@router.get("/samples")
def list_samples(request: Request) -> list[dict]:
    out = []
    for name, path in _samples(request).items():
        info = SAMPLE_INFO.get(name, {})
        out.append(
            {
                "id": name,
                "title": info.get("title", path.stem.replace("_", " ").title()),
                "description": info.get("description", ""),
                "source": info.get("source"),
                "size_bytes": path.stat().st_size,
            }
        )
    return out


@router.post("/samples/{sample_id}/sessions", status_code=202)
def create_sample_session(sample_id: str, request: Request, store: Store, jobs: Jobs) -> dict:
    path = _samples(request).get(sample_id)  # whitelist lookup — no path traversal
    if path is None:
        raise HTTPException(404, "Sample not found.")
    session = store.create(path.read_bytes(), filename=path.name)
    jobs.submit(session)
    return session.summary()


# --------------------------------------------------------------------------- #
# Sessions
# --------------------------------------------------------------------------- #
@router.post("/sessions", status_code=202)
async def upload(
    request: Request,
    store: Store,
    jobs: Jobs,
    file: UploadFile = File(...),
    sheet_name: str | None = Form(None),
) -> dict:
    filename = Path(file.filename or "").name
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            415, f"Unsupported file type '{ext or '?'}'. Upload one of: {', '.join(sorted(SUPPORTED_EXTENSIONS))}."
        )
    limit = request.app.state.settings.max_upload_bytes
    buf = bytearray()
    while chunk := await file.read(UPLOAD_CHUNK):
        buf.extend(chunk)
        if len(buf) > limit:
            raise HTTPException(413, f"File is larger than {limit // (1024 * 1024)} MB.")
    if not buf:
        raise HTTPException(400, "The uploaded file is empty.")

    session = store.create(bytes(buf), filename=filename, sheet_name=sheet_name or None)
    jobs.submit(session)
    return session.summary()


@router.get("/sessions/{session_id}")
def get_status(session: SessionDep) -> dict:
    return session.summary()


@router.get("/sessions/{session_id}/events")
async def events(session: SessionDep, request: Request) -> StreamingResponse:
    """Server-Sent Events: a `progress` event on each change, then `done` or `failed`."""

    async def stream():
        last_version = -1
        idle = 0.0
        while not await request.is_disconnected():
            if session.version != last_version:
                last_version = session.version
                idle = 0.0
                kind = {READY: "done", ERROR: "failed"}.get(session.status, "progress")
                yield f"event: {kind}\ndata: {json.dumps(session.summary())}\n\n"
                if kind != "progress":
                    return
            elif idle >= 15:
                idle = 0.0
                yield ": keep-alive\n\n"
            await asyncio.sleep(0.15)
            idle += 0.15

    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return StreamingResponse(stream(), media_type="text/event-stream", headers=headers)


@router.get("/sessions/{session_id}/analysis")
def get_analysis(session: SessionDep) -> dict:
    return _analysis_payload(ready(session))


def _analysis_payload(session: Session) -> dict:
    return {"session": session.summary(), **session.result.to_dict()}


class StepToggle(BaseModel):
    enabled: bool


@router.patch("/sessions/{session_id}/plan/{op_id}")
def toggle_step(op_id: str, body: StepToggle, session: SessionDep, store: Store) -> dict:
    ready(session)
    try:
        set_step_enabled(store, session, op_id, body.enabled)
    except KeyError:
        raise HTTPException(404, f"No cleaning step with id '{op_id}'.") from None
    return _analysis_payload(session)


class TargetChoice(BaseModel):
    """`auto: true` -> best suggestion; otherwise `column` (null = no target)."""

    auto: bool = False
    column: str | None = None


@router.put("/sessions/{session_id}/target")
def choose_target(body: TargetChoice, session: SessionDep, store: Store) -> dict:
    result = ready(session).result
    if body.auto:
        target = AUTO
    else:
        target = body.column
        if target is not None and target not in result.clean.columns:
            raise HTTPException(422, f"Column '{target}' does not exist in the cleaned data.")
    set_target(store, session, target)
    return _analysis_payload(session)


@router.get("/sessions/{session_id}/relationship")
def relationship(session: SessionDep, a: str, b: str) -> dict:
    """Explain the relationship between any two analysable columns."""
    from engine.eda import prepare
    from engine.insights import explain_pair

    result = ready(session).result
    if a == b:
        raise HTTPException(422, "Pick two different columns.")
    prep = prepare(result.clean, result.profile)
    target = result.eda["target"]["column"]
    focus = target if target in (a, b) else None
    try:
        return explain_pair(prep, a, b, result.profile["n_rows"], focus=focus)
    except KeyError as exc:
        reason = prep.skipped.get(exc.args[0], "not found")
        raise HTTPException(422, f"Column '{exc.args[0]}' can't be analysed ({reason}).") from None


@router.post("/sessions/{session_id}/plan/reset")
def reset_steps(session: SessionDep, store: Store) -> dict:
    ready(session)
    reset_plan(store, session)
    return _analysis_payload(session)


@router.post("/sessions/{session_id}/models", status_code=202)
def start_training(session: SessionDep, jobs: Jobs) -> dict:
    result = ready(session).result
    if result.eda["target"]["column"] is None:
        raise HTTPException(422, "Choose a target column first — that's what the models will learn to predict.")
    jobs.submit_training(session)
    return session.ml_state()


@router.get("/sessions/{session_id}/models")
def get_models(session: SessionDep) -> dict:
    ready(session)
    return session.ml_state()


@router.get("/sessions/{session_id}/models/code", response_class=PlainTextResponse)
def get_model_code(session: SessionDep) -> PlainTextResponse:
    from engine.ml import training_script

    result = ready(session).result
    if session.ml_result is None:
        raise HTTPException(409, "Train the models first.")
    code = training_script(result.code(), session.ml_result)
    headers = {"Content-Disposition": f'attachment; filename="{_stem(session)}_train.py"'}
    return PlainTextResponse(code, headers=headers)


class Filter(BaseModel):
    """One dashboard filter: `values` for labels, or `min`/`max` for a number or date range."""

    column: str
    values: list[str] | None = None
    min: float | str | None = None
    max: float | str | None = None


class Question(BaseModel):
    question: str
    filters: list[Filter] = []


class FilterSet(BaseModel):
    filters: list[Filter] = []


def _filters(filters: list[Filter]) -> list[dict]:
    return [f.model_dump(exclude_none=True) for f in filters]


def _chat_engine(session: Session):
    """One engine per (analysis result, model result); rebuilt when either changes."""
    from engine.chat import Engine

    result = ready(session).result
    ml = _fresh_models(session)
    key = (id(result), id(ml))
    cached = getattr(session, "_chat", None)
    if cached is None or cached[0] != key:
        cached = (key, Engine(result, ml))
        session._chat = cached  # type: ignore[attr-defined]
    return cached[1]


@router.post("/sessions/{session_id}/chat")
def chat(body: Question, session: SessionDep) -> dict:
    question = body.question.strip()
    if len(question) > 500:
        raise HTTPException(422, "Please keep questions under 500 characters.")
    from engine.filters import FilterError

    try:
        return _chat_engine(session).ask_filtered(question, _filters(body.filters))
    except FilterError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/sessions/{session_id}/filters")
def filter_options(session: SessionDep) -> list[dict]:
    """Columns that can be filtered, with their labels (and counts) or their range."""
    from engine.explore import cached_options

    return cached_options(ready(session).result)


@router.post("/sessions/{session_id}/explore")
def explore(body: FilterSet, session: SessionDep) -> dict:
    """Dashboard numbers and charts for the rows that pass the filters."""
    from engine.explore import build_dashboard
    from engine.filters import FilterError

    try:
        return build_dashboard(ready(session).result, _filters(body.filters), _chat_engine(session))
    except FilterError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/sessions/{session_id}/questions")
def questions(session: SessionDep) -> list[dict]:
    """Questions about this dataset, each verified to be answerable in Ask."""
    return _chat_engine(session).questions()


@router.get("/sessions/{session_id}/chat/suggestions")
def chat_suggestions(session: SessionDep) -> list[str]:
    return _chat_engine(session).suggestions()


Mode = Literal["learn", "analyst", "business"]


def _fresh_models(session: Session) -> dict | None:
    """Model results only if they still match the current target and cleaning choices."""
    state = session.ml_state()
    return session.ml_result if session.ml_result is not None and not state["stale"] else None


@router.get("/sessions/{session_id}/export/notebook")
def export_notebook(session: SessionDep, mode: Mode = "learn") -> Response:
    from engine.notebook import notebook_json

    result = ready(session).result
    body = notebook_json(result, mode=mode, ml=_fresh_models(session), path=session.filename)
    headers = {"Content-Disposition": f'attachment; filename="{_stem(session)}_analysis.ipynb"'}
    return Response(body, media_type="application/x-ipynb+json", headers=headers)


@router.get("/sessions/{session_id}/export/report")
def export_report(session: SessionDep, mode: Mode = "business", download: bool = True) -> Response:
    from engine.report import build_report

    result = ready(session).result
    html = build_report(result, mode=mode, ml=_fresh_models(session))
    headers = {
        # the report is static HTML with no scripts; forbid any active content when opened from our origin
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src data:",
    }
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{_stem(session)}_report.html"'
    return Response(html, media_type="text/html; charset=utf-8", headers=headers)


PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


def _models_for_deck(session: Session) -> dict | None:
    """Up-to-date model results, training them now if needed (the deck must say which model works best)."""
    from engine.ml import MLError, train_models

    fresh = _fresh_models(session)
    result = session.result
    if fresh is not None or result.eda["target"]["column"] is None:
        return fresh
    if session.ml_status in {"running", "error"}:
        # training is under way in the background (the UI waits for it), or it just failed: don't block this request
        return None
    key = session.model_key()
    try:
        models = train_models(result.clean, result.profile, result.eda)
    except MLError:
        return None  # e.g. too few rows per class — the deck explains there is no model slide
    session.update(ml_status="ready", ml_result=models, ml_key=key, ml_message="Done", ml_progress=1.0, ml_error=None)
    return models


@router.get("/sessions/{session_id}/export/deck")
def export_deck(session: SessionDep, mode: Mode = "business") -> Response:
    """PowerPoint presentation: findings, best model, recommendations (native, editable charts)."""
    from engine.deck import build_deck

    result = ready(session).result
    body = build_deck(result, mode=mode, ml=_models_for_deck(session))
    headers = {"Content-Disposition": f'attachment; filename="{_stem(session)}_presentation.pptx"'}
    return Response(body, media_type=PPTX, headers=headers)


@router.get("/sessions/{session_id}/rows")
def get_rows(
    session: SessionDep,
    stage: Literal["raw", "clean"] = "clean",
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    filters: str | None = Query(None, description="JSON list of dashboard filters (cleaned rows only)"),
) -> dict:
    result = ready(session).result
    df = result.clean if stage == "clean" else result.raw
    if filters and stage == "clean":
        from pydantic import TypeAdapter, ValidationError

        from engine.filters import FilterError, apply_filters

        try:
            parsed = TypeAdapter(list[Filter]).validate_json(filters)
            df = df[apply_filters(df, _filters(parsed)).mask]
        except (ValidationError, FilterError) as exc:
            raise HTTPException(422, f"Invalid filters: {exc}") from exc
    page = df.iloc[offset : offset + limit]
    data = json.loads(page.to_json(orient="split", date_format="iso", default_handler=str))
    return {
        "stage": stage,
        "total": len(df),
        "offset": offset,
        "columns": [str(c) for c in df.columns],
        "dtypes": {str(c): str(t) for c, t in df.dtypes.items()},
        "index": data["index"],
        "rows": data["data"],
    }


@router.get("/sessions/{session_id}/code", response_class=PlainTextResponse)
def get_code(session: SessionDep, download: bool = False) -> PlainTextResponse:
    result = ready(session).result
    headers = {}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{_stem(session)}_cleaning.py"'
    return PlainTextResponse(result.code(), headers=headers)


@router.get("/sessions/{session_id}/download")
def download(session: SessionDep, format: Literal["csv", "xlsx"] = "csv") -> Response:
    df = ready(session).result.clean
    name = f"{_stem(session)}_clean.{format}"
    if format == "csv":
        body = df.to_csv(index=False).encode("utf-8-sig")
        media = "text/csv"
    else:
        buf = io.BytesIO()
        df.to_excel(buf, index=False, engine="openpyxl")
        body = buf.getvalue()
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(body, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.delete("/sessions/{session_id}", status_code=204)
def delete_session(session: SessionDep, store: Store) -> Response:
    store.delete(session.id)
    return Response(status_code=204)


def _stem(session: Session) -> str:
    stem = Path(session.filename).stem
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in stem) or "data"


# Must stay last: unknown /api/* paths get a JSON 404 instead of falling through to the UI.
@router.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
def api_not_found(path: str) -> None:
    raise HTTPException(404, "Not found.")
