# Deployment

> **Verification status (read first).** The code and tests below were run locally on Windows with SQLite.
> The Docker images, Docker Compose stack, PostgreSQL migration, and the Render / Neon / Vercel steps have **not** been
> executed by the author yet (the Docker daemon was unavailable and no cloud accounts were used). They are written to be
> correct, and the CI workflow exercises the Postgres path on every push, but until a run is green, treat them as untested.
> No public URL is claimed anywhere in this repository.

## 1. Local, no Docker (verified)

```bash
# backend
cd backend
python -m venv .venv && .venv/Scripts/activate        # Windows; use bin/activate on Linux/macOS
pip install -r requirements.txt
export DATABASE_URL=sqlite:///../data/local.db PYTHONPATH=".:.."   # PowerShell: $env:DATABASE_URL=...
alembic upgrade head
python -m app.services.seed ../data/sample              # loads 24 real 2024 race sessions
uvicorn app.main:app --reload --port 8000

# frontend (separate terminal)
cd frontend && npm ci && npm run dev                     # http://localhost:5173, /api is proxied to :8000
```

## 2. Docker Compose (written, not yet run)

```bash
cp .env.example .env
docker compose up --build -d db backend frontend
docker compose --profile seed run --rm seed             # one-off: migrate + seed real sample data into Postgres
# open http://localhost:8080
```

* `frontend` is nginx serving the built SPA and proxying `/api/` to `backend`, so the browser sees one origin.
* `backend` runs `alembic upgrade head` on start and exposes `/api/v1/health` (also a Docker `HEALTHCHECK`).
* Generated PDFs live in the `appdata` volume.

## 3. Cloud: Neon (Postgres) + Render (API) + Vercel (UI)

1. **Neon**: create a project, copy the connection string, and rewrite the scheme to
   `postgresql+psycopg://USER:PASSWORD@HOST/DB?sslmode=require`.
2. **Seed once from your machine** (the image ships the sample telemetry files, but the database rows must be seeded):
   ```bash
   cd backend
   DATABASE_URL='postgresql+psycopg://...' PYTHONPATH=".:.." alembic upgrade head
   DATABASE_URL='postgresql+psycopg://...' PYTHONPATH=".:.." python -m app.services.seed ../data/sample
   ```
3. **Render**: New → Blueprint → select this repo (`render.yaml`). Set `DATABASE_URL`, and `CORS_ORIGINS` to your Vercel URL.
   Health check path: `/api/v1/health`. Free instances sleep when idle, so the first request can take ~30 s.
4. **Netlify** (or Vercel): for Netlify, import the repo (`frontend/netlify.toml` sets the build and SPA redirect), add `VITE_API_URL`, and skip the rest of this step. For Vercel, import the repo, set *Root Directory* to `frontend`, and add `VITE_API_URL=https://<your-render-service>.onrender.com`.
   `frontend/vercel.json` rewrites all routes to `index.html` for client-side routing.
5. Confirm `https://<render-url>/api/v1/health` returns `{"status":"ok"}`, then open the Vercel URL.

## 4. AI provider (optional)

Without a key the assistant runs as a **labelled demo router** (rule-based tool selection). To use an LLM set
`LLM_PROVIDER=anthropic`, `openai` or `groq`, `LLM_API_KEY=<your key>` and optionally `LLM_MODEL` (defaults: claude-sonnet-5-5 / gpt-4o-mini). The key is read from the environment only and
is never sent to the browser. The live provider path is covered by tests with a scripted fake provider, not by a real API call.

## 5. Operational notes

* Reports and uploaded telemetry are written to the container filesystem. On Render's free tier this is ephemeral;
  use a persistent disk or object storage for anything you need to keep.
* Uploads are validated, size-limited (`MAX_UPLOAD_MB`), and rate limited. Do not expose the API without CORS set to your frontend origin.
* Rotate any key that is ever pasted into a chat, issue, or commit.
