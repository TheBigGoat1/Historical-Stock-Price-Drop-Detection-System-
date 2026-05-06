from __future__ import annotations

import pandas as pd


def add_relative_volume(bars: pd.DataFrame, lookback_bars: int) -> pd.DataFrame:
    """
    Adds:
    - dollar_volume = close * volume
    - relative_volume = volume / rolling_mean(volume)
    """
    df = bars.copy()
    if "close" in df.columns and "volume" in df.columns:
        df["dollar_volume"] = df["close"] * df["volume"]
        base = df["volume"].rolling(lookback_bars, min_periods=max(5, lookback_bars // 4)).mean()
        df["relative_volume"] = df["volume"] / base
    else:
        df["dollar_volume"] = pd.NA
        df["relative_volume"] = pd.NA
    return df

