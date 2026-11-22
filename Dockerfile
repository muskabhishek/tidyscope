# syntax=docker/dockerfile:1

# ---- 1. build the React UI ---------------------------------------------------
FROM node:22.12.0-alpine AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- 2. Python runtime: API + built UI in one process -----------------------
FROM python:3.12.8-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MPLBACKEND=Agg
WORKDIR /app

COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

COPY backend/app backend/app
COPY backend/engine backend/engine
COPY data/samples data/samples
COPY --from=ui /ui/dist frontend/dist

# run as an unprivileged user; uploads live in a writable volume
RUN useradd --create-home --uid 10001 tidyscope \
    && mkdir -p /app/uploads && chown tidyscope /app/uploads
USER tidyscope

ENV PORT=8000 \
    DATA_DIR=/app/uploads \
    SAMPLES_DIR=/app/data/samples \
    FRONTEND_DIST=/app/frontend/dist \
    CORS_ORIGINS="" \
    MAX_UPLOAD_MB=25 \
    SESSION_TTL_HOURS=24
EXPOSE 8000
VOLUME ["/app/uploads"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('PORT', '8000'), timeout=4)"

WORKDIR /app/backend
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
