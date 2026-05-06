from __future__ import annotations

import datetime as dt
from typing import Any

import pandas as pd
import pandas_market_calendars as mcal

from historic_simulator.detect.config import DetectionConfig


def detect_gap_down(
    ticker: str,
    timeframe: str,
    bars: pd.DataFrame,
    threshold_pct: float,
    cfg: DetectionConfig,
) -> list[dict[str, Any]]:
    if bars.empty or "open" not in bars.columns or "close" not in bars.columns:
        return []

    if cfg.gap_mode == "utc_calendar_legacy":
        return _detect_gap_down_utc_calendar(
            ticker=ticker, timeframe=timeframe, bars=bars, threshold_pct=threshold_pct, cfg=cfg
        )
    if cfg.gap_mode == "nyse_regular":
        return _detect_gap_down_nyse_regular(
            ticker=ticker, timeframe=timeframe, bars=bars, threshold_pct=threshold_pct, cfg=cfg
        )
    raise ValueError(f"Unsupported gap_mode: {cfg.gap_mode!r} (expected nyse_regular | utc_calendar_legacy)")


def _bars_utc(bars: pd.DataFrame) -> pd.DataFrame:
    df = bars.copy().sort_index()
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    else:
        df.index = df.index.tz_convert("UTC")
    return df


def _session_date(ts: Any) -> dt.date:
    if isinstance(ts, dt.date) and not isinstance(ts, dt.datetime):
        return ts
    if isinstance(ts, pd.Timestamp):
        return ts.date()
    return pd.Timestamp(ts).date()


def _detect_gap_down_nyse_regular(
    *,
    ticker: str,
    timeframe: str,
    bars: pd.DataFrame,
    threshold_pct: float,
    cfg: DetectionConfig,
) -> list[dict[str, Any]]:
    df = _bars_utc(bars)
    if df.empty:
        return []

    start_d = _session_date(df.index.min())
    end_d = _session_date(df.index.max())
    nyse = mcal.get_calendar("NYSE")
    sched = nyse.schedule(start_date=pd.Timestamp(start_d).normalize(), end_date=pd.Timestamp(end_d).normalize())
    if sched.empty:
        return []

    sessions: list[dict[str, Any]] = []
    for market_day_ts, sess in sched.iterrows():
        mo = sess["market_open"]
        mc = sess["market_close"]
        if getattr(mo, "tzinfo", None) is None:
            mo = mo.tz_localize("UTC")
        else:
            mo = mo.tz_convert("UTC")
        if getattr(mc, "tzinfo", None) is None:
            mc = mc.tz_localize("UTC")
        else:
            mc = mc.tz_convert("UTC")

        mask = (df.index >= mo) & (df.index < mc)
        sub = df.loc[mask]
        if sub.empty:
            continue
        s_date = _session_date(market_day_ts)
        first_ts = sub.index[0]
        sessions.append(
            {
                "session_date": s_date,
                "open_px": float(sub["open"].iloc[0]),
                "close_px": float(sub["close"].iloc[-1]),
                "first_ts": first_ts.to_pydatetime(),
                "first_row_open": float(sub["open"].iloc[0]),
                "first_row_high": float(sub["high"].iloc[0]) if "high" in sub.columns else None,
                "first_row_low": float(sub["low"].iloc[0]) if "low" in sub.columns else None,
                "first_row_close": float(sub["close"].iloc[0]) if "close" in sub.columns else None,
                "first_row_volume": float(sub["volume"].iloc[0]) if "volume" in sub.columns else None,
                "dv": float(sub["dollar_volume"].iloc[0]) if "dollar_volume" in sub.columns else None,
                "rv": float(sub["relative_volume"].iloc[0]) if "relative_volume" in sub.columns else None,
            }
        )

    if len(sessions) < 2:
        return []

    out: list[dict[str, Any]] = []
    ch = cfg.config_hash()
    for i in range(1, len(sessions)):
        prev = sessions[i - 1]
        cur = sessions[i]
        prev_close = prev["close_px"]
        sess_open = cur["open_px"]
        gap_pct = (sess_open / prev_close - 1.0) * 100.0 if prev_close else 0.0
        if gap_pct > -abs(threshold_pct):
            continue
        ts = cur["first_ts"]
        out.append(
            {
                "ticker": ticker,
                "event_type": "gap_down",
                "timeframe": timeframe,
                "event_start_ts": ts,
                "event_end_ts": ts,
                "event_date": cur["session_date"],
                "open": cur["first_row_open"],
                "high": cur["first_row_high"],
                "low": cur["first_row_low"],
                "close": cur["first_row_close"],
                "volume": cur["first_row_volume"],
                "dollar_volume": cur["dv"],
                "relative_volume": cur["rv"],
                "gap_pct": float(gap_pct),
                "drop_pct": None,
                "config_hash": ch,
                "tags": {
                    "threshold_pct": threshold_pct,
                    "gap_mode": cfg.gap_mode,
                    "prev_session_close": prev_close,
                    "session_open": sess_open,
                },
            }
        )
    return out


def _detect_gap_down_utc_calendar(
    *,
    ticker: str,
    timeframe: str,
    bars: pd.DataFrame,
    threshold_pct: float,
    cfg: DetectionConfig,
) -> list[dict[str, Any]]:
    """Legacy MVP: UTC calendar-day first bar vs prior UTC day last close."""
    df = bars.copy()
    df["date"] = df.index.date

    first_bar = df.groupby("date").head(1).copy()
    prev_close = df.groupby("date").tail(1)["close"].shift(1)
    first_bar["prev_close"] = prev_close.values
    first_bar = first_bar.dropna(subset=["prev_close", "open"])

    first_bar["gap_pct"] = (first_bar["open"] / first_bar["prev_close"] - 1.0) * 100.0
    hits = first_bar[first_bar["gap_pct"] <= -abs(threshold_pct)]

    out: list[dict[str, Any]] = []
    ch = cfg.config_hash()
    for ts, row in hits.iterrows():
        event_date = dt.date.fromisoformat(str(row["date"]))
        out.append(
            {
                "ticker": ticker,
                "event_type": "gap_down",
                "timeframe": timeframe,
                "event_start_ts": ts.to_pydatetime(),
                "event_end_ts": ts.to_pydatetime(),
                "event_date": event_date,
                "open": float(row.get("open")) if pd.notna(row.get("open")) else None,
                "high": float(row.get("high")) if pd.notna(row.get("high")) else None,
                "low": float(row.get("low")) if pd.notna(row.get("low")) else None,
                "close": float(row.get("close")) if pd.notna(row.get("close")) else None,
                "volume": float(row.get("volume")) if pd.notna(row.get("volume")) else None,
                "dollar_volume": float(row.get("dollar_volume")) if pd.notna(row.get("dollar_volume")) else None,
                "relative_volume": float(row.get("relative_volume")) if pd.notna(row.get("relative_volume")) else None,
                "gap_pct": float(row["gap_pct"]),
                "drop_pct": None,
                "config_hash": ch,
                "tags": {"threshold_pct": threshold_pct, "gap_mode": "utc_calendar_legacy"},
            }
        )
    return out
