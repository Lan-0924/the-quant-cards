"""Return definitions shared by every backtest.

Two return matrices exist and are never interchangeable:

* :func:`bar_returns_from_close` – the return realised during bar ``t``; used for PnL.
* :func:`shared.data.matrix.forward_returns` – the future return; used for IC only and
  never as a feature.

Moved verbatim from ``quantcard/evaluation/backtest.py`` during the 2026-12 consolidation;
:mod:`quantcards.backtest` re-exports it.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

_EPS = 1e-12


def bar_returns_from_close(close: pd.DataFrame) -> pd.DataFrame:
    """Per-bar simple return from a close-price matrix.

    Important Architecture Contract:
        ``close`` MUST be the continuous raw market close price matrix (e.g.
        loaded via ``store.load_matrix('close', ...)``). Do NOT pass a
        universe-masked price matrix here. Dynamic universe membership must be
        applied to alpha signals or target weights, NOT to the price series used
        for market returns. Passing a universe-masked matrix treats temporary
        universe departures as multi-month missing-data gaps and universe exits
        as missing prices.

    For consecutive bars with valid prices:
        r[t] = close[t] / close[t-1] - 1.0

    For temporary missing-data bars within an active trading series (i.e. preceded
    and followed by valid observations):
        - Interim bars return 0.0 (mark-to-market held at last observed price).
        - The recovery bar returns the full compound return from the last valid price:
          r[t] = close[t] / last_valid_price - 1.0, ensuring crashes across gaps
          are fully realized rather than erased.

    For bars outside active history (before initial listing or after delisting /
    permanent cessation without future prices):
        r[t] = NaN

    Args:
        close: Wide close-price matrix (raw continuous market prices).

    Returns:
        DataFrame with the same labels; the first row is NaN.
    """
    if close.empty:
        return close.copy()

    prev_valid = close.ffill().shift(1)
    has_prior = close.ffill().notna()
    has_future = close.bfill().notna()
    is_gap = close.isna() & has_prior & has_future

    with np.errstate(divide="ignore", invalid="ignore"):
        ret = close / prev_valid.where(prev_valid.abs() > _EPS) - 1.0
    ret = ret.replace([np.inf, -np.inf], np.nan)

    # For temporary missing bar (inside gap): interim mark-to-market return is 0.0
    ret = ret.where(~is_gap, 0.0)
    return ret
