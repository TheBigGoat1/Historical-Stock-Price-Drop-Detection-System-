from __future__ import annotations

import datetime as dt
from typing import Any

import pandas as pd

from historic_simulator.detect.config import DetectionConfig


def detect_flash_crash(
    ticker: str,
    timeframe: str,
    bars: pd.DataFrame,
    threshold_pct: float,
    window_bars: int,
    cfg: DetectionConfig,
) -> list[dict[str, Any]]:
    """
    Detects drop from rolling max(high) to rolling min(low) over a trailing window.
    Marks an event when the drop exceeds threshold.
    """
    if bars.empty or not {"high", "low", "close"}.issubset(set(bars.columns)):
        return []

    df = bars.copy()
    roll_high = df["high"].rolling(window_bars, min_periods=window_bars).max()
    roll_low = df["low"].rolling(window_bars, min_periods=window_bars).min()

    drop_pct = (roll_low / roll_high - 1.0) * 100.0
    hits = drop_pct[drop_pct <= -abs(threshold_pct)].dropna()

    out: list[dict[str, Any]] = []
    ch = cfg.config_hash()
    for ts, v in hits.items():
        # window is [ts - (window_bars-1), ts]
        idx = df.index.get_loc(ts)
        start_ts = df.index[max(0, idx - window_bars + 1)]
        end_ts = ts
        event_date = dt.date.fromisoformat(str(end_ts.date()))

        end_row = df.loc[end_ts]
        out.append(
            {
                "ticker": ticker,
                "event_type": "flash_crash",
                "timeframe": timeframe,
                "event_start_ts": start_ts.to_pydatetime(),
                "event_end_ts": end_ts.to_pydatetime(),
                "event_date": event_date,
                "open": float(df.loc[start_ts].get("open")) if pd.notna(df.loc[start_ts].get("open")) else None,
                "high": float(df.loc[start_ts:end_ts]["high"].max()) if pd.notna(df.loc[start_ts:end_ts]["high"].max()) else None,
                "low": float(df.loc[start_ts:end_ts]["low"].min()) if pd.notna(df.loc[start_ts:end_ts]["low"].min()) else None,
                "close": float(end_row.get("close")) if pd.notna(end_row.get("close")) else None,
                "volume": float(df.loc[start_ts:end_ts]["volume"].sum()) if "volume" in df.columns else None,
                "dollar_volume": float(df.loc[start_ts:end_ts]["dollar_volume"].sum()) if "dollar_volume" in df.columns else None,
                "relative_volume": float(end_row.get("relative_volume")) if pd.notna(end_row.get("relative_volume")) else None,
                "gap_pct": None,
                "drop_pct": float(v),
                "config_hash": ch,
                "tags": {"threshold_pct": threshold_pct, "window_bars": window_bars},
            }
        )
    return out

