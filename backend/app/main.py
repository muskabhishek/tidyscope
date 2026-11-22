"""FastAPI application factory.

Development (two processes, Vite proxies /api):
    .venv/Scripts/python -m uvicorn app.main:app --reload      # API on :8000
    cd ../frontend && npm run dev                               # UI on :5173

Production (one process): build the UI (`npm run build`) and the API serves it from
`frontend/dist` at "/". See the Dockerfile at the project root.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .api import router
from .config import Settings
from .jobs import JobRunner
from .store import SessionStore

log = logging.getLogger(__name__)

# The UI loads only its own files; inline style attributes are needed by React's `style` prop.
APP_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; "
    "frame-ancestors 'none'"
)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    store = SessionStore(settings.data_dir, max_in_memory=settings.max_sessions_in_memory,
                         ttl_hours=settings.session_ttl_hours)
    jobs = JobRunner(store, workers=settings.worker_threads)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        removed = store.cleanup()
        if removed:
            log.info("Removed %d expired session(s)", removed)
        yield
        jobs.shutdown()

    app = FastAPI(
        title="Tidyscope API",
        version="1.0.0",
        description="Upload a CSV/Excel file and get an explained cleaning plan, EDA, baseline models, "
        "a plain-language Q&A and reproducible code.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.store = store
    app.state.jobs = jobs

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        h = response.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("Referrer-Policy", "same-origin")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        path = request.url.path
        if not path.startswith("/api") and not path.startswith("/docs") and path != "/openapi.json":
            h.setdefault("Content-Security-Policy", APP_CSP)
        if path.startswith("/assets/"):
            h["Cache-Control"] = "public, max-age=31536000, immutable"  # file names are content-hashed
        elif path in {"/", "/index.html"}:
            h["Cache-Control"] = "no-cache"
        return response

    app.include_router(router)
    _mount_frontend(app, settings.frontend_dist)
    return app


def _mount_frontend(app: FastAPI, dist: Path) -> None:
    """Serve the built UI at "/" (registered after the API, so /api routes win)."""
    if (dist / "index.html").exists():
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
        log.info("Serving frontend from %s", dist)
    else:
        log.info("No frontend build at %s — API only (run `npm run build` to serve the UI here)", dist)


app = create_app()
