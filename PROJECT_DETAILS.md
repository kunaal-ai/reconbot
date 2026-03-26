# ReconBot — project details

**Note:** Current code has **no** scheduler inside the app and **no** old “export handoff” CSV pipeline. You still have React UI + **`export-tableau`** for Tableau. Main readme is **README.md** (with screenshots in **`docs/screenshots/`**).

---

## What this is

Two trade CSV files go in. The program validates, quarantines bad rows, reconciles, stores in **SQLite**, and you look at results in a **browser** or call **REST API**. Same idea as doing recon in Excel but with a small tool around it.

Maybe later: PDF for one run summary (not done yet).

---

## Why I made it

Many teams still reconcile in spreadsheets. I wanted one place that runs the match, keeps history in a database, and shows breaks in a normal UI—not only CSV and log files.

---

## What is already built (milestones)

I kept milestone names so I remember the order I coded.

**0 — start**

- Python package **`reconbot`**, settings from **`.env`**, FastAPI with **`/health`**.
- Frontend: Vite + React + TypeScript.
- README + this file.

**1 — fake data**

- **`reconbot.datagen`**: writes internal + external CSV (row count, error rate you choose).
- CLI: **`reconbot-run generate-data`**. Tests: **`test_datagen.py`**.

**2 — loader + quarantine**

- **`reconbot.engine.loader.load_trades_pair`**: validation, quarantine file for bad rows.
- Tests: **`test_loader.py`**.

**3 — reconciler**

- **`reconbot.engine.reconciler.reconcile`**: DataFrame of breaks + summary (match %, counts by type, severity).
- Tests: **`test_reconciler.py`**.

**4 — SQLite**

- Tables **`run_log`**, **`breaks`**. **`ReconRepository`** for insert/query.
- Tests: **`test_repository.py`**.

**5 — pipeline + CLI run**

- **`reconbot.services.pipeline.run_pipeline`**: load → reconcile → save DB.
- CLI: **`reconbot-run run-once`**. Tests: **`test_pipeline.py`**.

**6 — API**

- **`GET /health`**, **`POST /runs/`**, **`GET /runs/`**, **`GET /runs/{id}`**, **`GET /runs/{id}/breaks`**, metrics routes.
- CORS from **`CORS_ORIGINS`**. Tests: **`test_api.py`**.

**7 — React dashboard**

- **`frontend/src/api.ts`**: types + fetch in one file.
- UI: health, button to run recon, trend, run list, breaks (filter + pages). Dev: Vite sends **`/api`** to backend.
- Frontend test is only **`npm run build`** in CI sense; Python has pytest.

**8 — Tableau (optional)**

- **`docs/TABLEAU.md`**. CLI: **`reconbot-run export-tableau`** → **`data/tableau_export/`** (also JDBC idea there if you want).

---

## How I run it locally

1. **Backend:** `cd backend`, venv, `pip install -e ".[dev]"`, then  
   `uvicorn reconbot.main:create_app --factory --reload --host 127.0.0.1 --port 8000`
2. **Frontend:** `cd frontend`, `npm install`, `npm run dev` → [http://127.0.0.1:5173](http://127.0.0.1:5173)
3. **Data:** **`reconbot-run generate-data`** then **`run-once`**, or press **Run reconciliation now** in UI.

Health: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health) · API docs: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

**Scheduling:** not in the app. Use **cron** (or anything) to call **`reconbot-run run-once`** if you need repeat runs.

---

## Tests

- Backend: `cd backend && pytest` (**47** tests last time I checked).
- Frontend: `cd frontend && npm run build`

---

## Maybe later

- PDF export for one run.
- Extra CSV columns or a cron that calls **`export-tableau`** if reporting needs grow.

---

## Short flow (for memory)

1. CSV in → load + quarantine → reconcile → **SQLite**.
2. **FastAPI** + **React** for day-to-day.
3. **Tableau** only if you want — **`export-tableau`** + **docs/TABLEAU.md**.
