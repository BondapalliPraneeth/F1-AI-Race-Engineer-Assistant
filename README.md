# ApexMind: AI Race Engineer Assistant

An independent motorsport analytics platform built on **real race data**. It ingests lap, stint, pit, weather and car-telemetry
data, then offers telemetry analysis, driver comparison, next-lap prediction, a pit-strategy simulator, weather analysis,
a tool-calling AI race engineer, and downloadable PDF reports. Every number in the UI comes from the API; nothing is mocked or hardcoded.

> Not affiliated with Formula 1, the FIA or any team. No official logos or branding are used. Data is from the public [OpenF1](https://openf1.org) API.

**Live demo:** https://f1-ai-race-engineer-assistant.bondapallipraneeth.workers.dev
([API docs](https://apexmind-api.onrender.com/docs)). It runs on free hosting, so the first request after an idle period can take about a minute.

![Dashboard](docs/screenshots/02-dashboard.png)

## Contents
1. [What it does](#what-it-does) · 2. [Screenshots](#screenshots) · 3. [Architecture](#architecture) · 4. [Tech stack](#tech-stack) ·
5. [Data](#data) · 6. [Methodology](#methodology) · 7. [Real results](#real-results) · 8. [Quick start](#quick-start) ·
9. [Testing](#testing) · 10. [API](#api) · 11. [Security](#security) · 12. [Deployment](#deployment) · 13. [Limitations](#limitations) · 14. [Repo layout](#repo-layout)

## What it does

| Module | What you get |
|---|---|
| Dashboard | Fastest lap, sector bests, median clean pace, leaderboard, rule-based insights for any stored race |
| Session explorer | Browse 24 real 2024 races; paginated lap table with driver and clean-lap filters |
| Telemetry | Speed, throttle, brake, gear, RPM against distance; corner and braking-zone detection; CSV upload with validation |
| Driver comparison | Cumulative time delta, mini-sector gains, braking and exit-speed differences, plain-language explanations |
| Lap-time prediction | XGBoost next-lap model with SHAP explanations and its honest cross-validated error |
| Strategy simulator | Degradation model, 1-2 stop enumeration, safety-car scenario, sensitivity analysis, labelled assumptions |
| Weather | Observed conditions and a within-session sensitivity estimate with standard errors and caveats |
| AI race engineer | Tool-calling assistant; answers are checked against tool outputs; clearly labelled demo vs LLM mode |
| Reports | Background-generated PDF with six sections and a methodology page |

## Screenshots

Real captures of the running app (Playwright, against the real backend and seeded Bahrain 2024 data). Regenerate with `SCREENSHOTS=1 npx playwright test screenshots`.

| | |
|---|---|
| ![Telemetry](docs/screenshots/03-telemetry.png) | ![Comparison](docs/screenshots/04-compare.png) |
| ![Prediction](docs/screenshots/05-prediction.png) | ![Strategy](docs/screenshots/06-strategy.png) |
| ![Weather](docs/screenshots/07-weather.png) | ![AI engineer](docs/screenshots/08-ai-engineer.png) |

## Architecture

```mermaid
flowchart LR
  OF1[OpenF1 API] -->|ingestion/| RAW[(data/sample JSON + Parquet)]
  RAW -->|seed| DB[(PostgreSQL / SQLite)]
  UP[CSV upload] -->|validate + clean| API
  DB --> API[FastAPI /api/v1]
  RAW --> API
  API --> TEL[telemetry/: align, compare, insights]
  API --> ML[ml/: features, XGBoost, SHAP]
  API --> STR[strategy/: pace model, simulator]
  API --> AI[ai/: tools, engineer, provider]
  API --> PDF[services/report: PDF]
  AI -->|tool calls| TEL & ML & STR
  UI[React + Vite + Plotly] -->|REST| API
```

The analysis packages (`telemetry/`, `ml/`, `strategy/`, `ai/`) are plain Python with no web dependency, so they are unit-tested directly and reused by the API, the AI tools and the PDF builder.

## Tech stack

* **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, hand-written shadcn-style primitives, Plotly, React Router, TanStack Query
* **Backend:** FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, pandas / NumPy / SciPy, slowapi rate limiting
* **ML:** scikit-learn, XGBoost, SHAP. **AI:** provider-agnostic tool calling (Anthropic, OpenAI and Groq adapters)
* **Reports:** reportlab + matplotlib. **Tests:** pytest, Vitest, Playwright. **DevOps:** Docker, Compose, GitHub Actions

## Data

* 24 real 2024 race sessions from OpenF1 (laps, stints, pit stops, weather, race control, car telemetry for a subset of drivers) are committed under `data/sample/` (about 21 MB) so the project runs offline.
* FastF1 was evaluated and **not used**: its current backend needs F1 account credentials. OpenF1's historical endpoints do not.
* Rebuild the sample with `ingestion/build_dataset.py`. Downloaded and uploaded data is treated as untrusted: it is validated, range-checked and size-limited.
* Distance is **integrated from speed** on a 5 m grid (OpenF1 has no lap distance), then normalised per lap. Time deltas are reliable; metre positions are accurate to roughly 1-2% of the lap.

## Methodology

* **Clean lap:** timed, after lap 1, not a pit in/out lap, not neutralised (safety car, VSC, red flag). Pace statistics use clean laps only.
* **Delta convention:** A minus B, so a positive delta means A is slower.
* **Prediction:** the target is the next clean lap's change from the previous clean lap, using lag, rolling, tyre, fuel-proxy and weather features. The target lap's time is masked at inference (a test enforces this). Validation is `GroupKFold` by session, so every test fold is an unseen race.
* **Strategy:** lap time = base + compound offset + degradation x tyre age + fuel x lap + driver effect, fitted by least squares with standard errors. Compounds with fewer than 40 clean laps are interpolated, labelled ASSUMED and never recommended. Negative fitted degradation is clamped to 0 and flagged. Safety-car factors (pit loss x0.5, pace x1.4) are stated assumptions; sensitivity re-runs pit loss +/-3 s and degradation +/-30%.
* **AI grounding:** every number in an answer must match a tool result (to the precision shown) or be a difference of two tool numbers; otherwise the answer is flagged `unsupported`.

## Real results

Everything here is reproduced by `python -m ml.train` and the test suites. Nothing is a target or a projection.

**Next-lap prediction** (20,329 clean laps, 24 sessions, 24 drivers; 5-fold GroupKFold by session):

| Model | MAE (s) | RMSE (s) |
|---|---|---|
| Repeat previous lap (baseline) | 0.410 | 0.679 |
| Ridge | 0.411 | 0.673 |
| **XGBoost** | **0.386** | **0.612** |

The improvement over the naive baseline is **0.024 s MAE (about 6%)**. It is genuine on unseen races but small: lap-to-lap noise from traffic and driver error dominates. Top SHAP features: `prev_vs_best_s`, `prev_delta_s`, `roll3_delta_s`, `lap_frac`. Ridge does not beat the baseline.

**Measured on Bahrain 2024:** fastest lap 1:32.608 (VER, lap 39, soft); pit-stop loss 23.25 s (median of 36 green-flag stops); strategy-model degradation estimates of 0.130 +/- 0.007 s/lap (soft) and 0.111 +/- 0.003 s/lap (hard), fitted with a separate fuel term. Because tyre age and lap number are strongly correlated within a stint, treat the split between fuel and degradation as uncertain; the simple trend shown on the dashboard (hard +0.040, soft +0.059 s/lap) includes fuel burn-off. MEDIUM had zero clean laps, so it is shown as ASSUMED and excluded from recommendations.

**Test results:** 60 backend tests (87% line coverage over `app/`, `ml/`, `strategy/`, `ai/`, `telemetry/`), 7 frontend unit tests, 11 end-to-end tests against the real backend. GitHub Actions runs them on every push, plus a PostgreSQL migration, seed and API smoke test.

## Quick start

```bash
# backend (Python 3.11)
cd backend && python -m venv .venv && .venv/Scripts/activate && pip install -r requirements.txt
export DATABASE_URL=sqlite:///../data/local.db PYTHONPATH=".:.."
alembic upgrade head && python -m app.services.seed ../data/sample
uvicorn app.main:app --reload --port 8000

# frontend (Node 20+)
cd frontend && npm ci && npm run dev      # http://localhost:5173
```

Optional LLM: set `LLM_PROVIDER=anthropic` (`openai` or `groq`) and `LLM_API_KEY` (see `.env.example`). Without a key the assistant runs as a **labelled demo router**.
Docker and cloud instructions are in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Testing

```bash
cd backend && python -m pytest -q                     # 60 tests
cd frontend && npm run typecheck && npm test          # typecheck + 7 unit tests
cd frontend && npx playwright test                    # 11 E2E tests; needs a seeded DB at data/e2e.db (see playwright.config.ts)
```

Backend tests cover the schema, upload validation, telemetry alignment and comparison, API routes, ML leakage and metrics, strategy maths (including collinearity cases), AI tools, the grounding guard, and PDF content. E2E tests drive the real UI against the real API.

## API

Interactive docs at `/docs` when the server runs. All routes are under `/api/v1`.

| Route | Purpose |
|---|---|
| `GET /health` | Liveness and database check |
| `GET /events`, `GET /sessions/{id}`, `/laps`, `/summary` | Browse events, sessions, laps, KPIs |
| `GET /telemetry/{id}`, `POST /telemetry/upload` | Lap telemetry on a distance axis; CSV upload |
| `POST /analysis/compare-laps`, `/compare-drivers`; `GET /analysis/tyre-degradation` | Comparison and degradation |
| `GET /weather/{id}` | Observed weather and sensitivity |
| `GET /predict/model-info`; `POST /predict/next-lap` | Validation metrics; prediction with SHAP factors |
| `POST /strategy/simulate` | Strategy ranking, sensitivity, assumptions |
| `GET /ai/status`; `POST /ai/ask` | Mode and answers with tool trace and grounding result |
| `POST /reports`, `GET /reports`, `/reports/{id}/download` | Background PDF generation |

## Security

Secrets come from environment variables only (`.env` is git-ignored); uploads are extension-, size- and content-validated; CORS is restricted to configured origins; expensive endpoints are rate limited; errors return structured JSON without stack traces; logs are structured JSON.

## Deployment

The live demo runs the React build on **Cloudflare Workers**, the FastAPI container on **Render**, PostgreSQL on **Neon** and the LLM on **Groq**.
Checked against the live site on 27 November 2026: database health, the app pages loading, lap prediction, strategy simulation, an AI answer that passed the grounding check, and PDF generation.

The repository also includes GitHub Actions CI, a Compose stack (with a one-off `seed` profile), `render.yaml` and `vercel.json`. The Compose stack, the Render Blueprint and the Vercel config have **not** been run by the author. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Limitations

* The ML gain over a naive baseline is small (see above); do not read the predictor as a precise lap-time oracle.
* The strategy model ignores traffic, track position, undercut/overcut dynamics, tyre warm-up and in-race weather changes. Plans within ~2-3 s of each other are statistical ties.
* The AI grounding check is a heuristic: it catches invented numbers, not wrong reasoning, units or unsupported claims.
* Automated tests use a scripted LLM provider. Groq was checked by hand against the real API; the Anthropic and OpenAI adapters have not had a successful live call.
* Telemetry exists for only a subset of drivers per race, and distance is integrated rather than GPS-derived.
* Data covers the 2024 season only; regulation changes will degrade model accuracy.
* PDF reports were verified by extracting their text and numbers, not by rendering pages to images.
* Free-tier hosting sleeps when idle and has a temporary disk: generated PDFs are lost on restart and shown as expired.

## License

Code is released under the [MIT License](LICENSE). Race data comes from OpenF1 and remains subject to its terms; F1 and related marks belong to their owners.

## Repo layout

```
backend/      FastAPI app, models, Alembic migrations, services, tests
frontend/     React app, Vitest tests, Playwright E2E (e2e/)
telemetry/    cleaning, distance alignment, lap comparison, insights
ml/           features, training (python -m ml.train), prediction, saved model + metrics.json
strategy/     pace model, simulator, weather sensitivity
ai/           tool definitions, engineer, provider adapter, grounding guard
ingestion/    OpenF1 client, dataset builder, loaders
data/sample/  24 real 2024 race sessions
docs/         implementation plan, deployment guide, screenshots
```
