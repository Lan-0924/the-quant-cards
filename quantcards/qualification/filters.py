"""Evaluation funnel: cheap IC triage, then rule-based promotion.

The funnel is ordered cheap-to-expensive on purpose (SAD section 4.7): IC costs a
couple of vectorised operations while a backtest costs orders of magnitude more,
so removing ~90% of candidates on IC is what makes 10k-candidate runs feasible.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from shared.evaluation.metrics import PerformanceMetrics, ic_summary, information_coefficient


@dataclass(frozen=True, slots=True)
class FilterResult:
    """Outcome of a single filter decision.

    Attributes:
        passed: Whether the candidate survives.
        reason: Rejection reason, empty when passed. Kept for search analytics —
            the distribution of reasons is what tells you a search space is
            badly shaped.
        stats: Values computed while deciding.
    """

    passed: bool
    reason: str = ""
    stats: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ICFilterConfig:
    """IC-filter thresholds.

    Attributes:
        min_abs_ic: Minimum ``|mean IC|`` to pass.
        min_observations: Minimum number of valid IC timestamps.
        min_abs_t_stat: Minimum ``|t-stat|`` for IC stability. Zero disables.
    """

    min_abs_ic: float = 0.02
    min_observations: int = 100
    min_abs_t_stat: float = 0.0


def ic_filter(
    alpha: pd.DataFrame,
    forward_return: pd.DataFrame,
    config: ICFilterConfig | None = None,
) -> FilterResult:
    """First-stage triage on cross-sectional rank IC.

    Args:
        alpha: Wide alpha-value matrix.
        forward_return: Forward-return matrix over the evaluation horizon.
        config: Thresholds; defaults to ``|IC| >= 0.02`` over >= 100 bars.

    Returns:
        :class:`FilterResult` carrying ``ic``, ``ic_ir``, ``t_stat`` and
        ``observations``.
    """
    config = config or ICFilterConfig()
    ic_series = information_coefficient(alpha, forward_return)
    mean_ic, ir, t_stat = ic_summary(ic_series)
    observations = int(ic_series.notna().sum())

    stats = {
        "ic": mean_ic,
        "ic_ir": ir,
        "t_stat": t_stat,
        "observations": float(observations),
    }

    if observations < config.min_observations:
        return FilterResult(False, "insufficient_observations", stats)
    if not np.isfinite(mean_ic):
        return FilterResult(False, "ic_undefined", stats)
    if abs(mean_ic) < config.min_abs_ic:
        return FilterResult(False, "low_ic", stats)
    if config.min_abs_t_stat > 0 and (
        not np.isfinite(t_stat) or abs(t_stat) < config.min_abs_t_stat
    ):
        return FilterResult(False, "unstable_ic", stats)
    return FilterResult(True, "", stats)


@dataclass(frozen=True, slots=True)
class MetricFilterConfig:
    """Promotion thresholds applied to a completed backtest.

    Pure configuration, so promotion criteria can be re-tuned without re-running
    a single backtest (SAD section 4.9).

    Attributes:
        min_sharpe: Minimum annualised Sharpe (absolute value).
        max_turnover: Maximum mean per-bar turnover.
        min_fitness: Minimum fitness score.
        max_drawdown: Maximum tolerated MaxDD, in initial-capital units
            (additive equity curve; not a percentage of peak equity).
        max_pool_correlation: Maximum ``|correlation|`` against any existing pool
            member. This is a *pool-relative* rule, which is why it lives here
            and not in the alpha's own metrics.
    """

    min_sharpe: float = 1.0
    max_turnover: float = 0.5
    min_fitness: float = 0.5
    max_drawdown: float = 0.35
    max_pool_correlation: float = 0.7


def metric_filter(
    metrics: PerformanceMetrics,
    config: MetricFilterConfig | None = None,
    *,
    pool_correlation: float | None = None,
) -> FilterResult:
    """Rule-based promotion gate.

    All rules must pass. Sharpe and fitness are compared on absolute value, since
    a consistently negative alpha is just as tradeable once negated.

    Args:
        metrics: Metrics from the single-alpha backtest.
        config: Thresholds.
        pool_correlation: Maximum ``|correlation|`` against current pool members,
            or ``None`` when the pool is empty.

    Returns:
        :class:`FilterResult` naming the first rule that failed.
    """
    config = config or MetricFilterConfig()
    stats = {
        "sharpe": metrics.sharpe,
        "turnover": metrics.turnover,
        "fitness": metrics.fitness,
        "max_drawdown": metrics.max_drawdown,
        "pool_correlation": (
            float(pool_correlation) if pool_correlation is not None else float("nan")
        ),
    }

    if not np.isfinite(metrics.sharpe):
        return FilterResult(False, "sharpe_undefined", stats)
    if abs(metrics.sharpe) < config.min_sharpe:
        return FilterResult(False, "low_sharpe", stats)
    if np.isfinite(metrics.turnover) and metrics.turnover > config.max_turnover:
        return FilterResult(False, "high_turnover", stats)
    if not np.isfinite(metrics.fitness) or abs(metrics.fitness) < config.min_fitness:
        return FilterResult(False, "low_fitness", stats)
    if np.isfinite(metrics.max_drawdown) and metrics.max_drawdown > config.max_drawdown:
        return FilterResult(False, "high_drawdown", stats)
    if (
        pool_correlation is not None
        and np.isfinite(pool_correlation)
        and abs(pool_correlation) > config.max_pool_correlation
    ):
        return FilterResult(False, "correlated_with_pool", stats)
    return FilterResult(True, "", stats)
