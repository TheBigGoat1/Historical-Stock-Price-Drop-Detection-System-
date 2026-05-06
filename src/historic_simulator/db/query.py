from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Iterable

from sqlalchemy import Select, and_, select

from historic_simulator.db.models import Company, PriceDropEvent


@dataclass(frozen=True)
class EventFilters:
    date_start: dt.date | None = None
    date_end: dt.date | None = None
    exchange: str | None = None
    market_cap_bucket: str | None = None
    sector: str | None = None
    industry: str | None = None
    ticker: str | None = None
    timeframe: str | None = None
    event_type: str | None = None

    min_drop_pct: float | None = None
    min_gap_pct: float | None = None
    min_relative_volume: float | None = None
    min_dollar_volume: float | None = None

    has_snapshot: bool | None = None


def build_events_query(filters: EventFilters) -> Select:
    e = PriceDropEvent
    c = Company

    stmt = select(
        e.id,
        e.ticker,
        e.event_type,
        e.timeframe,
        e.event_start_ts,
        e.event_end_ts,
        e.event_date,
        e.drop_pct,
        e.gap_pct,
        e.relative_volume,
        e.dollar_volume,
        e.snapshot_path,
        e.has_snapshot,
        c.exchange,
        c.sector,
        c.industry,
        c.market_cap,
        c.market_cap_bucket,
        c.name,
    ).join(c, c.id == e.company_id)

    where = []
    if filters.date_start:
        where.append(e.event_date >= filters.date_start)
    if filters.date_end:
        where.append(e.event_date <= filters.date_end)
    if filters.exchange:
        where.append(c.exchange == filters.exchange)
    if filters.market_cap_bucket:
        where.append(c.market_cap_bucket == filters.market_cap_bucket)
    if filters.sector:
        where.append(c.sector == filters.sector)
    if filters.industry:
        where.append(c.industry == filters.industry)
    if filters.ticker:
        where.append(e.ticker == filters.ticker.upper())
    if filters.timeframe:
        where.append(e.timeframe == filters.timeframe)
    if filters.event_type:
        where.append(e.event_type == filters.event_type)

    if filters.min_drop_pct is not None:
        where.append(e.drop_pct <= -abs(filters.min_drop_pct))
    if filters.min_gap_pct is not None:
        where.append(e.gap_pct <= -abs(filters.min_gap_pct))
    if filters.min_relative_volume is not None:
        where.append(e.relative_volume >= filters.min_relative_volume)
    if filters.min_dollar_volume is not None:
        where.append(e.dollar_volume >= filters.min_dollar_volume)
    if filters.has_snapshot is not None:
        where.append(e.has_snapshot == filters.has_snapshot)

    if where:
        stmt = stmt.where(and_(*where))

    return stmt.order_by(e.event_start_ts.desc())

