"""Single-alpha and portfolio backtest engines.

Position convention (SAD section 4.8), fixed so thousands of alphas stay
comparable::

    alpha values -> cross-sectional demean -> scale to unit gross exposure

The result is dollar-neutral (weights sum to ~0) with gross exposure 1
(``sum|w| == 1``).

**Execution lag.** Weights are shifted by one bar before being multiplied by
returns, so a signal computed on bar ``t`` earns the return of bar ``t+1``. This
is the second structural look-ahead guard after AST validation, and it is applied
in exactly one place: :func:`_pnl_from_weights`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from shared.data.returns import bar_returns_from_close  # noqa: F401  (moved to shared; re-exported)
from shared.evaluation.metrics import (
    PERIODS_PER_YEAR_1H,
    PerformanceMetrics,
    annualized_volatility,
    cagr,
    equity_curve,
    fitness_score,
    ic_summary,
    information_coefficient,
    max_drawdown,
    sharpe_ratio,
    turnover_series,
)

_EPS = 1e-12


@dataclass(frozen=True, slots=True)
class BacktestConfig:
    """Backtest parameters.

    Attributes:
        periods_per_year: Annualisation factor for the research frequency.
        execution_lag: Bars between signal and execution. Must be >= 1; 1 means
            "trade at the next bar".
        cost_bps: Round-trip transaction cost in basis points of traded notional.
            A complete round trip (entry of 1 unit notional + exit of 1 unit notional,
            total turnover 2.0) incurs exactly cost_bps basis points of fee
            (charged per one-way leg as cost = turnover * (cost_bps / 2e4)).
            Zero for single-alpha evaluation (pure predictive power); non-zero
            only at portfolio level, where alphas net against each other.
        min_names: Minimum symbols required at a timestamp for that bar to trade.
    """

    periods_per_year: float = PERIODS_PER_YEAR_1H
    execution_lag: int = 1
    cost_bps: float = 0.0
    min_names: int = 3

    def __post_init__(self) -> None:
        if self.execution_lag < 1:
            raise ValueError(
                f"execution_lag must be >= 1 to avoid look-ahead, "
                f"got {self.execution_lag}"
            )
        if self.cost_bps < 0:
            raise ValueError(f"cost_bps must be >= 0, got {self.cost_bps}")


@dataclass(slots=True)
class BacktestResult:
    """Output of a backtest run.

    Attributes:
        metrics: Overall metric set.
        yearly: One metric row per calendar year.
        returns: Net period-return series.
        equity: Cumulative equity curve.
        weights: Target weights actually used (pre-lag).
        ic_series: Per-timestamp IC, when forward returns were supplied.
    """

    metrics: PerformanceMetrics
    yearly: pd.DataFrame
    returns: pd.Series
    equity: pd.Series
    weights: pd.DataFrame
    ic_series: pd.Series | None = None


def to_positions(
    alpha: pd.DataFrame,
    *,
    min_names: int = 3,
    universe_mask: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Map alpha values to dollar-neutral, unit-gross target weights.

    Steps per timestamp:
        1. (Optional) If universe_mask is provided, restrict alpha to universe members.
        2. Subtract the cross-sectional mean (dollar neutrality).
        3. Divide by the sum of absolute values (unit gross exposure).

    Args:
        alpha: Wide alpha-value matrix.
        min_names: Rows with fewer valid symbols produce no positions, since a
            2-name "long/short portfolio" is noise rather than a cross-section.
        universe_mask: Optional boolean mask (True where eligible). Assets
            outside the universe receive NaN (flat) weight and are excluded
            from cross-sectional demeaning and gross scaling.

    Returns:
        Weight matrix with the same labels; NaN where no position is taken.
    """
    if universe_mask is not None:
        aligned_mask = universe_mask.reindex(index=alpha.index, columns=alpha.columns, fill_value=False)
        alpha = alpha.where(aligned_mask)
    valid = alpha.notna().sum(axis=1)
    centered = alpha.sub(alpha.mean(axis=1, skipna=True), axis=0)
    gross = centered.abs().sum(axis=1, skipna=True)
    weights = centered.div(gross.where(gross > _EPS), axis=0)
    return weights.where(valid >= min_names)


