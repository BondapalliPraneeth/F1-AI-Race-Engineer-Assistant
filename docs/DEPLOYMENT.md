# Deployment

> **Verification status (read first).**
> * **Run and working:** local development on Windows with SQLite; the PostgreSQL migration, seed and API smoke test in CI;
>   the live deployment in section 3 (Neon, Render with the backend Docker image, Cloudflare Workers).
> * **Written but not run:** the Docker Compose stack, the frontend Docker image, the Render Blueprint (`render.yaml`) and Vercel.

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

## 3. Cloud: Neon (Postgres) + Render (API) + Cloudflare Workers (UI)

Live at https://f1-ai-race-engineer-assistant.bondapallipraneeth.workers.dev (API: https://apexmind-api.onrender.com).

1. **Neon**: create a project and copy the connection string. `postgresql://...` is accepted as is; the app switches it to the psycopg 3 driver.
2. **Seed once from your machine, from the repository root** (the image ships the sample telemetry files, but the database rows must be seeded;
   telemetry paths are stored relative to the working directory, so do not run this from `backend/`):
   ```bash
   export DATABASE_URL='postgresql://...'        # PowerShell: $env:DATABASE_URL='...'
   (cd backend && PYTHONPATH=".:.." alembic upgrade head)
   PYTHONPATH="backend:." python -m app.services.seed data/sample
   ```
   If the connection drops mid-way, run the seed again: it skips sessions that are already loaded.
3. **Render**: New > Web Service > this repository. Runtime *Docker*, Dockerfile path `./backend/Dockerfile`, build context `.`,
   region Singapore (to match Neon), health check path `/api/v1/health`. Environment variables: `DATABASE_URL`, `ENVIRONMENT=production`,
   `LLM_PROVIDER=groq`, `LLM_MODEL=openai/gpt-oss-120b`, `LLM_API_KEY`, `REPORT_DIR=/srv/data/reports` and `CORS_ORIGINS`
   (the frontend URL, no trailing slash; you can set it after step 4). `render.yaml` describes the same service as a Blueprint, which
   may ask for payment details. Free instances sleep when idle, so the first request can take about a minute.
4. **Cloudflare** (Workers Builds, which is what the dashboard's "import a repository" flow creates): set *Root directory* `frontend`,
   *Build command* `npm ci && npm run build`, *Deploy command* `npx wrangler deploy`, and a **build variable**
   `VITE_API_URL=https://<your-render-service>.onrender.com` (Vite bakes it in at build time, so rebuild after changing it).
   `frontend/wrangler.jsonc` serves `dist/` and falls back to `index.html` for client-side routes.
   `frontend/vercel.json` is included as an untested alternative.
5. Set `CORS_ORIGINS` on Render to the frontend URL if you have not yet, then confirm `https://<render-url>/api/v1/health` returns
   `{"status":"ok","database":"ok"}` and open the frontend URL.

## 4. AI provider (optional)

Without a key the assistant runs as a **labelled demo router** (rule-based tool selection). To use an LLM set
`LLM_PROVIDER=anthropic`, `openai` or `groq`, `LLM_API_KEY=<your key>` and optionally `LLM_MODEL` (defaults: claude-sonnet-5-5 / gpt-4o-mini). The key is read from the environment only and
is never sent to the browser. Automated tests use a scripted fake provider. Groq has been checked by hand against the real API; Anthropic and OpenAI have not had a successful live call.

## 5. Operational notes

* Reports and uploaded telemetry are written to the container filesystem. On Render's free tier this is ephemeral;
  old reports then show as expired. Use a persistent disk or object storage for anything you need to keep.
* Uploads are validated, size-limited (`MAX_UPLOAD_MB`), and rate limited. Do not expose the API without CORS set to your frontend origin.
* Rotate any key that is ever pasted into a chat, issue, or commit.
