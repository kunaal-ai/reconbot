# ReconBot

Trade reconciliation backend (FastAPI) and dashboard frontend (React). See **PROJECT_DETAILS.md** for a short human overview.

## Repo layout

- `backend/` — Python package `reconbot`, API and reconciliation pipeline
- `frontend/` — Vite + React + TypeScript
- `data/` — local CSVs and SQLite (gitignored when generated)
- `PROJECT_DETAILS.md` — what’s built and what’s done so far

## Prerequisites

- Python **3.11+**
- Node **20+** (or current LTS)

## Backend setup

```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

The first install may take a minute while pandas/numpy download; avoid `pip install -q` if you want to see progress.

Run API (from `backend/` with venv active):

```bash
uvicorn reconbot.main:create_app --factory --reload --host 127.0.0.1 --port 8000
```

- [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health) — liveness + `database_ok`
- [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) — OpenAPI (`POST /runs/`, `GET /runs/`, metrics, …)
- CORS allows Vite dev origins by default; override with `CORS_ORIGINS` in `.env`

### Config

Copy `.env.example` from the repo root to `.env` (root or `backend/`). Paths default to `data/` under the repo root.

**Tableau / BI handoff:** with **`EXPORT_HANDOFF_ENABLED=true`** (default), each reconciliation run writes **`exports/run_<id>_summary.csv`** and **`exports/run_<id>_breaks.csv`**. Disable with **`EXPORT_HANDOFF_ENABLED=false`** if you do not want CSV output. Re-export a run: **`POST /runs/{id}/export`** (see OpenAPI docs).

## Frontend setup

```bash
cd frontend
npm install
npm run dev
```

Dev server defaults to [http://127.0.0.1:5173](http://127.0.0.1:5173). With **`npm run dev`**, API calls use **`/api/...`**, which Vite **proxies** to `http://127.0.0.1:8000` — start the backend on port 8000 first. For a static build served without that proxy, set **`VITE_API_BASE_URL`** (see `frontend/.env.example`).

The dashboard loads runs, metrics, and breaks; use **Run reconciliation now** to call `POST /runs/`.

## Tests

Run these **after** `pip install -e ".[dev]"` in `backend/` (same venv as the CLI). The first pip run may sit quiet for a bit if you used `-q`; without `-q` you’ll see downloads.

```bash
cd backend && source .venv/bin/activate
pytest
cd ../frontend && npm run build
```

## Loader (Milestone 2)

From Python (after `pip install -e ".[dev]"`):

```python
from pathlib import Path
from reconbot.config import get_settings
from reconbot.engine.loader import load_trades_pair

s = get_settings()
r = load_trades_pair(s.internal_trades_path, s.external_trades_path, quarantine_dir=s.quarantine_dir)
# r.internal, r.external — clean DataFrames; r.quarantine_path if any row failed
```

Invalid rows go to `data/quarantine/` (see `QUARANTINE_DIR` in `.env.example`).

## Reconciliation (Milestone 3)

After loading clean frames, run the engine (pure pandas — no DB):

```python
from datetime import date
from reconbot.engine.reconciler import reconcile

results, summary = reconcile(
    loaded.internal,
    loaded.external,
    as_of=date.today(),
    quarantine_count=loaded.quarantine_rows,
)
# summary["total_trades"] = distinct trade_id count (union of both books)
# summary["match_rate_pct"] = matched rows / total_trades
```

Price tolerance defaults to **0.01**; pass `price_tolerance=` to override.

## SQLite (Milestone 4)

- Schema: `reconbot.db.schema` / `ReconRepository(path=settings.database_path)`.
- After `reconcile`, call `repo.insert_run(summary=..., duration_seconds=...)`, then `repo.save_breaks(run_id, results_df)` — **matched** rows are not stored in `breaks` (keeps the table smaller).

## CLI

**Generate synthetic trades** (writes to `data/` by default; needs the backend venv / install above):

```bash
cd backend && source .venv/bin/activate
reconbot-run generate-data              # default 5,000 rows — small and fast
reconbot-run generate-data --seed 42    # reproducible
# reconbot-run generate-data --rows 100000   # when you want a heavier file
```

**Run full pipeline** (needs `data/internal_trades.csv` + `data/external_trades.csv` — create with `generate-data` first):

```bash
reconbot-run run-once
reconbot-run run-once --as-of 2025-06-15
```

Writes/updates `data/recon_history.db` (or `DATABASE_PATH` from `.env`).

**Daily scheduler** (APScheduler): same clock as `SCHEDULE_*` in `.env`.

```bash
# Dedicated process (blocking until Ctrl+C)
reconbot-run scheduler
```

Or set **`SCHEDULE_ENABLED=true`** so uvicorn starts a background scheduler alongside the API. Missing input CSVs only log a warning for that tick.
