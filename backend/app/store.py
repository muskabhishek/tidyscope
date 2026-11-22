"""Session storage.

A session = one uploaded file + the user's choices + the latest analysis.
On disk:   <data_dir>/<session_id>/source.<ext>  and  session.json  (filename, sheet, toggles)
In memory: an LRU cache of live Session objects holding the AnalysisResult.

Only the source file and the toggles are persisted; the analysis is deterministic,
so after a restart it is simply recomputed.
"""

from __future__ import annotations

import json
import shutil
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

from engine import AnalysisResult
from engine.eda import AUTO

QUEUED, RUNNING, READY, ERROR = "queued", "running", "ready", "error"


@dataclass
class Session:
    id: str
    filename: str
    source_path: Path
    sheet_name: str | None = None
    created_at: float = field(default_factory=time.time)
    overrides: dict[str, bool] = field(default_factory=dict)
    target: str | None = AUTO  # AUTO, None (no target) or a column name

    status: str = QUEUED
    stage: str | None = None
    message: str = "Waiting to start"
    progress: float = 0.0
    error: str | None = None
    result: AnalysisResult | None = None
    version: int = 0  # bumps on every state change; the SSE stream watches it
    job_active: bool = False  # an analysis job is queued or running

    # Model training (separate, user-triggered job; results kept in memory only)
    ml_status: str = "idle"  # idle | running | ready | error
    ml_message: str = ""
    ml_progress: float = 0.0
    ml_error: str | None = None
    ml_result: dict | None = None
    ml_key: str | None = None  # inputs the result was trained on (target + cleaning choices)

    lock: threading.RLock = field(default_factory=threading.RLock, repr=False)

    def update(self, **changes) -> None:
        with self.lock:
            for key, value in changes.items():
                setattr(self, key, value)
            self.version += 1

    def model_key(self) -> str | None:
        """Identifies the inputs a model result depends on; a mismatch means the result is stale."""
        if self.result is None:
            return None
        return json.dumps([self.result.eda["target"]["column"], sorted(self.overrides.items())])

    def ml_state(self) -> dict:
        return {
            "status": self.ml_status,
            "message": self.ml_message,
            "progress": round(self.ml_progress, 3),
            "error": self.ml_error,
            "stale": self.ml_result is not None and self.ml_key != self.model_key(),
            "result": self.ml_result,
        }

    def summary(self) -> dict:
        out = {
            "id": self.id,
            "filename": self.filename,
            "sheet_name": self.sheet_name,
            "created_at": self.created_at,
            "status": self.status,
            "stage": self.stage,
            "message": self.message,
            "progress": round(self.progress, 3),
            "error": self.error,
        }
        if self.result is not None:
            r = self.result
            out.update(
                n_rows=r.meta.n_rows,
                n_columns=r.meta.n_columns,
                clean_shape=list(r.clean.shape),
                quality=r.quality,
                warnings=r.profile["warnings"],
            )
        return out


CLEANUP_INTERVAL_S = 600


class SessionStore:
    def __init__(self, data_dir: Path, max_in_memory: int = 20, ttl_hours: float = 0):
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.max_in_memory = max_in_memory
        self.ttl_seconds = ttl_hours * 3600
        self._sessions: OrderedDict[str, Session] = OrderedDict()
        self._lock = threading.Lock()
        self._last_cleanup = 0.0

    # ---------------------------------------------------------------- cleanup
    def cleanup(self, now: float | None = None) -> int:
        """Delete sessions older than the TTL (uploads are temporary). Returns how many were removed."""
        if self.ttl_seconds <= 0:
            return 0
        now = now or time.time()
        self._last_cleanup = now
        removed = 0
        for folder in self.data_dir.iterdir():
            meta = folder / "session.json"
            if not folder.is_dir() or not meta.exists():
                continue
            try:
                created = json.loads(meta.read_text(encoding="utf-8")).get("created_at", 0)
            except (OSError, ValueError):
                created = folder.stat().st_mtime
            if now - created > self.ttl_seconds:
                with self._lock:
                    live = self._sessions.get(folder.name)
                    if live is not None and (live.job_active or live.ml_status == "running"):
                        continue  # never delete under a running job
                    self._sessions.pop(folder.name, None)
                shutil.rmtree(folder, ignore_errors=True)
                removed += 1
        return removed

    def _maybe_cleanup(self) -> None:
        if self.ttl_seconds > 0 and time.time() - self._last_cleanup > CLEANUP_INTERVAL_S:
            self.cleanup()

    # ----------------------------------------------------------------- create
    def create(self, data: bytes, filename: str, sheet_name: str | None = None) -> Session:
        self._maybe_cleanup()
        sid = uuid.uuid4().hex
        folder = self.data_dir / sid
        folder.mkdir(parents=True)
        source = folder / f"source{Path(filename).suffix.lower()}"
        source.write_bytes(data)  # never use the user-supplied name as a path
        session = Session(id=sid, filename=Path(filename).name, source_path=source, sheet_name=sheet_name)
        self.save(session)
        self._remember(session)
        return session

    # -------------------------------------------------------------------- get
    def get(self, sid: str) -> Session | None:
        with self._lock:
            session = self._sessions.get(sid)
            if session is not None:
                self._sessions.move_to_end(sid)
                return session
        return self._load(sid)

    def _load(self, sid: str) -> Session | None:
        meta_file = self.data_dir / sid / "session.json"
        if not meta_file.exists():
            return None
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        sources = list((self.data_dir / sid).glob("source.*"))
        if not sources:
            return None
        session = Session(
            id=sid,
            filename=meta["filename"],
            source_path=sources[0],
            sheet_name=meta.get("sheet_name"),
            created_at=meta.get("created_at", time.time()),
            overrides=meta.get("overrides", {}),
            target=meta.get("target", AUTO),
        )
        self._remember(session)
        return session

    # ------------------------------------------------------------ persistence
    def save(self, session: Session) -> None:
        payload = {
            "id": session.id,
            "filename": session.filename,
            "sheet_name": session.sheet_name,
            "created_at": session.created_at,
            "overrides": session.overrides,
            "target": session.target,
        }
        path = self.data_dir / session.id / "session.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(path)

    def delete(self, sid: str) -> bool:
        with self._lock:
            self._sessions.pop(sid, None)
        folder = self.data_dir / sid
        if folder.exists():
            shutil.rmtree(folder)
            return True
        return False

    def _remember(self, session: Session) -> None:
        with self._lock:
            self._sessions[session.id] = session
            self._sessions.move_to_end(session.id)
            while len(self._sessions) > self.max_in_memory:
                # Evict the least-recently-used *finished* session; it can be reloaded from disk.
                victim = next((k for k, s in self._sessions.items() if s.status in {READY, ERROR}), None)
                if victim is None:
                    break
                self._sessions.pop(victim)
