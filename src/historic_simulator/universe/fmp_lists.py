from __future__ import annotations

from historic_simulator.providers import FmpClient, PolygonClient


def merge_unique_tickers(*symbol_lists: list[str]) -> list[str]:
    """
    Merge multiple symbol lists preserving first-seen order, uppercased.
    """
    seen: set[str] = set()
    out: list[str] = []
    for lst in symbol_lists:
        for s in lst:
            u = s.strip().upper()
            if not u or u in seen:
                continue
            seen.add(u)
            out.append(u)
    return out


def load_tickers_from_csv(path: str, *, column: str = "symbol") -> list[str]:
    """
    Load tickers from a CSV with a column named `symbol` (or `column`).
    """
    import csv

    out: list[str] = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            return out
        col = column
        if col not in reader.fieldnames:
            lower = {h.lower(): h for h in reader.fieldnames}
            if "symbol" in lower:
                col = lower["symbol"]
            elif "ticker" in lower:
                col = lower["ticker"]
            else:
                raise ValueError(f"CSV missing column {column!r}; have {reader.fieldnames}")

        for row in reader:
            s = (row.get(col) or "").strip().upper()
            if s:
                out.append(s)
    return out


def resolve_universe_tickers(
    fmp: FmpClient,
    polygon: PolygonClient | None,
    universes: list[str],
    *,
    russell_csv: str | None = None,
) -> list[str]:
    """
    Resolve tickers for named universes: sp500, nasdaq (Polygon listed), russell3000 (aliases).

    - **nasdaq** = Nasdaq-listed active common stocks via Polygon `/v3/reference/tickers` (`XNAS`).
    - **nasdaq-index** / **nasdaq_constituent** = FMP `nasdaq-constituent` (typically the Nasdaq tracked index constituents in FMP, not literally every Nasdaq listing).

    Russell 3000: FMP endpoint availability varies by plan; optional `russell_csv` overrides.
    """
    parts: list[list[str]] = []
    for u in universes:
        key = u.strip().lower().replace("_", "").replace("-", "")
        if key in {"sp500", "s&p500"}:
            parts.append(fmp.get_sp500_tickers())
        elif key in {"nasdaq"}:
            if polygon is None:
                raise ValueError("Polygon client is required for universe 'nasdaq' (NASDAQ-listed symbols).")
            parts.append(polygon.list_nasdaq_listed_symbols())
        elif key in {"nasdaqindex", "nasdaqconstituent", "ndx", "ndx100"}:
            parts.append(fmp.get_nasdaq_constituent_tickers())
        elif key in {"russell3000", "russel3000", "r3000", "russell", "iwv"}:
            if russell_csv:
                parts.append(load_tickers_from_csv(russell_csv))
            else:
                parts.append(fmp.get_russell3000_tickers())
        else:
            raise ValueError(f"Unknown universe {u!r}; use sp500, nasdaq, russell3000 (or nasdaq-index)")

    return merge_unique_tickers(*parts)
