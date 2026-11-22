"""Background analysis jobs (thread pool) and plan edits."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor

from engine import analyze, rerun, with_target
from engine.cleaner import build_plan
from engine.ingest import IngestError
from engine.ml import MLError, train_models

from .store import ERROR, QUEUED, READY, RUNNING, Session, SessionStore

log = logging.getLogger(__name__)


class JobRunner:
    def __init__(self, store: SessionStore, workers: int = 2):
        self.store = store
        self.pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="analysis")

    def submit(self, session: Session) -> None:
        """Queue analysis unless it is already running or done."""
        with session.lock:
            if session.job_active or session.status not in {QUEUED, ERROR}:
                return
            session.update(job_active=True, status=QUEUED, message="Queued", progress=0.0, error=None)
        self.pool.submit(self._run, session)

    def _run(self, session: Session) -> None:
        def on_progress(stage: str, message: str, fraction: float) -> None:
            session.update(status=RUNNING, stage=stage, message=message, progress=fraction)

        try:
            result = analyze(
                session.source_path,
                filename=session.filename,
                sheet_name=session.sheet_name,
                overrides=session.overrides,
                on_progress=on_progress,
                target=session.target,
            )
            session.update(result=result, status=READY, stage="done", message="Analysis complete", progress=1.0)
        except IngestError as exc:
            session.update(status=ERROR, error=str(exc), message="Could not read the file")
        except Exception:  # pragma: no cover - safety net
            log.exception("Analysis failed for session %s", session.id)
            session.update(status=ERROR, error="Unexpected error while analysing the file.", message="Failed")
        finally:
            session.update(job_active=False)

    def submit_training(self, session: Session) -> None:
        with session.lock:
            if session.ml_status == "running":
                return
            session.update(ml_status="running", ml_message="Starting", ml_progress=0.0, ml_error=None)
        self.pool.submit(self._train, session)

    def _train(self, session: Session) -> None:
        with session.lock:
            result, key = session.result, session.model_key()

        def on_progress(message: str, fraction: float) -> None:
            session.update(ml_message=message, ml_progress=fraction)

        try:
            models = train_models(result.clean, result.profile, result.eda, on_progress=on_progress)
            session.update(ml_status="ready", ml_result=models, ml_key=key, ml_message="Done", ml_progress=1.0)
        except MLError as exc:
            session.update(ml_status="error", ml_error=str(exc), ml_message="Can't train")
        except Exception:  # pragma: no cover - safety net
            log.exception("Model training failed for session %s", session.id)
            session.update(ml_status="error", ml_error="Unexpected error while training models.", ml_message="Failed")

    def shutdown(self) -> None:
        self.pool.shutdown(wait=False, cancel_futures=True)


def set_step_enabled(store: SessionStore, session: Session, op_id: str, enabled: bool) -> None:
    with session.lock:
        result = session.result
        op = next((o for o in result.plan if o.op_id == op_id), None)
        if op is None:
            raise KeyError(op_id)
        op.enabled = enabled
        session.overrides[op_id] = enabled
        session.update(result=rerun(result, result.plan))
        store.save(session)


def set_target(store: SessionStore, session: Session, target: str | None) -> None:
    with session.lock:
        session.target = target
        session.update(result=with_target(session.result, target))
        store.save(session)


def reset_plan(store: SessionStore, session: Session) -> None:
    with session.lock:
        result = session.result
        plan = build_plan(result.raw, result.schema)
        session.overrides = {}
        session.update(result=rerun(result, plan))
        store.save(session)
