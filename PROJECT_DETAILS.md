# ReconBot — project details

**Last updated:** after Milestone 9.

---

## What we’re building

A small app that compares two trade files (yours vs counterparty), finds mismatches, saves results to a database, and shows health and history in a normal web UI. There’s also an API behind that UI.

Later (last): optional PDF export.

---

## Why it exists

Ops teams often reconcile trades by hand in spreadsheets. This is a portfolio-style project: automate the boring part, keep an audit trail, and make status visible without digging through CSVs.

---

## What’s done so far

**Milestone 0 — repo foundation**

- Backend: Python package `reconbot`, config from env/`.env`, minimal FastAPI app with `/health`.
- Frontend: Vite + React + TypeScript scaffold (strict TS, ESLint + Prettier).
- Root README explains how to install and run both.
- Tests: config defaults and health endpoint.

**Milestone 1 — fake trade data**

- `reconbot.datagen` builds internal + external CSVs (configurable row count and error rate). Break buckets are disjoint: price, quantity, missing internal, missing external, duplicate rows on internal.
- CLI: `reconbot-run generate-data` (defaults to paths in settings, usually `data/`). Options: `--rows`, `--error-rate`, `--seed`, `--internal-out`, `--external-out`.
- Tests: bucket math, CSV roundtrip, mutations, duplicates, seeds, bad inputs.

**Milestone 2 — loader and quarantine**

- `reconbot.engine.loader.load_trades_pair` reads internal + external CSVs, validates rows (vectorized checks + `TradeRow` Pydantic pass on clean rows), writes bad rows to one combined `data/quarantine/quarantine_*.csv` with `source` and `failure_reason`, or skips the file if everything is clean.
- Config: `QUARANTINE_DIR` (default `data/quarantine`).
- Models live in `reconbot.engine.models.TradeRow`.
- Tests: clean generated CSVs (`error_rate=0`), bad `trade_id`, duplicate `trade_id`, future `trade_date`, model smoke test.

**Milestone 3 — reconciliation engine**

- `reconbot.engine.reconciler.reconcile(internal, external, as_of=..., price_tolerance=0.01, quarantine_count=...)` returns a **results** DataFrame (one row per outcome, including `MATCHED`) and a **summary** dict (match rate, breaks by type, severity buckets, notional on breaks).
- Break types: `MATCHED`, `BREAK_PRICE`, `BREAK_QUANTITY`, `BREAK_OTHER` (e.g. currency / counterparty / settlement string mismatch on same key), `MISSING_INTERNAL`, `MISSING_EXTERNAL`, `DUPLICATE`. Duplicate keys: if a `trade_id` appears more than once on **either** book, every line with that id is `DUPLICATE` and the id is kept out of the normal outer merge.
- **`total_trades`** in summary = number of **distinct** `trade_id` values across both input frames (union). **`matched`** = count of rows with `MATCHED`. Match rate = `matched / total_trades`.
- Tests: severity tiers, matched pair, price/qty breaks, missing legs, settlement/other break, duplicate keys, empty books, summary/quarantine passthrough.

**Milestone 4 — SQLite**

- `reconbot.db.schema.init_db` creates `run_log` and `breaks` plus indexes (`run_id`, `run_id+break_type`, `run_id+severity`).
- `reconbot.db.repository.ReconRepository` — `ensure_schema`, `insert_run`, `save_breaks` (stores break rows only, not `MATCHED`), `list_runs`, `get_run`, `get_break_trend`, `get_top_counterparties`, `get_breaks_by_type_counts`.
- DB path: `Settings.database_path` (`data/recon_history.db` by default).
- Tests: insert/list/get run, breaks skip matched, top counterparties, trend date filter.

**Milestone 5 — pipeline + `run-once`**

- `reconbot.services.pipeline.run_pipeline` — load → reconcile → `insert_run` + `save_breaks`, then `set_duration_seconds` so `run_log.duration_seconds` covers the full wall time (including DB writes).
- CLI: `reconbot-run run-once` uses paths from settings; optional `--as-of YYYY-MM-DD`. Fails with a hint if CSVs are missing.
- Tests: end-to-end with generated CSVs + temp DB; missing file raises `FileNotFoundError`.

**Milestone 6 — HTTP API**

- Routers: `GET /health` (includes **`database_ok`** SQLite ping), `POST /runs/` (body optional `as_of`; runs pipeline **synchronously**), `GET /runs/` (paginated), `GET /runs/{id}`, `GET /runs/{id}/breaks` (pagination + optional `break_type`, `severity`), `GET /metrics/trend?days=`, `GET /metrics/counterparties?run_id=`.
- **CORS:** `Settings.cors_origins` (comma-separated; env `CORS_ORIGINS`) — defaults to Vite `5173`.
- Pydantic schemas in `reconbot.api.schemas`; dependencies in `reconbot.api.deps`. `create_app(settings)` binds `inject_settings` for tests and custom paths.
- Repository: `count_breaks`, `get_breaks_page` for API pagination.
- Tests: `tests/test_api.py` (HTTP flows, 400/404), health + config updated for CORS/DB ping.

