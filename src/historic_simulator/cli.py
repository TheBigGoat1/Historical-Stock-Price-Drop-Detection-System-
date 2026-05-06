from __future__ import annotations

import datetime as dt
import logging
from pathlib import Path
from typing import Optional

import typer
from rich import print
from sqlalchemy import inspect, text

from historic_simulator.config import get_settings
from historic_simulator.db.bootstrap import ensure_database
from historic_simulator.db.engine import create_engine_from_settings
from historic_simulator.db.schema import bootstrap_after_migrations, init_db
from historic_simulator.detect import DetectionConfig
from historic_simulator.pipeline.scan import ScanConfig, run_scan
from historic_simulator.providers import FmpClient, PolygonClient
from historic_simulator.universe import resolve_universe_tickers

app = typer.Typer(add_completion=False, no_args_is_help=True)


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _print_missing_database_hint(exc: BaseException) -> None:
    s = str(exc).lower()
    if "database" in s and "does not exist" in s:
        print(
            "[yellow]Hint:[/yellow] The database from DATABASE_URL is missing. "
            "Create it with: [bold]python -m historic_simulator.cli create-database[/bold]"
        )


def _print_postgres_disk_full_hint(exc: BaseException) -> None:
    """Postgres writes to its *data directory* — often C: — not the Python project folder."""
    s = str(exc).lower()
    if (
        "diskfull" in s
        or "could not extend" in s
        or ("no space left" in s and "device" in s)
    ):
        print(
            "[yellow]PostgreSQL disk hint:[/yellow] This failure is from the [bold]Postgres server[/bold] "
            "(its data directory, usually under [bold]C:[/bold] on Windows). "
            "Free space on [bold]that[/bold] drive — or reinstall/move Postgres data to [bold]D:[/bold]. "
            "Putting the repo on [bold]D:[/bold] does not redirect Postgres files. "
            "In psql: [bold]SHOW data_directory;[/bold] — check free space: [bold]Get-PSDrive C,D[/bold]"
        )


def _alembic_upgrade(revision: str = "head") -> None:
    """Load Alembic lazily so other CLI commands work when Alembic is not installed."""
    try:
        from alembic import command
        from alembic.config import Config
    except ImportError as e:
        raise RuntimeError(
            "Alembic is required for migrations. Install dependencies: pip install alembic"
        ) from e
    cfg = Config(str(_project_root() / "alembic.ini"))
    command.upgrade(cfg, revision)


@app.command("create-database")
def create_database_cmd() -> None:
    """Create PostgreSQL database named in DATABASE_URL if missing (connects via `postgres`)."""
    settings = get_settings()
    try:
        created, name = ensure_database(settings.database_url)
    except Exception as e:
        print(f"[red]Failed:[/red] {e}")
        _print_postgres_disk_full_hint(e)
        raise typer.Exit(code=1) from e
    if created:
        print(f"[green]Created database[/green] `{name}`")
    else:
        print(f"[cyan]Already exists[/cyan]: `{name}`")
    print("Next: python -m historic_simulator.cli init-db")


@app.command("migrate")
def migrate_cmd(revision: str = typer.Argument("head", help="Alembic target revision")) -> None:
    """Apply Alembic migrations only (no data seed)."""
    try:
        _alembic_upgrade(revision)
    except Exception as e:
        print(f"[red]Migration failed:[/red] {e}")
        _print_missing_database_hint(e)
        _print_postgres_disk_full_hint(e)
        raise typer.Exit(code=1) from e
    print("[green]Migrations applied.[/green]")


@app.command("init-db")
def init_db_cmd(
    legacy_create_all: bool = typer.Option(
        False,
        "--legacy-create-all",
        help="Use SQLAlchemy create_all + extension instead of Alembic (avoid for prod).",
    ),
) -> None:
    settings = get_settings()
    engine = create_engine_from_settings(settings)
    if legacy_create_all:
        init_db(engine)
    else:
        try:
            _alembic_upgrade("head")
        except Exception as e:
            print(f"[red]Migration failed:[/red] {e}")
            _print_missing_database_hint(e)
            _print_postgres_disk_full_hint(e)
            raise typer.Exit(code=1) from e
        bootstrap_after_migrations(engine)
    print("[green]DB initialized.[/green]")


