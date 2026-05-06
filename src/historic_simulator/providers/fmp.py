from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import requests

from historic_simulator.providers.http import get_json


@dataclass(frozen=True)
class FmpClient:
    api_key: str
    base_url: str = "https://financialmodelingprep.com/api/v3"
    stable_base_url: str = "https://financialmodelingprep.com/stable"

    def __post_init__(self) -> None:
        if not self.api_key or self.api_key.strip() in {"__set_me__", "changeme"}:
            raise ValueError("FMP_API_KEY is missing or placeholder.")

    def _session(self) -> requests.Session:
        s = requests.Session()
        s.headers.update({"User-Agent": "historic-simulator/0.1"})
        return s

    def _get_json_any(self, url: str, params: dict[str, Any] | None = None) -> Any:
        with self._session() as s:
            return get_json(s, url, params=params)

    @staticmethod
    def _symbols_from_rows(rows: list[dict[str, Any]]) -> list[str]:
        out: list[str] = []
        for r in rows:
            raw = (
                r.get("symbol")
                or r.get("ticker")
                or r.get("Symbol")
                or r.get("Ticker")
            )
            if raw:
                sym = str(raw).strip().upper()
                if sym:
                    out.append(sym)
        return out

    def get_company_profile(self, ticker: str) -> dict | None:
        """
        Returns a normalized dict with keys we care about:
        name, exchange, sector, industry, marketCap (if available)
        """
        url = f"{self.base_url}/profile/{ticker.upper()}"
        params = {"apikey": self.api_key}
        with self._session() as s:
            payload = get_json(s, url, params=params)

        # FMP returns a list for /profile/{ticker}
        if isinstance(payload, list) and payload:
            return payload[0]
        return None

    def get_sp500_tickers(self) -> list[str]:
        url = f"{self.stable_base_url}/sp500-constituent"
        payload = self._get_json_any(url, params={"apikey": self.api_key})
        if not isinstance(payload, list):
            return []
        return self._symbols_from_rows(payload)

    def get_nasdaq_constituent_tickers(self) -> list[str]:
        url = f"{self.stable_base_url}/nasdaq-constituent"
        payload = self._get_json_any(url, params={"apikey": self.api_key})
        if not isinstance(payload, list):
            return []
        return self._symbols_from_rows(payload)

    def get_russell3000_tickers(self) -> list[str]:
        """
        Russell 3000 constituent list varies by FMP tier/endpoint naming.
        Tries stable + v3-style paths.
        """
        candidates = [
            f"{self.stable_base_url}/russell3000-constituent",
            f"{self.stable_base_url}/russell-3000-constituent",
            f"{self.base_url}/russell3000_constituent",
            f"{self.base_url}/russel3000_constituent",
        ]
        last_err: Exception | None = None
        for url in candidates:
            try:
                payload = self._get_json_any(url, params={"apikey": self.api_key})
                if isinstance(payload, list):
                    symbols = self._symbols_from_rows(payload)
                    if symbols:
                        return symbols
            except Exception as e:
                last_err = e
                continue

        hint = ""
        if last_err:
            hint = f" Last error: {last_err}"
        raise RuntimeError(
            "FMP Russell 3000 list could not be loaded (endpoint may differ by subscription). "
            "Use --russell-csv PATH with a CSV column 'symbol' (or pass --universe without russell until fixed)."
            + hint
        )

