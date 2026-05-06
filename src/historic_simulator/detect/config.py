from __future__ import annotations

import dataclasses
import hashlib
import json


@dataclasses.dataclass(frozen=True)
class DetectionConfig:
    #: `nyse_regular` = first regular-session open vs prior regular-session close (NYSE calendar).
    #: `utc_calendar_legacy` = first bar per UTC calendar day (older MVP behaviour).
    gap_mode: str = "nyse_regular"

    gap_down_threshold_pct: float = 20.0
    flash_crash_threshold_pct: float = 20.0
    flash_crash_window_bars: int = 6  # e.g. 6 bars of 10m = 60 minutes

    rel_vol_lookback_bars: int = 78  # ~ one 6.5h session on 5m
    rel_vol_min: float = 1.5

    def config_hash(self) -> str:
        raw = json.dumps(dataclasses.asdict(self), sort_keys=True).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()
