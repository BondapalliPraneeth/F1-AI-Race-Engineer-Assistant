# ApexMind – Implementation Plan (Phase 1)

Independent motorsport engineering project. Not affiliated with any racing series, team or rights holder.

## 1. Environment audit (2026-11-23)

| Item | Status | Consequence |
|---|---|---|
| Repo | Empty directory, no prior work | Greenfield, nothing to preserve |
| Git 2.53 | Present, repo initialised on `main` | Commit per phase |
| Node 24 / npm | Present | Vite + React frontend OK |
| Python 3.11.9 | Installed at `%LOCALAPPDATA%\Programs\Python\Python311`, **not on PATH** | Use full path to create `backend/.venv`; everything afterwards uses the venv |
| Docker 29.6 | CLI present, daemon not confirmed running | Start Docker Desktop for Postgres/compose verification |
| PostgreSQL / psql | Not installed locally | Postgres via Docker Compose; tests use SQLite via SQLAlchemy so they run without a server, plus a Postgres CI job |
| `gh` CLI | Missing | GitHub repo creation needs `gh` install + login, or manual push |
| Internet / FastF1 | Untested | Verified in Phase 3; sample data is committed so the demo never depends on live APIs |

## 2. Honest constraints (decisions made up front)

1. **Deployment (Phase 9) needs your accounts.** I cannot create Render/Neon/Vercel/GitHub resources without your credentials/logins. I will prepare everything and verify locally with Docker; I will not claim a public URL until one exists and is checked.
2. **Real data only.** Sample session data is fetched once from FastF1/OpenF1 and committed as compact files with provenance. Nothing is synthesised and presented as real. CSV upload paths are tested with small fixtures labelled as test fixtures.
3. **Demo-mode AI without an API key.** The assistant runs a tool-calling loop. With a provider key (Anthropic/OpenAI, configurable) the LLM selects tools. With no key, a deterministic intent router selects the same real tools and composes the answer from their numeric outputs. Both paths return tool-call traces; neither contains canned analysis. The UI labels which mode is active.
4. **ML is trained on real laps** (multiple sessions via FastF1), with group-aware splits (by session/driver-stint, never random lap splits). Metrics in the README come from the actual run, committed as `ml/models/metrics.json`.
5. **LangChain**: skipped unless it earns its place. A thin provider-agnostic tool loop is simpler and testable.
6. **Strategy model is analytic**: lap_time = base + compound_offset + deg_rate·age^p (fit from data where possible) − fuel_effect·laps_done; pit loss constant per circuit; SC scenario multiplies pit loss. All assumptions are exposed and labelled "assumption" vs "measured".

## 3. Architecture

```
React/Vite/TS (Plotly, TanStack Query)
        │ REST /api/v1
FastAPI ── services ──┬─ telemetry/   (clean, resample to distance grid, delta, corners)
   │                  ├─ ml/          (features, train, evaluate, SHAP, inference)
   │                  ├─ strategy/    (degradation fit, simulator, sensitivity)
   │                  ├─ ai/          (tool registry, provider adapters, router)
   │                  └─ reports (PDF via reportlab + matplotlib/Plotly-static)
   │                  └─ ingestion/   (FastF1, OpenF1, CSV)
PostgreSQL (metadata, laps, results)    Parquet store (telemetry arrays; path in telemetry_metadata)
```

Dependency rule: `telemetry`, `ml`, `strategy`, `ai` are pure Python packages with no FastAPI imports; the API layer only calls them. Frontend contains no business logic beyond presentation.

Long jobs (training, report generation, session ingestion): FastAPI `BackgroundTasks` + a `jobs` status record (sufficient for scale; Celery noted as a future step).

Rate limiting: `slowapi` on expensive endpoints. Upload: extension+MIME+size cap+schema validation, parsed with pandas, never executed.

## 4. Data model (PostgreSQL, Alembic)

users, seasons, circuits, events(season, circuit, round), sessions(event, type), teams, drivers, laps(session, driver, lap_no, time, s1-3, compound, tyre_age, stint, pit flags, track_status, is_accurate; unique session+driver+lap), tyre_stints, weather_observations, telemetry_metadata(session, driver, lap, parquet_path, channels, source), analysis_results (JSONB), prediction_results, strategy_simulations (JSONB inputs/outputs), ai_conversations/messages, engineering_reports (file path), model_registry. Indexes on every FK plus (session_id, driver_id, lap_number).

## 5. API (v1)

`/health`, `/events`, `/sessions/{id}`, `/sessions/{id}/laps`, `/telemetry/upload`, `/telemetry/{session_id}`, `/analysis/compare-laps`, `/analysis/compare-drivers`, `/analysis/tyre-degradation`, `/prediction/lap-time`, `/prediction/model-info`, `/strategy/simulate`, `/weather/{session_id}`, `/ai/ask`, `/reports/generate`, `/reports/{id}/download`.

## 6. Phases, deliverables, exit criteria

| # | Scope | Exit criteria |
|---|---|---|
| 1 | This plan, skeleton, git | Plan reviewed |
| 2 | Venv + deps, config, SQLAlchemy models, Alembic initial migration, `/health`, compose with Postgres | `pytest` green; migration applies on Postgres |
| 3 | FastF1 ingest of chosen sample sessions, CSV upload/validation, distance alignment, lap compare, sector delta | Unit tests with hand-computed expected values |
| 4 | Frontend pages 1–5 and 11 wired to real API | Pages render real data; component tests |
| 5 | Feature pipeline, baselines (previous-lap, ridge) vs XGBoost, grouped CV, SHAP, saved model, API | `metrics.json` committed; no leakage tests |
| 6 | Strategy simulator, sensitivity, SC/weather/undercut | Tests vs closed-form cases |
| 7 | Tools + AI loop, hallucination guard tests | Every numeric claim traceable to a tool result |
| 8 | PDF reports, remaining pages, Playwright E2E | Full test suite green |
| 9 | Dockerfiles, CI, deployment docs; deploy once credentials exist | Verified public URL (or explicitly reported as not done) |
| 10 | README with real metrics and screenshots | Screenshots captured from running app |

## 7. Repo layout

```
backend/ (app/api, core, db, schemas, services; alembic; tests)
frontend/  ingestion/  telemetry/  ml/  strategy/  ai/
data/sample/  docs/  deploy/  e2e/  .github/workflows/
```

## 8. Open items needing your input (non-blocking for Phase 2–8)

- Preferred LLM provider for the live-key mode (default: Anthropic, configurable).
- Accounts for GitHub / Render / Neon / Vercel when we reach Phase 9.
- Which sample races to seed (default: a recent completed season, 2–3 Grands Prix, Race + Qualifying, chosen for dry/wet variety).
