from __future__ import annotations

import re
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine.url import make_url


def ensure_database(database_url: str) -> tuple[bool, str]:
    """
    Create the target database from DATABASE_URL if it does not exist.

    Connects to the maintenance database `postgres` using the same
    credentials/host/port as DATABASE_URL.

    Returns (created: bool, database_name).
    """
    url = make_url(database_url)
    target_db = url.database
    if not target_db:
        raise ValueError("DATABASE_URL must include a database name (e.g. /historic_sim).")

    if not re.fullmatch(r"[A-Za-z0-9_]+", target_db):
        raise ValueError(f"Refusing CREATE DATABASE with unsafe name: {target_db!r}")

    admin_url: Any = url.set(database="postgres")
    admin_engine = create_engine(
        admin_url,
        isolation_level="AUTOCOMMIT",
        pool_pre_ping=True,
    )
    sel = text("SELECT 1 FROM pg_database WHERE datname = :name")
    with admin_engine.connect() as conn:
        exists = conn.execute(sel, {"name": target_db}).scalar()
        if exists:
            return False, target_db
        # Name validated ASCII-alphanumeric + underscore only.
        conn.execute(text(f"CREATE DATABASE {target_db}"))
    return True, target_db
