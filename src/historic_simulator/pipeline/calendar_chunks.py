"""Split a date interval into contiguous calendar slices for bounded Polygon requests."""

from __future__ import annotations

import calendar
import datetime as dt
from typing import Iterable

import pandas as pd

from historic_simulator.providers.polygon import PolygonClient


def _month_end(d: dt.date) -> dt.date:
    _, last_day = calendar.monthrange(d.year, d.month)
    return dt.date(d.year, d.month, last_day)


def iter_calendar_month_slices(start: dt.date, end: dt.date) -> Iterable[tuple[dt.date, dt.date]]:
    """
    Yield `(chunk_start, chunk_end)` inclusive ranges covering [start, end] without gaps.

    First slice may be partial within its month; subsequent slices start on the next calendar day.
    """
    if start > end:
        return
    cur = start
    while cur <= end:
        mend = _month_end(cur)
        chunk_end = min(end, mend)
        yield cur, chunk_end
        if chunk_end >= end:
            break
        cur = chunk_end + dt.timedelta(days=1)


def fetch_polygon_aggregates_chunked(
    polygon: PolygonClient,
    ticker: str,
    multiplier: int,
    timespan: str,
    start: dt.date,
    end: dt.date,
    *,
    use_calendar_chunks: bool = True,
) -> pd.DataFrame:
    """
    Concatenate Polygon aggregate pages; optionally splits the date axis by calendar month
    to cap per-request payloads and simplify retries.

    Detection runs once on the merged frame so rolling metrics stay consistent across chunks.
    """
    if not use_calendar_chunks or start > end:
        return polygon.get_aggregates(ticker, multiplier, timespan, start, end)

    frames = []
    for cs, ce in iter_calendar_month_slices(start, end):
        part = polygon.get_aggregates(ticker, multiplier, timespan, cs, ce)
        if not part.empty:
            frames.append(part)
    if not frames:
        return pd.DataFrame()
    merged = pd.concat(frames)
    merged = merged[~merged.index.duplicated(keep="first")].sort_index()
    return merged
