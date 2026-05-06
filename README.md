# Historical Stock Price Drop Detection System (MVP)

Historical U.S. market downside-event research platform.

## What this is

- Historical data ingestion + normalization (intraday candles)
- Downside event detection (gap-down, flash-crash, bearish candles, relative volume)
- PostgreSQL event store with deduplication for safe re-scans
- Chart snapshot generation (PNG/JPG)
- Filtering + exports (CSV/XLSX/JSON/Parquet/ZIP)
- Lightweight Streamlit dashboard

## What this is NOT

- Not a trading bot
- Not an execution platform
- Not a prediction engine

## Timeframes (MVP)

- 5-minute
- 10-minute
- 1-hour

## Providers

- Polygon.io: intraday OHLCV (aggregates)
- Financial Modeling Prep (FMP): company metadata (sector/industry/market cap)

## Quick start (Windows / PowerShell)

### 1) Create virtualenv and install deps

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e .
```

You **must** run `pip install -e .` (from this folder). If you skip it, Python will raise:

`ModuleNotFoundError: No module named 'historic_simulator'`

**Quick workaround (no editable install)** — only adds `src` to the module path:

```powershell
cd "d:\Dev\Historic simulator"
. .\scripts\activate-dev.ps1
```

(PowerShell 5.1 note: chain commands with `;` rather than `&&`.)

### Your project is on **`D:`**, but Python still fills **`C:`**

Cloning or opening the repo on **`D:`** does **not** move every write there. Pip, installers, **`%TEMP%`**, **`%LOCALAPPDATA%`**, and Matplotlib’s font cache often still use **`C:`**. If **`C:`** is tight, you get **`[Errno 28] No space left on device`** even when **`D:`** has plenty of space.

**Keep heavy caches next to the project (example: `D:\Dev\Historic simulator`):** create temp + pip dirs under the repo, point env vars **in the same PowerShell session** before `pip` / installs, activate the venv, then install:

```powershell
cd "D:\Dev\Historic simulator"
$dir = Get-Location
$env:TEMP = Join-Path $dir ".runtime-temp"
$env:TMP  = $env:TEMP
New-Item -ItemType Directory -Force $env:TEMP | Out-Null
$env:PIP_CACHE_DIR = Join-Path $dir ".pip-cache"
New-Item -ItemType Directory -Force $env:PIP_CACHE_DIR | Out-Null
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e .
```

In **`.env`**, pin Matplotlib’s config to the project folder (already gitignored):

`MPLCONFIGDIR=.mplcache`

If pip still fails, free space or clear **`C:`** caches: `python -m pip cache purge` and clean **`%TEMP%`** — or rely on **`PIP_CACHE_DIR`** as above so new downloads avoid **`C:`**.

**PostgreSQL is separate:** the server stores all databases in its **data directory** (on a default Windows install that is almost always on **`C:`**, e.g. under `Program Files\PostgreSQL\...\data`). If Postgres reports **`DiskFull`** / **`could not extend file`** during **`create-database`**, **`C:`** (or whatever drive holds `data_directory`) needs free space — **`D:\Dev\...`** tricks do not move Postgres files. In **`psql`** connected to any DB: `SHOW data_directory;` · PowerShell: `Get-PSDrive C,D` · Free enough GB for the DB you plan to build. Longer-term options: move Postgres data to **`D:`**, bind Docker’s data volume to a folder on **`D:`**, or point **`DATABASE_URL`** at a Postgres instance already living on a spacious drive.

### 2) Configure environment variables

Copy `.env.example` to `.env` and fill in values (never commit `.env`).

### 3) Start Postgres (Docker — default dev password `2014`)

From the project root:

```powershell
docker compose up -d
```

This matches `DATABASE_URL` in `.env.example`: user `postgres`, password `2014`, database `historic_sim`, port `5432`.

If you already use a local Postgres on `5432`, change the host port in `docker-compose.yml` (e.g. `"5433:5432"`) and set `DATABASE_URL` accordingly.

**No Docker:** install PostgreSQL for Windows from [postgresql.org](https://www.postgresql.org/download/windows/), start the Windows service `postgresql-*`, ensure user/password/database match `.env`, then use `create-database` + `init-db` below.

### 4) Create PostgreSQL database (first time)

If Postgres is running locally but `.env` points at database `historic_sim` and it does not exist yet:

```powershell
python -m historic_simulator.cli create-database
```

### 4b) Initialize DB schema

If **`init-db`** / **`migrate`** fails with **`database "historic_sim" does not exist`** (or your DB name from `DATABASE_URL`), run **step 4** first: **`create-database`**.

```powershell
python -m historic_simulator.cli init-db
```

Runs **Alembic** migrations (`alembic upgrade head` under the hood), then seeds **`data_sources`** (Polygon + FMP) idempotently. Tables and **`pg_trgm`** come from the migration chain. Revision scripts live under **`migrations/`** so the folder name does not shadow the **`alembic`** Python package.

Apply migrations without seeding: `python -m historic_simulator.cli migrate`. Legacy `CREATE TABLE` path (no Alembic): `python -m historic_simulator.cli init-db --legacy-create-all`.

### 4c) Verify database connectivity

```powershell
python -m historic_simulator.cli verify-db
```

Every **`scan`** / **`universe-scan`** writes a row to **`scan_runs`** (config snapshot + final status + stats). List recent jobs:

```powershell
python -m historic_simulator.cli list-scan-runs --limit 15
```

Polygon pulls default to **calendar-month chunking** (`--calendar-chunks`); disable with **`--no-calendar-chunks`** for debugging.

- **Gap-down default** uses **NYSE regular session**: first session open vs prior session close (`--gap-mode nyse_regular`). Legacy UTC-day approximation: `--gap-mode utc_calendar_legacy`.
- **`POLYGON_MIN_REQUEST_INTERVAL_SECONDS`** in `.env` spaces HTTP calls on a shared Polygon client.
- **`list-export-runs`** lists audit rows (`export_runs`) after dashboard/CLI ZIP exports (`record_export_run` default on).

### 5) Run a scan (example)

```powershell
python -m historic_simulator.cli scan `
  --tickers AAPL,MSFT `
  --start 2020-01-01 `
  --end 2020-12-31 `
  --timeframes 5m,10m,1h
