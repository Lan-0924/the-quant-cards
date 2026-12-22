"""Synthetic data provider for tests and local demos (never allowed in production).

Generates deterministic random-walk prices and feature panels on the real hourly grid,
with a dynamic membership pattern, so the full pipeline (executor, backtest, worker, API)
can be exercised without the QuantCard dataset. Every field/aggregation documented for the
real dataset is available, with values derived from a seeded RNG.
"""

from __future__ import annotations

import hashlib
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import get_settings
from ..quantcard.provider import LoadedData

_SYMBOLS = {"U20": 25, "U50": 60, "U80": 95, "U100": 120}


def _seed(*parts: str) -> int:
    return int(hashlib.sha256("|".join(parts).encode()).hexdigest()[:8], 16)


class SyntheticProvider:
    name = "synthetic"

    def __init__(self, delay_s: float | None = None):
        self.delay_s = get_settings().synthetic_delay_s if delay_s is None else delay_s

    def _grid(self, start, end) -> pd.DatetimeIndex:
        return pd.date_range(pd.Timestamp(start), pd.Timestamp(end), freq="1h", tz="UTC" if pd.Timestamp(start).tz is None else None)

    def load(self, leaves: set[tuple[str, str]], universe: str, start, end) -> LoadedData:
        if self.delay_s:
            time.sleep(self.delay_s)
        index = self._grid(start, end)
        n = _SYMBOLS[universe]
        cols = pd.Index([f"SYN{i:03d}USDT" for i in range(n)], name="symbol")
        rng = np.random.default_rng(_seed("prices", universe))
        rets = rng.normal(0.0, 0.01, size=(len(index), n))
        close = pd.DataFrame(100.0 * np.exp(np.cumsum(rets, axis=0)), index=index, columns=cols)
        # Dynamic membership: each symbol is out of the universe for one month in four.
        months = index.month.to_numpy()
        member = np.array([[(m + i) % 4 != 0 for i in range(n)] for m in months])
        mask = pd.DataFrame(member, index=index, columns=cols)

        features: dict[str, pd.DataFrame] = {}
        for feat, agg in set(leaves) | {("close", "last")}:
            if (feat, agg) == ("close", "last"):
                values = close
            else:
                r = np.random.default_rng(_seed("feature", universe, feat, agg))
                values = pd.DataFrame(r.normal(size=(len(index), n)), index=index, columns=cols)
            features[f"{feat}:{agg}"] = values.where(mask).astype("float64")
        bar_returns = close.pct_change(fill_method=None)
        return LoadedData(features=features, bar_returns=bar_returns, files=[])

    def fingerprint(self, files: list[Path]) -> str:
        return "synthetic"
