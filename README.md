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

If pip fails with **`No space left on device`**, free space on the drive where pip installs packages (often **`C:`** for user installs) and clear caches:  
`python -m pip cache purge`  
Removing old files under **`%TEMP%`** also helps.

If Matplotlib reports **font cache / No space left on device**, set in `.env`: `MPLCONFIGDIR=.mplcache` (folder is gitignored) or free more disk on `C:`.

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

```powershell
python -m historic_simulator.cli init-db
```

Creates tables, enables `pg_trgm`, and seeds `data_sources` (Polygon + FMP) idempotently.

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

