from __future__ import annotations

from sqlalchemy import Engine, create_engine

from historic_simulator.config import Settings


def create_engine_from_settings(settings: Settings) -> Engine:
    # SQLAlchemy 2.x engine; psycopg v3 driver is selected via URL scheme.
    return create_engine(settings.database_url, pool_pre_ping=True)

