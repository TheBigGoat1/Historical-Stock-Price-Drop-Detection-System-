from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import update
from sqlalchemy.orm import Session

from historic_simulator.db.models import ScanRun


def begin_scan_run(session: Session, config_json: dict[str, Any]) -> ScanRun:
    run = ScanRun(status="running", config_json=config_json, stats_json={"phase": "started"})
    session.add(run)
    session.flush()
    return run


def finalize_scan_run(
    session: Session,
    scan_run_id: int,
    *,
    status: str,
    stats_json: dict[str, Any],
) -> None:
    """Mark run terminal (`completed` | `failed`)."""
    now = dt.datetime.now(dt.timezone.utc)
    stmt = (
        update(ScanRun)
        .where(ScanRun.id == scan_run_id)
        .values(status=status, stats_json=stats_json, finished_at=now)
    )
    session.execute(stmt)
