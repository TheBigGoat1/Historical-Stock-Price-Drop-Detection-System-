from __future__ import annotations

import datetime as dt
from typing import Any, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ticker: Mapped[str] = mapped_column(String(16), nullable=False, unique=True, index=True)

    name: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    exchange: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, index=True)
    sector: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    industry: Mapped[Optional[str]] = mapped_column(String(256), nullable=True, index=True)

    market_cap: Mapped[Optional[float]] = mapped_column(Float, nullable=True, index=True)
    market_cap_bucket: Mapped[Optional[str]] = mapped_column(String(16), nullable=True, index=True)

    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    events: Mapped[list["PriceDropEvent"]] = relationship(back_populates="company")


class ScanRun(Base):
    __tablename__ = "scan_runs"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    started_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    finished_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running", index=True)

    config_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    stats_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class ExportRun(Base):
    __tablename__ = "export_runs"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    filters_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    output_path: Mapped[str] = mapped_column(Text, nullable=False)


class DataSource(Base):
    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    base_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class PriceDropEvent(Base):
    __tablename__ = "price_drop_events"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    company: Mapped["Company"] = relationship(back_populates="events")

    ticker: Mapped[str] = mapped_column(String(16), nullable=False, index=True)

    # event taxonomy
    event_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    timeframe: Mapped[str] = mapped_column(String(8), nullable=False, index=True)  # 5m, 10m, 1h

    # anchor timestamps (UTC recommended)
    event_start_ts: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    event_end_ts: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    event_date: Mapped[dt.date] = mapped_column(Date, nullable=False, index=True)

    # price/volume metrics
    open: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    high: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    low: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    close: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    volume: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    dollar_volume: Mapped[Optional[float]] = mapped_column(Float, nullable=True, index=True)
    relative_volume: Mapped[Optional[float]] = mapped_column(Float, nullable=True, index=True)

    drop_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True, index=True)
    gap_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True, index=True)

    # config/materialization
    config_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    tags: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    snapshot_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True, index=True)
    has_snapshot: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)

    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        # Core dedupe constraint for safe re-scans.
        UniqueConstraint(
            "ticker",
            "event_type",
            "timeframe",
            "event_start_ts",
            "event_end_ts",
            "config_hash",
            name="uq_price_drop_events_dedupe",
        ),
        Index("ix_price_drop_events_date_type", "event_date", "event_type"),
    )

