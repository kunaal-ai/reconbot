# ReconBot

Small project for **trade reconciliation**. You load two CSV files (internal book and external), the program matches trades and saves results. There is a **web UI** to see match rate, past runs, and **breaks** (things that did not match). I built it to practice full stack: Python backend + database + React front.

---

## Pictures (real app, not design mock)

Files are in **`docs/screenshots/`**. I use paths like `./docs/screenshots/...` so GitHub shows them OK.

### Main screen

Trend of match %, table of recent runs, button **Run reconciliation now**, small health for database.

![screenshot](./docs/screenshots/dashboard-3.png)

### Breaks

Filter by type and severity, page through list. Columns: trade id, counterparty, notional. So you can look at problems without opening server logs.

![screenshot](./docs/screenshots/dashboard-1.png)

### Counterparties + summary

Who has most breaks for the run you selected. Also small summary card: trades, matched, quarantine, critical/high.

![screenshot](./docs/screenshots/dashboard-2.png)

### Tableau

If you want charts in Tableau: export CSV from CLI, connect in Desktop. I wrote short notes in **[docs/TABLEAU.md](docs/TABLEAU.md)**. Photo here is two CSV linked on run id.

![screenshot](./docs/screenshots/tableau.png)

For daily work the browser UI is enough. Tableau is optional.

---

## How to run (developers)

Python backend + React frontend. Data folder is **`data/`** in repo root (CSV + SQLite). You can change paths with **`.env`** (copy from **`.env.example`**).

### What happens inside (very short)

Two CSV go in → read, check rows, bad rows go to quarantine files → reconcile → write **SQLite** (`recon_history.db`). API and React read from this DB. Tableau needs export if you use that; see doc above.

```mermaid
flowchart TB
  subgraph inputs["CSV inputs"]
    IC[internal_trades.csv]
    EC[external_trades.csv]
  end

  subgraph datagen["Optional: synthetic CSVs"]
    GD[reconbot-run generate-data]
  end

  subgraph trig["Start a run (same Python pipeline)"]
    direction TB
    T1[CLI no server: reconbot-run run-once]
    subgraph httprun["HTTP (API must be up)"]
      T2[POST /runs/]
      T3[React button Run reconciliation now]
    end
  end

  subgraph pipe["Pipeline stages"]
    direction LR
    P1[Read CSVs from disk] --> P2[Validate rows]
    P2 --> P3[Write bad rows to quarantine CSVs]
    P3 --> P4[Match trades and record breaks]
  end

  QU[(Quarantine CSVs in data/quarantine/)]
  DB[(SQLite recon_history.db)]

  subgraph read["After a run"]
    direction TB
    GET[FastAPI GET health runs metrics breaks]
    UI[React dashboard proxy api to port 8000]
    TB[Tableau or other BI optional direct DB]
  end

  GD --> IC
  GD --> EC
  IC --> P1
  EC --> P1
  T1 --> P1
  T2 --> P1
  T3 --> T2
  P3 -.-> QU
  P4 --> DB
  DB --> GET
  GET --> UI
  DB --> TB

  classDef muted fill:#f4f4f5,stroke:#71717a,color:#18181b
  classDef accent fill:#eef2ff,stroke:#6366f1,color:#18181b
  classDef data fill:#ecfeff,stroke:#0891b2,color:#18181b
  class inputs,trig,httprun,datagen,read,GD muted
  class pipe,T1,T2,T3 accent
  class IC,EC,QU,DB,TB data
```

When UI calls **Run**, it is same as **POST /runs/**. CLI **`run-once`** does same pipeline without HTTP.

```mermaid
sequenceDiagram
  autonumber
  participant R as React
  participant A as FastAPI
  participant P as Pipeline
  participant S as SQLite

  R->>A: POST /runs/ with optional JSON as_of
  A->>P: run_pipeline using Settings paths
  P->>S: store run summary and break rows
  P-->>A: RunCreatedResponse
  A-->>R: JSON with run_id and counts
  Note over R,S: Browse with GET /runs and GET /runs/id/breaks
```

### Folder map

- **`backend/`** — Python, FastAPI, pipeline code
- **`frontend/`** — Vite + React; API helpers in **`src/api.ts`**
- **`data/`** — CSV + sqlite (many files gitignored when generated)
- **`PROJECT_DETAILS.md`** — more explanation / milestones
- **`docs/TABLEAU.md`** — Tableau + **`export-tableau`**
- **`docs/screenshots/`** — images for this readme

### Need installed

- Python **3.11+**
- Node **20+**

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

Start server (stay in **`backend/`**, venv on):

```bash
uvicorn reconbot.main:create_app --factory --reload --host 127.0.0.1 --port 8000
```

Links: [health](http://127.0.0.1:8000/health) · [OpenAPI docs](http://127.0.0.1:8000/docs)

If browser cannot call API, check **`CORS_ORIGINS`** in **`.env`**.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). Dev mode proxies **`/api`** to port 8000. For production build without proxy, see **`frontend/.env.example`** (`VITE_API_BASE_URL`).

### CLI (from `backend/` with venv)

```bash
cd backend && source .venv/bin/activate

reconbot-run generate-data                    # fake data ~5k rows
reconbot-run generate-data --seed 42
# reconbot-run generate-data --rows 100000

reconbot-run run-once                         # needs both CSV
reconbot-run run-once --as-of 2025-06-15

reconbot-run export-tableau                  # CSV for Tableau → data/tableau_export/
```

This writes / updates **`recon_history.db`** and quarantine under **`data/quarantine/`** (or what you set in **`.env`**).

### Tests

```bash
cd backend && source .venv/bin/activate
pytest
cd ../frontend && npm run build
```

### Read more

- **PROJECT_DETAILS.md** — behavior detail; pytest files under **`backend/tests/`**
- **docs/TABLEAU.md** — Tableau CSV export
