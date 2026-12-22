"""Alpha evaluation, signal qualification and qualified-alpha management.

* :mod:`quantcards.qualification.filters` – the qualification funnel: IC filter, then
  zero-cost backtest, then metric filter (Sharpe, turnover, fitness, drawdown).
* :mod:`quantcards.qualification.pool_aggregator` – multi-run aggregation into a diverse
  Alpha Pool (correlation threshold + Sharpe-improvement rule).
* :mod:`quantcards.qualification.pool_io` – loading serialised alpha pools.
"""

from .filters import (
    FilterResult,
    ICFilterConfig,
    MetricFilterConfig,
    ic_filter,
    metric_filter,
)
from .pool_aggregator import (
    DEFAULT_CORRELATION_THRESHOLD,
    SHARPE_IMPROVEMENT_FACTOR,
    AggregationReport,
    PoolCandidate,
    fast_true_similarity,
    qualifies_sharpe_improvement,
    select_diverse_alpha_pool,
)
from .pool_io import load_alpha_pool

__all__ = [
    "FilterResult",
    "ICFilterConfig",
    "MetricFilterConfig",
    "ic_filter",
    "metric_filter",
    "DEFAULT_CORRELATION_THRESHOLD",
    "SHARPE_IMPROVEMENT_FACTOR",
    "AggregationReport",
    "PoolCandidate",
    "fast_true_similarity",
    "qualifies_sharpe_improvement",
    "select_diverse_alpha_pool",
    "load_alpha_pool",
]