@app.command("verify-db")
def verify_db_cmd() -> None:
    """Ping PostgreSQL and list application tables (quick functional check)."""
    settings = get_settings()
    engine = create_engine_from_settings(settings)
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
    except Exception as e:
        print(f"[red]Verify failed:[/red] {e}")
        _print_missing_database_hint(e)
        _print_postgres_disk_full_hint(e)
        raise typer.Exit(code=1) from e
    insp = inspect(engine)
    names = sorted(insp.get_table_names())
    print("[green]Database connection OK[/green].")
    print(f"Tables ({len(names)}): {', '.join(names)}")
    if "data_sources" not in names:
        print("[yellow]Run `init-db` to create tables and seed reference data.[/yellow]")
        return
    with engine.connect() as c:
        n = c.execute(text("SELECT COUNT(*) FROM data_sources")).scalar_one()
        print(f"data_sources rows: {n}")


@app.command("list-scan-runs")
def list_scan_runs_cmd(limit: int = typer.Option(15, help="Latest N runs")) -> None:
    """Show recent scan job records (audit / ops)."""
    settings = get_settings()
    engine = create_engine_from_settings(settings)
    with engine.connect() as c:
        rows = c.execute(
            text(
                "SELECT id, status, started_at, finished_at, "
                "(config_json->>'tickers_count') AS tickers, "
                "(stats_json->>'events_inserted') AS inserted "
                "FROM scan_runs ORDER BY id DESC LIMIT :lim"
            ),
            {"lim": limit},
        ).all()
    if not rows:
        print("[yellow]No scan_runs rows yet.[/yellow]")
        return
    for r in rows:
        print(
            f"id={r[0]} status={r[1]} started={r[2]} finished={r[3]} "
            f"tickers={r[4]} events_inserted={r[5]}"
        )


@app.command("list-export-runs")
def list_export_runs_cmd(limit: int = typer.Option(15, help="Latest N exports")) -> None:
    """Show recent ZIP export audit rows."""
    settings = get_settings()
    engine = create_engine_from_settings(settings)
    with engine.connect() as c:
        rows = c.execute(
            text(
                "SELECT id, created_at, output_path, "
                "COALESCE(filters_json->>'row_count_exported','?') AS n "
                "FROM export_runs ORDER BY id DESC LIMIT :lim"
            ),
            {"lim": limit},
        ).all()
    if not rows:
        print("[yellow]No export_runs rows yet.[/yellow]")
        return
    for r in rows:
        print(f"id={r[0]} created={r[1]} rows={r[3]} zip={r[2]}")


@app.command("scan")
def scan_cmd(
    tickers: str = typer.Option(..., help="Comma-separated tickers, e.g. AAPL,MSFT"),
    start: str = typer.Option(..., help="Start date ISO YYYY-MM-DD"),
    end: str = typer.Option(..., help="End date ISO YYYY-MM-DD"),
    timeframes: str = typer.Option("5m,10m,1h", help="Comma-separated: 5m,10m,1h"),
    gap_mode: str = typer.Option(
        "nyse_regular",
        help="gap_down: nyse_regular (NYSE sessions) or utc_calendar_legacy",
    ),
    gap_down_threshold_pct: float = typer.Option(20.0, help="Gap-down threshold % (absolute)"),
    flash_crash_threshold_pct: float = typer.Option(20.0, help="Flash-crash threshold % (absolute)"),
    flash_crash_window_bars: int = typer.Option(6, help="Trailing bars for crash window"),
    calendar_chunks: bool = typer.Option(
        True,
        "--calendar-chunks/--no-calendar-chunks",
        help="Merge Polygon pulls per calendar month (recommended for long ranges).",
    ),
) -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        force=True,
    )
    settings = get_settings()
    try:
        start_d = dt.date.fromisoformat(start.strip())
        end_d = dt.date.fromisoformat(end.strip())
    except ValueError:
        print("[red]Invalid --start/--end[/red]; use ISO dates like 2024-01-01")
        raise typer.Exit(code=1) from None
    if gap_mode not in {"nyse_regular", "utc_calendar_legacy"}:
        print("[red]gap_mode must be nyse_regular or utc_calendar_legacy[/red]")
        raise typer.Exit(code=1)
    det = DetectionConfig(
        gap_mode=gap_mode,
        gap_down_threshold_pct=gap_down_threshold_pct,
        flash_crash_threshold_pct=flash_crash_threshold_pct,
        flash_crash_window_bars=flash_crash_window_bars,
    )
    cfg = ScanConfig(
        tickers=[t.strip().upper() for t in tickers.split(",") if t.strip()],
        start=start_d,
        end=end_d,
        timeframes=[t.strip() for t in timeframes.split(",") if t.strip()],
        use_calendar_chunks=calendar_chunks,
        detection=det,
    )
    stats = run_scan(settings, cfg)
    print(stats)


