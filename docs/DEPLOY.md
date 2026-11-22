# Deploying Tidyscope

Tidyscope ships as **one Docker image**: FastAPI serves both the API (`/api/...`) and the built
React app (`/`). It needs no database. Uploads live on local disk and expire after
`SESSION_TTL_HOURS`.

## Run the image locally

```bash
docker compose up --build        # → http://localhost:8000
# or
docker build -t tidyscope .
docker run -p 8000:8000 tidyscope
```

## Configuration (environment variables)

| Variable | Default (image) | Meaning |
|---|---|---|
| `PORT` | `8000` | Port to listen on (Render, Railway and Hugging Face set this for you) |
| `MAX_UPLOAD_MB` | `25` | Largest file a user may upload |
| `SESSION_TTL_HOURS` | `24` | Uploaded files and sessions older than this are deleted (`0` keeps them forever) |
| `WORKER_THREADS` | `2` | Analyses and trainings that run at the same time |
| `MAX_SESSIONS_IN_MEMORY` | `20` | Sessions kept in RAM; older ones are reloaded from disk on demand |
| `CORS_ORIGINS` | *(empty)* | Only needed if the UI is hosted on a different origin |
| `DATA_DIR` | `/app/uploads` | Where uploads are stored (mounted as a volume) |

Free hosting tiers have little memory (~512 MB), so keep `WORKER_THREADS=1` there. The
`render.yaml` blueprint already does this.

## Render (free tier)

1. Push the repository to GitHub.
2. In Render: **New → Blueprint** and select the repository. `render.yaml` describes the service.
3. Wait for the build (about 5 minutes) and open the `*.onrender.com` URL.

The free tier sleeps after about 15 minutes idle, so the first request then takes around 30–60 s.
Its disk is temporary, which is fine because uploads are temporary anyway.

## Hugging Face Spaces (Docker)

1. Create a new Space and choose **Docker → Blank**.
2. Push this repository to the Space. Add this front-matter at the very top of the Space's `README.md`:

   ```yaml
   ---
   title: Tidyscope
   emoji: 📊
   colorFrom: blue
   colorTo: gray
   sdk: docker
   app_port: 8000
   ---
   ```
3. The Space builds the `Dockerfile` and serves the app.

## Anything else that runs containers

Railway, Fly.io, Google Cloud Run and Azure Container Apps all work. Expose the container port, set `PORT` if the
platform requires a specific one, and use `/api/health` as the health check.

## Security notes for a public demo

- The app runs as a non-root user inside the container.
- Uploads are size-limited, stored under random IDs (the user's file name is never used as a path) and deleted
  after the TTL.
- The UI is served with a strict Content-Security-Policy (`script-src 'self'`, no inline scripts). Exported reports
  are served with `default-src 'none'`, and all text from uploaded files is HTML-escaped.
- There is no authentication: anyone who has a session's URL can open that session. Don't encourage people to
  upload sensitive data to a public demo.
