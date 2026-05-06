from __future__ import annotations

from sqlalchemy import Engine, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from historic_simulator.db.models import Base, DataSource


def ensure_extensions(engine: Engine) -> None:
    """Idempotent Postgres extensions used by the app."""
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))


def init_db(engine: Engine) -> None:
    """
    Legacy bootstrap: CREATE TABLE via SQLAlchemy + extension + seeds.

    Prefer `alembic upgrade head` (see `historic_simulator.cli migrate` / `init-db`).
    """
    Base.metadata.create_all(engine)
    ensure_extensions(engine)
    seed_data_sources(engine)


def bootstrap_after_migrations(engine: Engine) -> None:
    """Run after Alembic: seeds only (tables + pg_trgm come from migrations)."""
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

