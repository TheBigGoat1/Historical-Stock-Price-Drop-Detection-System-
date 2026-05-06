from __future__ import annotations

from typing import Any

import pandas as pd

from historic_simulator.detect.config import DetectionConfig
from historic_simulator.detect.gap_down import detect_gap_down
from historic_simulator.detect.intraday_crash import detect_flash_crash
from historic_simulator.detect.rel_volume import add_relative_volume


def detect_events(
    ticker: str,
    timeframe: str,
    bars: pd.DataFrame,
    cfg: DetectionConfig,
) -> list[dict[str, Any]]:
    """
    Input `bars` is indexed by UTC timestamp and includes open/high/low/close/volume.
    Returns a list of event dicts ready for DB insertion.
    """
    if bars.empty:
        return []

    bars = bars.copy()
    bars = add_relative_volume(bars, lookback_bars=cfg.rel_vol_lookback_bars)

    out: list[dict[str, Any]] = []
    out.extend(detect_gap_down(ticker=ticker, timeframe=timeframe, bars=bars, threshold_pct=cfg.gap_down_threshold_pct, cfg=cfg))
    out.extend(
        detect_flash_crash(
            ticker=ticker,
            timeframe=timeframe,
            bars=bars,
            threshold_pct=cfg.flash_crash_threshold_pct,
            window_bars=cfg.flash_crash_window_bars,
            cfg=cfg,
        )
    )
    return out

