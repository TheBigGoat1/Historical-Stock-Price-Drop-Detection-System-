from __future__ import annotations

import datetime as dt

import pandas as pd
import streamlit as st
from sqlalchemy import text

from historic_simulator.config import get_settings
from historic_simulator.db.engine import create_engine_from_settings
from historic_simulator.db.query import EventFilters, build_events_query
from historic_simulator.export.engine import export_events


st.set_page_config(page_title="Downside Event Intelligence", layout="wide")

settings = get_settings()
st.title("Historical Market Downside Intelligence (MVP)")

engine = None
try:
    engine = create_engine_from_settings(settings)
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
except Exception as e:
    st.error(
        "Could not connect to PostgreSQL.\n\n"
        f"Detail: `{e}`\n\n"
        "Typical fixes:\n"
        "1. Create the DB: `python -m historic_simulator.cli create-database`\n"
        "2. Create tables: `python -m historic_simulator.cli init-db`\n"
        "3. Confirm `DATABASE_URL` in `.env` matches user/password/host/port"
    )
    st.stop()

assert engine is not None

with st.sidebar:
    st.header("Filters")
    date_start = st.date_input("Start date", value=dt.date(2020, 1, 1))
    date_end = st.date_input("End date", value=dt.date(2020, 12, 31))
    ticker = st.text_input("Ticker (optional)", value="")
    timeframe = st.selectbox("Timeframe", options=["", "5m", "10m", "1h"], index=0)
    event_type = st.selectbox("Event type", options=["", "gap_down", "flash_crash"], index=0)

    min_drop = st.number_input("Min flash-crash drop % (absolute)", min_value=0.0, value=0.0, step=1.0)
    min_gap = st.number_input("Min gap-down % (absolute)", min_value=0.0, value=0.0, step=1.0)
    min_rel_vol = st.number_input("Min relative volume", min_value=0.0, value=0.0, step=0.1)
    min_dollar_vol = st.number_input("Min dollar volume", min_value=0.0, value=0.0, step=100000.0)

    has_snapshot = st.selectbox("Has snapshot", options=["", "yes", "no"], index=0)

filters = EventFilters(
    date_start=date_start,
    date_end=date_end,
    ticker=ticker or None,
    timeframe=timeframe or None,
    event_type=event_type or None,
    min_drop_pct=min_drop or None,
    min_gap_pct=min_gap or None,
    min_relative_volume=min_rel_vol or None,
    min_dollar_volume=min_dollar_vol or None,
    has_snapshot=True if has_snapshot == "yes" else False if has_snapshot == "no" else None,
)

stmt = build_events_query(filters)

try:
    df = pd.read_sql(stmt, con=engine)
except Exception as e:
    st.error(f"Query failed: `{e}`")
    st.stop()

st.subheader("Events")
st.caption(f"Rows: {len(df):,}")
st.dataframe(df, use_container_width=True, height=520)

col1, col2 = st.columns([1, 1])
with col1:
    st.subheader("Export")
    if st.button("Create export ZIP"):
        try:
            zip_path = export_events(engine, filters=filters, out_dir=settings.exports_dir)
            st.success(f"Created: {zip_path}")
        except Exception as ex:
            st.error(f"Export failed: `{ex}`")

with col2:
    st.subheader("DB health")
    st.success("Connected to PostgreSQL")
