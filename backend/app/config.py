"""Runtime settings, read from environment variables (with sensible local defaults)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent


@dataclass(frozen=True)
class Settings:
    data_dir: Path = PROJECT_DIR / "uploads"
    samples_dir: Path = PROJECT_DIR / "data" / "samples"
    # Built React app (`npm run build`). If the folder exists, the API also serves the UI.
    frontend_dist: Path = PROJECT_DIR / "frontend" / "dist"
    max_upload_mb: int = 100
    max_sessions_in_memory: int = 20
    worker_threads: int = 2
    # Uploaded files and sessions older than this are deleted (0 = keep forever).
    session_ttl_hours: float = 24
    cors_origins: list[str] = field(default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"])

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @classmethod
    def from_env(cls) -> "Settings":
        defaults = cls()
        origins = os.getenv("CORS_ORIGINS")
        return cls(
            data_dir=Path(os.getenv("DATA_DIR", defaults.data_dir)),
            samples_dir=Path(os.getenv("SAMPLES_DIR", defaults.samples_dir)),
            frontend_dist=Path(os.getenv("FRONTEND_DIST", defaults.frontend_dist)),
            max_upload_mb=int(os.getenv("MAX_UPLOAD_MB", defaults.max_upload_mb)),
            max_sessions_in_memory=int(os.getenv("MAX_SESSIONS_IN_MEMORY", defaults.max_sessions_in_memory)),
            worker_threads=int(os.getenv("WORKER_THREADS", defaults.worker_threads)),
            session_ttl_hours=float(os.getenv("SESSION_TTL_HOURS", defaults.session_ttl_hours)),
            cors_origins=[o.strip() for o in origins.split(",") if o.strip()] if origins is not None else defaults.cors_origins,
        )
