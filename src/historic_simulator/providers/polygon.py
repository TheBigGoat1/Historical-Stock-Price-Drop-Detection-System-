from __future__ import annotations

import datetime as dt
import time
from dataclasses import dataclass, field
from typing import Any

import pandas as pd
import requests

from historic_simulator.providers.http import get_json


def _polygon_url_with_api_key(url: str, api_key: str) -> str:
    if "apiKey=" in url:
        return url
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}apiKey={api_key}"


@dataclass
class PolygonClient:
    api_key: str
    base_url: str = "https://api.polygon.io"
    #: Minimum wall-clock spacing between Polygon HTTP requests (global for this client).
    min_request_interval_seconds: float = 0.0
    _last_request_mono: float = field(default=0.0, init=False, repr=False)

    def __post_init__(self) -> None:
        if not self.api_key or self.api_key.strip() in {"__set_me__", "changeme"}:
            raise ValueError("POLYGON_API_KEY is missing or placeholder.")

    def _throttle_before_request(self) -> None:
        mi = float(self.min_request_interval_seconds or 0.0)
        if mi <= 0:
            return
        now = time.monotonic()
        elapsed = now - self._last_request_mono
        if self._last_request_mono > 0 and elapsed < mi:
            time.sleep(mi - elapsed)
        self._last_request_mono = time.monotonic()

    def _session(self) -> requests.Session:
        s = requests.Session()
        s.headers.update({"User-Agent": "historic-simulator/0.2"})
        return s

    def list_nasdaq_listed_symbols(self, *, exchange: str = "XNAS", max_pages: int = 2000) -> list[str]:
        url: str | None = f"{self.base_url}/v3/reference/tickers"
        params: dict[str, Any] | None = {
            "market": "stocks",
            "exchange": exchange,
            "active": "true",
            "type": "CS",
            "limit": "1000",
            "sort": "ticker",
            "apiKey": self.api_key,
        }

        symbols: list[str] = []
        pages = 0
        with self._session() as s:
            while url and pages < max_pages:
                pages += 1
                self._throttle_before_request()
                if params is None:
                    payload = get_json(s, _polygon_url_with_api_key(url, self.api_key))
                else:
                    payload = get_json(s, url, params=params)
                    params = None

                rows = payload.get("results") or []
                if isinstance(rows, list):
                    for row in rows:
                        t = (row.get("ticker") or "").strip().upper()
                        if t:
                            symbols.append(t)

                url = payload.get("next_url")
                if url:
                    url = str(url)

        return symbols

    def get_aggregates(
        self,
        ticker: str,
        multiplier: int,
        timespan: str,
        start: dt.date,
        end: dt.date,
        adjusted: bool = True,
        max_pages: int = 500,
    ) -> pd.DataFrame:
        url: str | None = (
            f"{self.base_url}/v2/aggs/ticker/{ticker.upper()}/range/{multiplier}/{timespan}/{start}/{end}"
        )
        params: dict[str, Any] | None = {
            "adjusted": "true" if adjusted else "false",
            "sort": "asc",
            "limit": 50000,
            "apiKey": self.api_key,
        }

        frames: list[pd.DataFrame] = []
        pages = 0
        with self._session() as s:
            while url and pages < max_pages:
                pages += 1
                self._throttle_before_request()
                if params is None:
                    payload = get_json(s, _polygon_url_with_api_key(url, self.api_key))
                else:
                    payload = get_json(s, url, params=params)
                    params = None

                raw_results = payload.get("results")
                results = raw_results if isinstance(raw_results, list) else []
                if results:
                    df = pd.DataFrame(results)
                    df["ts"] = pd.to_datetime(df["t"], unit="ms", utc=True)
                    df = df.rename(
                        columns={
                            "o": "open",
                            "h": "high",
                            "l": "low",
                            "c": "close",
                            "v": "volume",
                            "vw": "vwap",
                            "n": "transactions",
                        }
                    )
                    df = df.set_index("ts", drop=True).sort_index()
                    keep = [
                        c for c in ["open", "high", "low", "close", "volume", "vwap", "transactions"]
                        if c in df.columns
                    ]
                    frames.append(df[keep])

                url_next = payload.get("next_url")
                url = str(url_next) if url_next else None

        if not frames:
            return pd.DataFrame()

        merged = pd.concat(frames)
        merged = merged[~merged.index.duplicated(keep="last")].sort_index()
        return merged
