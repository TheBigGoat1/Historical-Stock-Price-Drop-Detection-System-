from __future__ import annotations

import datetime as dt

import pandas as pd
import pandas_market_calendars as mcal


def nyse_event_window(
    event_date: dt.date,
    *,
    prev_trading_days: int = 5,
    next_trading_days: int = 1,
) -> tuple[dt.date, dt.date]:
    """
    Return (start_date, end_date) covering:
    - `prev_trading_days` trading sessions before `event_date`
    - `event_date` itself (if it is a trading day, otherwise the next session)
    - `next_trading_days` trading sessions after

    Uses NYSE calendar (handles weekends + holidays).
    """
    cal = mcal.get_calendar("NYSE")

    # Pull a generous range around event_date so we can index safely.
    # (Calendar lookups are fast; this avoids special casing edge cases.)
    start = event_date - dt.timedelta(days=60)
    end = event_date + dt.timedelta(days=60)

    sched = cal.schedule(start_date=start, end_date=end)
    if sched.empty:
        return event_date, event_date

    sessions = pd.DatetimeIndex(sched.index).date  # session dates as dt.date

    # If event_date is not a session (weekend/holiday), anchor to next session.
    try:
        anchor_idx = list(sessions).index(event_date)
    except ValueError:
        anchor_idx = int(pd.Index(sessions).searchsorted(event_date, side="left"))
        anchor_idx = min(max(anchor_idx, 0), len(sessions) - 1)

    start_idx = max(0, anchor_idx - prev_trading_days)
    end_idx = min(len(sessions) - 1, anchor_idx + next_trading_days)

    return sessions[start_idx], sessions[end_idx]

