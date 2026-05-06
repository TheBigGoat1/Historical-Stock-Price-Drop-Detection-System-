from __future__ import annotations

from typing import Any

import requests
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential


class HttpError(RuntimeError):
    pass


@retry(
    reraise=True,
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type((requests.RequestException, HttpError)),
)
def get_json(session: requests.Session, url: str, params: dict | None = None) -> Any:
    resp = session.get(url, params=params, timeout=60)
    if resp.status_code >= 400:
        raise HttpError(f"HTTP {resp.status_code} for {url}: {resp.text[:500]}")
    return resp.json()