```

### 5b) Run a universe merge (S&P 500 + Nasdaq listed + Russell 3000, last 3 years)

This project can **merge and de-duplicate tickers** across:

- **`sp500`** — FMP Stable `sp500-constituent`
- **`nasdaq`** — Polygon `v3/reference/tickers` (**Nasdaq-listed**, `exchange=XNAS`, `type=CS`)
- **`russell3000`** — tries several FMP Stable/v3 paths (plan-dependent). If it fails, use `--russell-csv`.
- **`nasdaq-index`** (optional) — FMP `nasdaq-constituent` (typically an index constituent list in FMP, *not* literally every Nasdaq listing)

Always preview first (shows merged ticker count without scanning):

```powershell
python -m historic_simulator.cli universe-scan --preview-only
```

A **full** multi-year run across merged universes is **very heavy** on Polygon quota and runtime — start capped:

```powershell
python -m historic_simulator.cli universe-scan `
  --universes sp500,nasdaq,russell3000 `
  --last-years 3 `
  --max-tickers 50
```

If Russell retrieval fails on your plan, export a constituent CSV from your data vendor with a **`symbol`** column and run:

```powershell
python -m historic_simulator.cli universe-scan --russell-csv path\to\russell3000.csv --last-years 3
```

### 6) Run dashboard

```powershell
streamlit run src/historic_simulator/dashboard/app.py
```

## Repo layout

- `src/historic_simulator/providers/`: Polygon + FMP clients
- `src/historic_simulator/pipeline/`: ingestion, normalization, scan orchestration
- `src/historic_simulator/detect/`: detection engine (gap, crash, volume)
- `src/historic_simulator/db/`: SQLAlchemy models + schema init + query builder
- `src/historic_simulator/charts/`: snapshot generation
- `src/historic_simulator/export/`: export engine (CSV/XLSX/JSON/Parquet/ZIP)
- `src/historic_simulator/dashboard/`: Streamlit UI

