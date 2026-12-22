"""Deterministic simulation of one expression on one universe and period.

Pipeline (QuantCard code end to end):

1. parse + validate the expression (studio) -> QuantCard ``Node`` (``to_quantcard``)
2. load universe-masked feature matrices and raw-close bar returns (provider; the recipe of
   ``pool_aggregate.UniverseEvaluator``)
3. ``Executor(features, validate=False).evaluate(node)`` -> alpha panel
4. ``backtest_alpha(panel, bar_returns, BacktestConfig(8760, lag=1, cost_bps, min_names=3))``
5. report Sharpe, Turnover, Fitness, MaxDD and the equity curve ``1 + cumsum(net)``

No randomness is involved: identical inputs give identical outputs.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

import pandas as pd

from ..errors import DataUnavailable, StudioError
from ..expression.validator import ValidationContext, validate
from ..quantcard.bootstrap import ensure_repo_importable
from ..quantcard.nodes import to_quantcard
from ..quantcard.provider import LoadedData

log = logging.getLogger("studio.runner")

PERIODS_PER_YEAR = 8760.0
EXECUTION_LAG = 1
MIN_NAMES = 3


class Provider(Protocol):
    name: str

    def load(self, leaves: set[tuple[str, str]], universe: str, start, end) -> LoadedData: ...

    def fingerprint(self, files) -> str: ...


class SimulationError(StudioError):
    """User-facing simulation failure (stored on the job as error_code / error_message)."""

    def __init__(self, message: str, code: str):
        super().__init__(message, code=code, status_code=422)


@dataclass(slots=True)
class RunResult:
    canonical: str
    sharpe: float | None
    turnover: float | None
    fitness: float | None
    max_drawdown: float | None
    periods: int
    first_bar: datetime | None
    last_bar: datetime | None
    equity: pd.Series
    n_symbols: int
    data_fingerprint: str
    notes: list[str] = field(default_factory=list)


def _finite(x) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def run_simulation(
    expression: str,
    *,
    universe: str,
    start,
    end,
    cost_bps: float,
    provider: Provider,
    ctx: ValidationContext,
) -> RunResult:
    ensure_repo_importable()
    from quantcards.autoalpha.ast_nodes import FeatureNode  # noqa: PLC0415
    from quantcards.autoalpha.executor import ExecutionError, Executor  # noqa: PLC0415
    from quantcards.backtest.engine import BacktestConfig, backtest_alpha  # noqa: PLC0415

    checked = validate(expression, ctx)
    if not checked.valid or checked.ast is None:
        first = checked.errors[0] if checked.errors else None
        raise SimulationError(first.message if first else "invalid expression", code="invalid_expression")
    node = to_quantcard(checked.ast)
    leaves = {(n.name, n.aggregation) for n in node.walk() if isinstance(n, FeatureNode)}

    data = provider.load(leaves, universe, start, end)
    close = data.features["close:last"]
    if close.empty or close.shape[1] < MIN_NAMES:
        raise SimulationError("the selected universe and period contain too few assets to simulate", code="empty_universe")

    try:
        panel = Executor(data.features, validate=False).evaluate(node)
    except ExecutionError as exc:
        raise SimulationError(f"evaluation failed: {exc}", code="evaluation_failed") from exc

    config = BacktestConfig(
        periods_per_year=PERIODS_PER_YEAR, execution_lag=EXECUTION_LAG, cost_bps=float(cost_bps), min_names=MIN_NAMES
    )
    result = backtest_alpha(panel, data.bar_returns, config=config)
    m = result.metrics

    notes: list[str] = []
    traded = result.weights.notna().any(axis=1)
    if not bool(traded.any()):
        notes.append("The expression produced no positions in this period (too few valid values per hour).")
    else:
        share = float(traded.mean())
        if share < 0.5:
            notes.append(f"Positions were formed in only {share:.0%} of hours (missing values or short history).")

    clean = result.returns.dropna()
    equity = result.equity.astype("float64")
    return RunResult(
        canonical=checked.canonical or expression,
        sharpe=_finite(m.sharpe),
        turnover=_finite(m.turnover),
        fitness=_finite(m.fitness),
        max_drawdown=_finite(m.max_drawdown),
        periods=int(m.periods),
        first_bar=clean.index[0].to_pydatetime() if len(clean) else None,
        last_bar=clean.index[-1].to_pydatetime() if len(clean) else None,
        equity=equity,
        n_symbols=int(close.shape[1]),
        data_fingerprint=provider.fingerprint(data.files),
        notes=notes,
    )


__all__ = ["RunResult", "SimulationError", "run_simulation", "DataUnavailable"]
