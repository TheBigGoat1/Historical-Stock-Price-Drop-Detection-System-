from __future__ import annotations

import dataclasses
import datetime as dt
import logging
import os
import traceback
from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

import historic_simulator
from historic_simulator.config import Settings
from historic_simulator.charts.snapshots import SnapshotSpec, save_candlestick_snapshot
from historic_simulator.db.engine import create_engine_from_settings
from historic_simulator.db.ops import (
    get_company_id,
    insert_events_dedup,
    list_events_missing_snapshots,
    set_event_snapshot,
    upsert_company,
)
from historic_simulator.db.run_ops import begin_scan_run, finalize_scan_run
from historic_simulator.detect import DetectionConfig, detect_events
from historic_simulator.pipeline.calendar_chunks import fetch_polygon_aggregates_chunked
from historic_simulator.providers import FmpClient, PolygonClient
from historic_simulator.utils.market_cap import market_cap_bucket
from historic_simulator.utils.trading_calendar import nyse_event_window

logger = logging.getLogger(__name__)


TIMEFRAMES: dict[str, tuple[int, str]] = {
    "5m": (5, "minute"),
    "10m": (10, "minute"),
    "1h": (1, "hour"),
}


@dataclass(frozen=True)
class ScanConfig:
    tickers: list[str]
    start: dt.date
    end: dt.date
    timeframes: list[str]
    #: Split Polygon pulls by calendar month, then merge bars before detection.
    use_calendar_chunks: bool = True
    detection: DetectionConfig = DetectionConfig()


def scan_run_config_record(cfg: ScanConfig) -> dict:
    """JSON-serializable snapshot stored on `scan_runs.config_json`."""
    return {
        "app_version": historic_simulator.__version__,
        "tickers_count": len(cfg.tickers),
        "tickers": cfg.tickers,
        "window_start": cfg.start.isoformat(),
        "window_end": cfg.end.isoformat(),
        "timeframes": cfg.timeframes,
        "detection": dataclasses.asdict(cfg.detection),
        "detection_hash": cfg.detection.config_hash(),
        "polygon_calendar_chunks": cfg.use_calendar_chunks,
    }


def run_scan(settings: Settings, cfg: ScanConfig) -> dict:
    engine = create_engine_from_settings(settings)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    polygon = PolygonClient(
        api_key=settings.polygon_api_key,
        min_request_interval_seconds=settings.polygon_min_request_interval_seconds,
    )
    fmp = FmpClient(api_key=settings.fmp_api_key)

    stats: dict = {
        "scan_run_id": None,
        "tickers_requested": len(cfg.tickers),
        "cells_ok": 0,
        "cells_failed": [],
        "events_inserted": 0,
        "events_detected": 0,
        "snapshots_written": 0,
    }

    run_id: int
    fatal = False

    with SessionLocal() as session:
        run = begin_scan_run(session, scan_run_config_record(cfg))
        session.commit()
        run_id = int(run.id)
        stats["scan_run_id"] = run_id
        logger.info("scan_run_started id=%s tickers=%s", run_id, len(cfg.tickers))

        try:
            for ticker in cfg.tickers:
                _ensure_company(session, fmp=fmp, ticker=ticker)
                company_id = get_company_id(session, ticker)
                if company_id is None:
                    logger.warning("skip ticker (no company_id): %s", ticker)
                    continue

                for tf in cfg.timeframes:
                    if tf not in TIMEFRAMES:
                        raise ValueError(f"Unsupported timeframe: {tf}")
                    mult, span = TIMEFRAMES[tf]
                    try:
                        bars = fetch_polygon_aggregates_chunked(
                            polygon,
                            ticker=ticker,
                            multiplier=mult,
                            timespan=span,
                            start=cfg.start,
                            end=cfg.end,
                            use_calendar_chunks=cfg.use_calendar_chunks,
                        )
                        events = detect_events(
                            ticker=ticker.upper(), timeframe=tf, bars=bars, cfg=cfg.detection
                        )

                        for e in events:
                            e["company_id"] = company_id
                            e["has_snapshot"] = False

                        stats["events_detected"] += len(events)
                        inserted = insert_events_dedup(session, events)
                        stats["events_inserted"] += inserted

                        stats["snapshots_written"] += _generate_missing_snapshots(
                            session=session,
                            polygon=polygon,
                            charts_dir=settings.charts_dir,
                            ticker=ticker,
                            timeframe=tf,
                            config_hash=cfg.detection.config_hash(),
                            scan_start=cfg.start,
                            scan_end=cfg.end,
                        )

                        session.commit()
                        stats["cells_ok"] += 1
                    except Exception as ex:
                        logger.exception("scan_cell_failed ticker=%s tf=%s", ticker, tf)
                        stats["cells_failed"].append(f"{ticker}:{tf}:{ex.__class__.__name__}:{ex}")
                        session.rollback()
        except Exception:
            fatal = True
            stats["fatal_error"] = traceback.format_exc()
            logger.exception("scan_run_fatal id=%s", run_id)
            session.rollback()
        finally:
            if fatal:
                status = "failed"
            elif stats["cells_failed"]:
                status = "completed_with_errors"
            else:
                status = "completed"
            finalize_scan_run(session, run_id, status=status, stats_json=stats)
            session.commit()

    return stats