**Milestone 7 — scheduler**

- `reconbot.scheduler`: daily `CronTrigger` (local `SCHEDULE_HOUR` / `SCHEDULE_MINUTE` in `SCHEDULE_TIMEZONE`), job id `reconbot-pipeline-daily`, `max_instances=1`, `coalesce=True`, `misfire_grace_time=3600`.
- `run_scheduled_pipeline(settings)` runs `run_pipeline` from settings paths; logs and returns on `FileNotFoundError` (missing CSVs), logs exceptions otherwise.
- **`SCHEDULE_ENABLED=true`:** FastAPI lifespan starts a `BackgroundScheduler` (same cron) while uvicorn runs.
- **CLI:** `reconbot-run scheduler` runs a **blocking** scheduler process (for cron-style deployments without embedding in the API).
- Config: `schedule_enabled`, `schedule_timezone` (IANA), `schedule_hour`, `schedule_minute` — see `.env.example`.
- Tests: `tests/test_scheduler.py`, config defaults updated.

**Milestone 8 — React dashboard**

- `frontend/src/api/types.ts` + `client.ts` — typed calls to `/health`, `/runs/`, `/metrics/trend`, `/metrics/counterparties`, `/runs/{id}/breaks`.
- UI: health strip, “Run reconciliation” (`POST /runs/`), match-rate trend (days selector), run list with row selection, run summary, top counterparties, breaks table with **filters** (break type + severity) and **Prev/Next** pagination.
- Vite dev **`/api` → `http://127.0.0.1:8000`** rewrite; production may set `VITE_API_BASE_URL` (see `frontend/.env.example`).

**Milestone 9 — Tableau / BI handoff (CSV)**

- Config: **`export_handoff_enabled`** (default true), **`exports_dir`** (default repo `exports/`). Env: `EXPORT_HANDOFF_ENABLED`, `EXPORTS_DIR`.
- After each **`run_pipeline`** (API `POST /runs/`, CLI `run-once`, scheduled job when enabled), writes **`run_{id}_summary.csv`** (one row + `breaks_by_type_json`) and **`run_{id}_breaks.csv`** (all break rows for that run).
- **`POST /runs/{id}/export`** rewrites those files for an existing run (404 if run missing; 400 if export disabled).
- **`ReconRepository.fetch_breaks_all`**, **`reconbot.services.handoff.export_run_handoff`**.
- **`RunCreatedResponse`** includes optional `export_summary_csv` / `export_breaks_csv` paths.
- `.gitignore`: `exports/*.csv`; **`exports/.gitkeep`** keeps the folder in git.

---

## How to run it (dev)

From the repo root:

1. **Backend:** `cd backend && python -m venv .venv && source .venv/bin/activate` (Windows: `.venv\Scripts\activate`), then `pip install -e ".[dev]"` and `uvicorn reconbot.main:create_app --factory --reload --host 127.0.0.1 --port 8000`
2. **Frontend:** `cd frontend && npm install && npm run dev`
3. Copy `.env.example` to `.env` if you want to override paths.

**Generate CSVs:** from `backend/` with venv on, run `reconbot-run generate-data` (default **5,000** rows — enough for dev/demo; use `--rows` for larger files if you want).

**Full pipeline:** `reconbot-run run-once` (after `generate-data`), or in code: `run_pipeline(internal_path=..., external_path=..., quarantine_dir=..., database_path=..., as_of=...)`.

First `pip install` can take a minute while it downloads wheels; you won’t see much if you pass `-q` to pip.

Health check: `http://127.0.0.1:8000/health`. API docs: `http://127.0.0.1:8000/docs`.

**Trigger a run over HTTP:** `curl -X POST http://127.0.0.1:8000/runs/ -H 'Content-Type: application/json' -d '{}'` (CSV inputs must exist).

**Tableau-ready CSVs:** default **`exports/run_<id>_summary.csv`** and **`exports/run_<id>_breaks.csv`** after each run. Re-export: `curl -X POST http://127.0.0.1:8000/runs/1/export`. Tableau can also connect directly to **`recon_history.db`** (see Milestone 10 workbook notes).

---

## Tests

- Backend: `cd backend && pytest` (**60** tests after M9). Use the same venv as `pip install -e ".[dev]"`. If pip looked “stuck,” it was probably downloading pandas/numpy; skip `pip -q` if you want a progress log.
- Frontend: `cd frontend && npm run build` (typecheck + bundle sanity)

`reconbot-run generate-data` uses that same backend install, not a separate tool.

---

## Next up

**Milestone 10 — Tableau dashboard**  
A Tableau workbook (Desktop or Public) for match rate, break counts/trends, and counterparties—same themes as the metrics API—in a leadership-friendly view, using **`exports/`** CSVs and/or **`recon_history.db`** as the data source.

---

### Simple flow (for demos)

1. ReconBot compares the two files and saves history (M1–M7).  
2. Results live in SQLite and **`exports/`** CSVs for reporting (M9).  
3. **Tableau** shows the executive view (M10); **React dashboard** (M8) is for day-to-day operators.