def _pnl_from_weights(
    weights: pd.DataFrame,
    returns: pd.DataFrame,
    config: BacktestConfig,
) -> tuple[pd.Series, pd.Series]:
    """Gross PnL and turnover from weights and *contemporaneous* bar returns.

    ``returns[t]`` must be the return realised **during** bar ``t``. The weights
    are lagged by ``config.execution_lag``, so the position held during bar ``t``
    is the one decided at ``t - lag``. This is the single place the execution lag
    is applied.

    Missing-data and open-position semantics:
    - Positions not held (held == 0.0 or NaN) contribute 0.0 PnL and do not require
      valid return data.
    - Open positions held (|held| > _EPS) require known returns. An unknown (NaN)
      return on an open position cannot be silently converted into zero PnL.
      If any held asset has an unknown return, the bar PnL is marked NaN.

    Returns:
        ``(gross_return_series, turnover_series)``.
    """
    # Ensure returns contains all columns in weights so missing return series for held assets
    # are never silently dropped by an inner join.
    missing_cols = weights.columns.difference(returns.columns)
    if not missing_cols.empty:
        returns = returns.reindex(columns=weights.columns.union(returns.columns))

    aligned_w, aligned_r = weights.align(returns, join="inner")
    held = aligned_w.shift(config.execution_lag)

    has_open_position = held.notna() & (held.abs() > _EPS)
    unknown_return_on_open_position = has_open_position & aligned_r.isna()

    # Asset-level PnL: unheld assets contribute 0.0; held assets contribute held * return
    pos_pnl = held.where(has_open_position, 0.0) * aligned_r
    pos_pnl = pos_pnl.where(has_open_position, 0.0)

    # If any open position has an unknown return, the bar PnL cannot be zeroed out
    bar_has_unknown = unknown_return_on_open_position.any(axis=1)
    pnl = pos_pnl.sum(axis=1, skipna=False)
    pnl = pnl.where(~bar_has_unknown, np.nan)

    # A bar with no held position earns nothing rather than NaN.
    pnl = pnl.where(has_open_position.any(axis=1) | bar_has_unknown, 0.0)

    turnover = turnover_series(held)
    return pnl, turnover


def _summarize(
    returns: pd.Series,
    turnover: pd.Series,
    config: BacktestConfig,
    weights: pd.DataFrame,
    ic: pd.Series | None,
) -> PerformanceMetrics:
    """Assemble the metric set from a return/turnover pair."""
    clean = returns.dropna()
    if clean.empty:
        return PerformanceMetrics(periods=0)

    total = float(clean.sum())
    sharpe = sharpe_ratio(clean, config.periods_per_year)
    mean_turnover = float(turnover.dropna().mean()) if turnover.notna().any() else float("nan")
    pnl_per_turnover = (
        float(total / max(turnover.dropna().sum(), _EPS)) * 1e4
        if turnover.notna().any()
        else float("nan")
    )

    mean_ic, ir, _ = ic_summary(ic) if ic is not None else (
        float("nan"), float("nan"), float("nan")
    )

    longs = (weights > 0).sum(axis=1)
    shorts = (weights < 0).sum(axis=1)

    return PerformanceMetrics(
        periods=int(len(clean)),
        total_return=total,
        cagr=cagr(clean, config.periods_per_year),
        sharpe=sharpe,
        volatility=annualized_volatility(clean, config.periods_per_year),
        max_drawdown=max_drawdown(clean),
        turnover=mean_turnover,
        margin=pnl_per_turnover,
        fitness=fitness_score(sharpe, total, mean_turnover),
        ic=mean_ic,
        ir=ir,
        long_count=float(longs.mean()),
        short_count=float(shorts.mean()),
    )


def _yearly_table(
    returns: pd.Series,
    turnover: pd.Series,
    weights: pd.DataFrame,
    ic: pd.Series | None,
    config: BacktestConfig,
) -> pd.DataFrame:
    """Per-calendar-year metric rows."""
    if returns.dropna().empty:
        return pd.DataFrame()

    rows: dict[int, dict[str, float]] = {}
    for year, chunk in returns.groupby(returns.index.year):
        year = int(year)
        year_turnover = turnover.loc[chunk.index]
        year_weights = weights.reindex(index=chunk.index)
        year_ic = ic.reindex(chunk.index) if ic is not None else None
        rows[year] = _summarize(
            chunk, year_turnover, config, year_weights, year_ic
        ).to_dict()

    table = pd.DataFrame.from_dict(rows, orient="index")
    table.index.name = "year"
    return table.sort_index()