@app.command("universe-scan")
def universe_scan_cmd(
    universes: str = typer.Option(
        "sp500,nasdaq,russell3000",
        help="Comma-separated: sp500, nasdaq (Polygon XNAS listed), russell3000, or nasdaq-index (FMP)",
    ),
    start: Optional[str] = typer.Option(None, help="Start date ISO YYYY-MM-DD; default: --last-years before --end"),
    end: Optional[str] = typer.Option(None, help="End date ISO YYYY-MM-DD; default: today"),
    last_years: int = typer.Option(3, help="When --start omitted, scan this many years back from --end"),
    russell_csv: Optional[str] = typer.Option(
        None,
        help="Optional CSV with a 'symbol' column for Russell 3000 if FMP Russell endpoint is unavailable",
    ),
    max_tickers: Optional[int] = typer.Option(
        None,
        help="Cap number of tickers after merge (useful for testing before a full multi-year run)",
    ),
    preview_only: bool = typer.Option(False, help="Only resolve universes and print counts; do not scan"),
    timeframes: str = typer.Option("5m,10m,1h", help="Comma-separated: 5m,10m,1h"),
    gap_mode: str = typer.Option(
        "nyse_regular",
        help="gap_down: nyse_regular or utc_calendar_legacy",
    ),
    gap_down_threshold_pct: float = typer.Option(20.0, help="Gap-down threshold % (absolute)"),
    flash_crash_threshold_pct: float = typer.Option(20.0, help="Flash-crash threshold % (absolute)"),
    flash_crash_window_bars: int = typer.Option(6, help="Trailing bars for crash window"),
    calendar_chunks: bool = typer.Option(
        True,
        "--calendar-chunks/--no-calendar-chunks",
        help="Merge Polygon pulls per calendar month (recommended for long ranges).",
    ),
) -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        force=True,
    )
    try:
        from dateutil.relativedelta import relativedelta
    except ModuleNotFoundError as e:
        print(
            "[red]Missing `python-dateutil`. Run:[/red] pip install python-dateutil   "
            "[dim](or: pip install -r requirements.txt)[/dim]"
        )
        raise typer.Exit(code=1) from e

    settings = get_settings()
    fmp = FmpClient(api_key=settings.fmp_api_key)
    polygon = PolygonClient(
        api_key=settings.polygon_api_key,
        min_request_interval_seconds=settings.polygon_min_request_interval_seconds,
    )

    universe_list = [u.strip() for u in universes.split(",") if u.strip()]
    tickers = resolve_universe_tickers(fmp, polygon, universe_list, russell_csv=russell_csv)
    if max_tickers is not None:
        tickers = tickers[: max(0, max_tickers)]

    print(
        "[cyan]Universes[/cyan]: "
        + ", ".join(universe_list)
        + f" → [bold]{len(tickers):,}[/bold] merged unique tickers"
    )
    if preview_only:
        return

    def _iso(name: str, raw: str | None) -> dt.date | None:
        if raw is None or raw.strip() == "":
            return None
        try:
            return dt.date.fromisoformat(raw.strip())
        except ValueError:
            print(f"[red]Invalid {name}[/red]; expected YYYY-MM-DD, got {raw!r}")
            raise typer.Exit(code=1) from None

    end_d = _iso("--end", end) or dt.date.today()
    start_d = _iso("--start", start) or (end_d - relativedelta(years=last_years))
    if gap_mode not in {"nyse_regular", "utc_calendar_legacy"}:
        print("[red]gap_mode must be nyse_regular or utc_calendar_legacy[/red]")
        raise typer.Exit(code=1)
    det = DetectionConfig(
        gap_mode=gap_mode,
        gap_down_threshold_pct=gap_down_threshold_pct,
        flash_crash_threshold_pct=flash_crash_threshold_pct,
        flash_crash_window_bars=flash_crash_window_bars,
    )
    cfg = ScanConfig(
        tickers=tickers,
        start=start_d,
        end=end_d,
        timeframes=[t.strip() for t in timeframes.split(",") if t.strip()],
        use_calendar_chunks=calendar_chunks,
        detection=det,
    )
    stats = run_scan(settings, cfg)
    print(stats)


def main() -> None:
    app()


if __name__ == "__main__":
    main()

