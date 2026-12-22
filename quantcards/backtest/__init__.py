"""Backtest engine and transaction-cost models.

* :mod:`quantcards.backtest.engine` – point-in-time backtest (``backtest_alpha`` at zero
  cost, ``backtest_portfolio`` with flat round-trip costs). The single ``shift(1)``
  execution lag lives in ``engine._pnl_from_weights``.
* :mod:`quantcards.backtest.costs` – realistic cost model (taker fees, spread,
  square-root impact, funding) that reproduces the flat model in flat-fee mode.
"""

from .engine import (
    BacktestConfig,
    BacktestResult,
    backtest_alpha,
    backtest_portfolio,
    bar_returns_from_close,
    to_positions,
)

__all__ = [
    "BacktestConfig",
    "BacktestResult",
    "backtest_alpha",
    "backtest_portfolio",
    "bar_returns_from_close",
    "to_positions",
]