def _generate_missing_snapshots(
    *,
    session: Session,
    polygon: PolygonClient,
    charts_dir: str,
    ticker: str,
    timeframe: str,
    config_hash: str,
    scan_start: dt.date,
    scan_end: dt.date,
) -> int:
    """
    Creates chart snapshots for events without snapshots.

    Window (trading-day accurate, NYSE calendar):
    - up to 5 previous trading days
    - event day
    - 1 trading day after

    Returns count of snapshots written.
    """
    missing = list_events_missing_snapshots(
        session,
        ticker=ticker,
        timeframe=timeframe,
        config_hash=config_hash,
        date_start=scan_start,
        date_end=scan_end,
        limit=500,
    )
    if not missing:
        return 0

    mult, span = TIMEFRAMES[timeframe]
    count = 0

    for ev in missing:
        win_start, win_end = nyse_event_window(ev.event_date, prev_trading_days=5, next_trading_days=1)

        bars = polygon.get_aggregates(
            ticker=ticker,
            multiplier=mult,
            timespan=span,
            start=win_start,
            end=win_end,
        )
        if bars.empty:
            continue

        safe_ticker = ev.ticker.upper()
        out_dir = os.path.join(charts_dir, safe_ticker, ev.event_type, ev.timeframe)
        fname = f"{ev.event_date.isoformat()}__{ev.id}.png"
        out_path = os.path.join(out_dir, fname)

        title = f"{ev.event_type} ({ev.event_date.isoformat()})"
        spec = SnapshotSpec(ticker=safe_ticker, timeframe=ev.timeframe, title=title, output_path=out_path)
        saved = save_candlestick_snapshot(bars, spec)
        set_event_snapshot(session, event_id=int(ev.id), snapshot_path=saved)
        count += 1

    return count


def _ensure_company(session: Session, *, fmp: FmpClient, ticker: str) -> None:
    ticker = ticker.upper().strip()
    profile = fmp.get_company_profile(ticker)
    if not profile:
        upsert_company(
            session,
            ticker=ticker,
            fields={
                "name": None,
                "exchange": None,
                "sector": None,
                "industry": None,
                "market_cap": None,
                "market_cap_bucket": None,
                "metadata_json": {},
            },
        )
        session.commit()
        return

    mc = profile.get("mktCap") or profile.get("marketCap")
    try:
        mc_f = float(mc) if mc is not None else None
    except Exception:
        mc_f = None

    fields = {
        "name": profile.get("companyName") or profile.get("name"),
        "exchange": profile.get("exchangeShortName") or profile.get("exchange"),
        "sector": profile.get("sector"),
        "industry": profile.get("industry"),
        "market_cap": mc_f,
        "market_cap_bucket": market_cap_bucket(mc_f),
        "metadata_json": profile,
    }
    upsert_company(session, ticker=ticker, fields=fields)
    session.commit()
