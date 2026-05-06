from __future__ import annotations

import json
import os
import shutil
import time
from dataclasses import asdict

import pandas as pd
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from historic_simulator.db.models import ExportRun
from historic_simulator.db.query import EventFilters, build_events_query


def _filters_json(filters: EventFilters) -> dict:
    raw = asdict(filters)
    out: dict = {}
    for k, v in raw.items():
        if v is None:
            out[k] = None
        elif hasattr(v, "isoformat"):
            out[k] = v.isoformat()
        else:
            out[k] = v
    return out


def export_events(
    engine: Engine,
    *,
    filters: EventFilters,
    out_dir: str,
    record_export_run: bool = True,
) -> str:
    """
    Creates an export folder with CSV/XLSX/JSON/Parquet + filters snapshot + ZIP package.
    Optionally appends `export_runs` for audit trail.
    """
    ts = time.strftime("%Y_%m_%d__%H%M%S")
    root = os.path.join(out_dir, f"export_{ts}")
    os.makedirs(root, exist_ok=True)

    stmt = build_events_query(filters)
    df = pd.read_sql(stmt, con=engine)

    csv_path = os.path.join(root, "price_drop_events.csv")
    json_path = os.path.join(root, "price_drop_events.json")
    xlsx_path = os.path.join(root, "price_drop_events.xlsx")
    parquet_path = os.path.join(root, "price_drop_events.parquet")

    df.to_csv(csv_path, index=False)
    df.to_json(json_path, orient="records", indent=2, date_format="iso")
    df.to_excel(xlsx_path, index=False)
    df.to_parquet(parquet_path, index=False)

    filters_snap = os.path.join(root, "export_filters.json")
    with open(filters_snap, "w", encoding="utf-8") as f:
        json.dump(_filters_json(filters), f, indent=2)

    zip_path = shutil.make_archive(root, "zip", root)

    if record_export_run:
        SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
        snap = _filters_json(filters)
        snap["row_count_exported"] = int(len(df))
        with SessionLocal() as s:
            s.add(
                ExportRun(
                    filters_json=snap,
                    output_path=os.path.abspath(zip_path),
                )
            )
            s.commit()

    return zip_path