def backtest_alpha(
    alpha: pd.DataFrame,
    bar_returns: pd.DataFrame,
    *,
    config: BacktestConfig | None = None,
    forward_return: pd.DataFrame | None = None,
    universe_mask: pd.DataFrame | None = None,
) -> BacktestResult:
    """Backtest one alpha as a self-financing long/short strategy.

    The alpha is converted to positions with the fixed convention in
    :func:`to_positions`, held with a one-bar execution lag, and marked against
    ``bar_returns``.

    Important Architecture Contract:
        - ``bar_returns`` must be continuous market returns computed from raw,
          unmasked market close prices (e.g. ``bar_returns_from_close(raw_close)``).
        - Dynamic universe constraints are applied to alpha signals / target weights
          (via ``universe_mask`` or pre-masked alpha signals), NOT to the market returns.
          An asset leaving the dynamic universe receives weight = 0, but its market return
          remains calculable so that exit trades close with genuine market prices rather
          than creating artificial NaN PnL.

    Args:
        alpha: Wide alpha-value matrix, ``timestamp x symbol``.
        bar_returns: Return realised **during** each bar, from raw close prices.
        config: Backtest parameters; defaults to hourly, zero-cost, lag 1.
        forward_return: Optional forward-return matrix used only for IC
            reporting. Never used for PnL.
        universe_mask: Optional boolean mask restricting trading eligibility.

    Returns:
        :class:`BacktestResult`.

    Raises:
        ValueError: If ``alpha`` and ``bar_returns`` share no symbols.
    """
    config = config or BacktestConfig()

    weights = to_positions(alpha, min_names=config.min_names, universe_mask=universe_mask)
    if weights.columns.intersection(bar_returns.columns).empty:
        raise ValueError("alpha and bar_returns share no symbols")

    gross, turnover = _pnl_from_weights(weights, bar_returns, config)

    if config.cost_bps > 0:
        # cost_bps is round-trip cost in basis points of traded notional.
        # turnover is one-way traded notional sum(|w[t] - w[t-1]|).
        # A round trip (entry + exit) has turnover = 2.0 per unit notional,
        # so each one-way leg is charged at (cost_bps / 2.0) / 1e4 = cost_bps / 2e4.
        cost = turnover * (config.cost_bps / 2e4)
        net = gross - cost.reindex(gross.index).fillna(0.0)
    else:
        net = gross

    ic = (
        information_coefficient(alpha, forward_return)
        if forward_return is not None
        else None
    )

    metrics = _summarize(net, turnover, config, weights, ic)
    yearly = _yearly_table(net, turnover, weights, ic, config)

    return BacktestResult(
        metrics=metrics,
        yearly=yearly,
        returns=net,
        equity=equity_curve(net),
        weights=weights,
        ic_series=ic,
    )


def backtest_portfolio(
    weights: pd.DataFrame,
    bar_returns: pd.DataFrame,
    *,
    config: BacktestConfig | None = None,
    universe_mask: pd.DataFrame | None = None,
) -> BacktestResult:
    """Backtest a pre-built target-weight panel.

    Unlike :func:`backtest_alpha` this takes weights directly, because the
    Portfolio Builder has already applied its own neutrality and scaling rules.
    This is the only entry point that is normally run **with** transaction costs
    (SAD section 4.12): alphas net against each other, so per-alpha costs would
    double-count trades the portfolio never makes.

    Args:
        weights: Target weight panel.
        bar_returns: Continuous market returns realised during each bar.
        config: Backtest parameters; set ``cost_bps`` for the net run.
        universe_mask: Optional boolean mask restricting trading eligibility.
            Out-of-universe positions are zeroed out.

    Returns:
        :class:`BacktestResult`.
    """
    config = config or BacktestConfig()
    if universe_mask is not None:
        aligned_mask = universe_mask.reindex(index=weights.index, columns=weights.columns, fill_value=False)
        weights = weights.where(aligned_mask)
    gross, turnover = _pnl_from_weights(weights, bar_returns, config)

    if config.cost_bps > 0:
        # cost_bps is round-trip cost in basis points of traded notional.
        # turnover is one-way traded notional sum(|w[t] - w[t-1]|).
        # A round trip (entry + exit) has turnover = 2.0 per unit notional,
        # so each one-way leg is charged at (cost_bps / 2.0) / 1e4 = cost_bps / 2e4.
        cost = turnover * (config.cost_bps / 2e4)
        net = gross - cost.reindex(gross.index).fillna(0.0)
    else:
        net = gross

    metrics = _summarize(net, turnover, config, weights, None)
    yearly = _yearly_table(net, turnover, weights, None, config)
    return BacktestResult(
        metrics=metrics,
        yearly=yearly,
        returns=net,
        equity=equity_curve(net),
        weights=weights,
    )
