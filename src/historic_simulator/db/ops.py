from __future__ import annotations

import datetime as dt
from typing import Any, Iterable, Sequence

from sqlalchemy import Engine, Select, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from historic_simulator.db.models import Company, PriceDropEvent


def upsert_company(session: Session, *, ticker: str, fields: dict[str, Any]) -> Company:
    stmt = (
        insert(Company)
        .values(ticker=ticker.upper(), **fields)
        .on_conflict_do_update(
            index_elements=[Company.ticker],
            set_={k: v for k, v in fields.items()},
        )
        .returning(Company.id)
    )
    company_id = session.execute(stmt).scalar_one()
    return session.get(Company, company_id)


def get_company_id(session: Session, ticker: str) -> int | None:
    stmt = select(Company.id).where(Company.ticker == ticker.upper())
    return session.execute(stmt).scalar_one_or_none()


def insert_events_dedup(session: Session, events: Iterable[dict[str, Any]]) -> int:
    events_list = list(events)
    if not events_list:
        return 0

    stmt = insert(PriceDropEvent).values(events_list).on_conflict_do_nothing(
        constraint="uq_price_drop_events_dedupe"
    )
    res = session.execute(stmt)
    # rowcount is driver-dependent; psycopg typically provides it.
    return int(res.rowcount or 0)


def list_events_missing_snapshots(
    session: Session,
    *,
    ticker: str,
    timeframe: str,
    config_hash: str,
    date_start: dt.date,
    date_end: dt.date,
    limit: int = 500,
) -> list[PriceDropEvent]:
    stmt = (
        select(PriceDropEvent)
        .where(
            PriceDropEvent.ticker == ticker.upper(),
            PriceDropEvent.timeframe == timeframe,
            PriceDropEvent.config_hash == config_hash,
            PriceDropEvent.event_date >= date_start,
            PriceDropEvent.event_date <= date_end,
            PriceDropEvent.has_snapshot.is_(False),
        )
        .order_by(PriceDropEvent.event_start_ts.asc())
        .limit(limit)
    )
    return list(session.execute(stmt).scalars().all())


def set_event_snapshot(session: Session, *, event_id: int, snapshot_path: str) -> None:
    stmt = (
        update(PriceDropEvent)
        .where(PriceDropEvent.id == event_id)
        .values(snapshot_path=snapshot_path, has_snapshot=True)
    )
    session.execute(stmt)

