"""Capital allocation across alphas: Equal Weight and walk-forward Mean-Variance Optimisation.

* :mod:`quantcards.allocation.equal_weight` – Equal Weight baseline.
* :mod:`quantcards.allocation.mvo` – walk-forward MVO (Ledoit-Wolf covariance, max-Sharpe
  SLSQP, long-only, per-alpha cap; published setting: 720 h lookback, 168 h rebalance,
  0.25 cap).
"""

from .equal_weight import build_ensemble_weights
from .mvo import (
    MVOConfig,
    MVODiagnostics,
    MVOResult,
    build_mvo_ensemble_weights,
    ledoit_wolf_covariance,
    optimize_mvo_sharpe,
)

__all__ = [
    "build_ensemble_weights",
    "MVOConfig",
    "MVODiagnostics",
    "MVOResult",
    "build_mvo_ensemble_weights",
    "ledoit_wolf_covariance",
    "optimize_mvo_sharpe",
]
