# Tableau

I don’t ship a workbook in git—just a way to get the **same** `run_log` / `breaks` data the app uses into Tableau when I want charts outside the React UI.

## What I added

- **`reconbot-run export-tableau`** — dumps **`data/tableau_export/run_log.csv`** and **`breaks.csv`** (honors **`DATABASE_PATH`** in **`.env`**).  
  Override folder: **`reconbot-run export-tableau --out-dir /path`**.

Run at least one recon first (`run-once`, **POST /runs/**, or **Run reconciliation now**). After new runs I re-export, then refresh the Tableau data source.

**Schema:** `backend/reconbot/db/schema.py`.

## How I connect (Desktop)

My Tableau build had **no “SQLite” under To a file**, so I use **CSV + Text file**.

1. **Connect → Text file** → **`run_log.csv`** first.  
2. On **Data Source**, **Connections → Add → Text file** → **`breaks.csv`**.  
3. Relate / join **`breaks.run_id`** = **`run_log.id`**.

Only one file picker at step one is normal; the second file comes from **Add**.

If **Add** doesn’t exist, second data source + blending on those fields works—just clunkier.

## JDBC (optional)

If I point Tableau at the **`.db`** directly: drop **[sqlite-jdbc](https://github.com/xerial/sqlite-jdbc/releases)** in **`~/Library/Tableau/Drivers`** (Mac), restart Desktop, **Other Databases (JDBC)**, URL like **`jdbc:sqlite:/full/path/to/recon_history.db`**. If it fights me, I stick to CSV export.

## What I charted (ideas)

Line: **`run_timestamp`** vs **`match_rate_pct`**. Bars: **`break_type`** counts. Table: latest **`run_log`** KPIs. Breaks by **`counterparty`** for the selected run—same story as the dashboard, different tool.

**`data/tableau_export/*.csv`** stays gitignored.
