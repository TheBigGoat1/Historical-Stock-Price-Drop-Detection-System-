from __future__ import annotations

from sqlalchemy import Engine, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from historic_simulator.db.models import Base, DataSource


def init_db(engine: Engine) -> None:
    """
    Initialize database schema.

    For the MVP, we use SQLAlchemy metadata to create tables and constraints.
    In a later iteration, this can be replaced with Alembic migrations.
    """
    Base.metadata.create_all(engine)

    # Helpful Postgres extensions (safe if already installed).
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))

    seed_data_sources(engine)


def seed_data_sources(engine: Engine) -> None:
    """Static provider rows — safe to re-run (idempotent)."""
    tbl = DataSource.__table__
    rows = [
        {
            "name": "polygon_io",
            "base_url": "https://api.polygon.io",
            "notes": "Historical aggregates / intraday OHLCV",
            "metadata_json": {},
        },
        {
            "name": "financialmodelingprep",
            "base_url": "https://financialmodelingprep.com",
            "notes": "Company profile, constituents, fundamentals",
            "metadata_json": {},
        },
    ]
    with engine.begin() as conn:
        for r in rows:
            stmt = pg_insert(tbl).values(**r).on_conflict_do_nothing(index_elements=["name"])
            conn.execute(stmt)

