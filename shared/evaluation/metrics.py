"""Shared performance-metric library.

One implementation of Sharpe, drawdown, turnover and friends is used by both the
single-alpha backtest and the portfolio backtest (SAD section 4.12), so the two
can never disagree.

All functions take a period-return series and an explicit ``periods_per_year``
so nothing silently assumes daily data — the research frequency here is hourly.

Accounting convention (see METRICS_DEFINITIONS_AND_METHODOLOGY.md):
    The book is re-scaled to unit gross exposure every bar, so PnL is **additive**
    in initial-capital units, not compounded:

        E_t = 1 + sum_{s=1..t} R_s
        MaxDD = max_t ( max_{s<=t} E_s - E_t )      (initial-capital units)

    The primary annualized return is the arithmetic ``mean(R) * periods_per_year``
    (:func:`annualized_return`). :func:`cagr` is retained only as a legacy metric:
    it compounds the additive equity curve and overstates annualized performance.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

#: Hourly bars in a 365-day crypto year (markets never close).
PERIODS_PER_YEAR_1H: float = 24 * 365
#: 5-minute bars per year.
PERIODS_PER_YEAR_5M: float = 12 * 24 * 365

_EPS = 1e-12


@dataclass(frozen=True, slots=True)
class PerformanceMetrics:
    """Metric set for one alpha or portfolio over one period.

    Attributes:
        periods: Number of return observations.
        total_return: Cumulative arithmetic sum of period returns, in
            initial-capital units (additive, not compounded).
        cagr: **Legacy** "Additive-Equity Growth", ``E_T ** (1/years) - 1``. It
            compounds an additive PnL stream and is not a true CAGR; kept so
            existing filters and artifacts are unchanged. Use
            :func:`annualized_return` for reporting.
        sharpe: Annualised mean/std of period returns, risk-free rate 0, ddof=1.
        volatility: Annualised standard deviation (ddof=1).
        max_drawdown: **MaxDD** of the additive equity curve, in initial-capital
            units (not a percentage of the running peak).
        turnover: Mean one-way per-bar position change ``sum|w_t - w_{t-1}|``.
        margin: Net PnL per unit of one-way turnover, in basis points.
        fitness: WorldQuant-style ``sharpe * sqrt(|total_return| / turnover)``,
            with ``turnover`` the mean per-bar (hourly) value.
        ic: Mean cross-sectional Spearman **rank** IC versus forward returns.
        ir: Per-period rank-ICIR, ``mean(IC) / std(IC)`` (not annualised).
        long_count: Mean number of long positions.
        short_count: Mean number of short positions.
    """

    periods: int = 0
    total_return: float = float("nan")
    cagr: float = float("nan")
    sharpe: float = float("nan")
    volatility: float = float("nan")
    max_drawdown: float = float("nan")
    turnover: float = float("nan")
    margin: float = float("nan")
    fitness: float = float("nan")
    ic: float = float("nan")
    ir: float = float("nan")
    long_count: float = float("nan")
    short_count: float = float("nan")

    def to_dict(self) -> dict[str, float]:
        """Plain-dict view for persistence and reporting."""
        return asdict(self)


def sharpe_ratio(returns: pd.Series, periods_per_year: float) -> float:
    """Annualised Sharpe ratio with a zero risk-free rate.

    Args:
        returns: Period return series.
        periods_per_year: Annualisation factor.

    Returns:
        Annualised Sharpe, or NaN when fewer than two observations or zero
        volatility.
    """
    clean = returns.dropna()
    if len(clean) < 2:
        return float("nan")
    std = float(clean.std(ddof=1))
    if std <= _EPS:
        return float("nan")
    return float(clean.mean() / std * np.sqrt(periods_per_year))


def annualized_volatility(returns: pd.Series, periods_per_year: float) -> float:
    """Annualised standard deviation of period returns."""
    clean = returns.dropna()
    if len(clean) < 2:
        return float("nan")
    return float(clean.std(ddof=1) * np.sqrt(periods_per_year))


def equity_curve(returns: pd.Series) -> pd.Series:
    """Cumulative equity from period returns, starting at 1.0.

    Additive accumulation matches the dollar-neutral, unit-gross convention used
    by the single-alpha backtest: the book is re-scaled every bar, so PnL does
    not compound into the position size.
    """
    return 1.0 + returns.fillna(0.0).cumsum()


def max_drawdown(returns: pd.Series) -> float:
    """MaxDD of the additive equity curve, in initial-capital units.

    Formula::

        E_t   = 1 + sum_{s=1..t} R_s
        MaxDD = max_t ( max_{s<=t} E_s - E_t )

    Peaks are taken over ``s >= 1``, so the initial capital ``E_0 = 1`` is not a
    peak candidate. In every QuantCard backtest the first return is exactly 0
    (the one-bar execution lag means no position on the first bar), so
    ``E_1 = E_0`` and this never changes the result.

    MaxDD is a drop in units of initial capital: 0.25 means the book lost 0.25x
    its starting capital from a prior peak. It is **not** a percentage of the
    peak equity, and it can exceed 1.0 when cumulative PnL falls below zero.
    NaN bars are dropped (they contribute no PnL).

    Returns:
        Non-negative MaxDD, or NaN if there are no valid returns.
    """
    clean = returns.dropna()
    if clean.empty:
        return float("nan")
    curve = equity_curve(clean)
    peak = curve.cummax()
    return float((peak - curve).max())


def cagr(returns: pd.Series, periods_per_year: float) -> float:
    """**Legacy** Additive-Equity Growth: ``E_T ** (periods_per_year / T) - 1``.

    Kept unchanged for backward compatibility (``PerformanceMetrics.cagr``).
    This compounds an *additive* PnL stream, which is not how the book accrues
    PnL, so it overstates annualised performance when ``E_T > 1`` (e.g. +170% in
    half a year reports ~642%/yr rather than ~343%/yr). It is NaN when
    ``E_T <= 0``. Report :func:`annualized_return` instead.
    """
    clean = returns.dropna()
    if clean.empty:
        return float("nan")
    years = len(clean) / periods_per_year
    if years <= _EPS:
        return float("nan")
    final = float(equity_curve(clean).iloc[-1])
    if final <= 0.0:
        return float("nan")
    return float(final ** (1.0 / years) - 1.0)


def turnover_series(weights: pd.DataFrame) -> pd.Series:
    """Per-bar one-way turnover.

    Formula:
        ``sum(|w[t] - w[t-1]|)`` over symbols.

    A NaN weight is treated as a zero position, so a symbol leaving the universe
    correctly registers as a trade out of that position. The first row of the
    input has no predecessor and reports 0. The backtest passes *held*
    (post-lag) weights whose first row is all-NaN, so the initial entry into the
    book is counted on the second bar. The final exit at the end of the sample
    is not counted.
    """
    filled = weights.fillna(0.0)
    return filled.diff().abs().sum(axis=1)


def fitness_score(
    sharpe: float, total_return: float, turnover: float
) -> float:
    """WorldQuant-style fitness.

    Formula:
        ``sharpe * sqrt(|total_return| / max(turnover, eps))``

    Rewards alphas that earn their Sharpe with less trading.
    """
    if not np.isfinite(sharpe) or not np.isfinite(total_return):
        return float("nan")
    denominator = max(abs(turnover), _EPS)
    return float(sharpe * np.sqrt(abs(total_return) / denominator))


def information_coefficient(
    signal: pd.DataFrame, forward_return: pd.DataFrame
) -> pd.Series:
    """Per-timestamp cross-sectional Spearman **rank** IC ("Rank IC").

    Throughout QuantCard, "IC" means this rank IC; no Pearson IC is computed.

    Ranks both sides across symbols within each timestamp and correlates them, so
    the result is invariant to any monotone rescaling of the signal.

    Args:
        signal: Alpha values at ``t``.
        forward_return: Return realised after ``t``.

    Returns:
        Series of per-timestamp IC values; NaN where fewer than three symbols
        have both a signal and a return.
    """
    left, right = signal.align(forward_return, join="inner")
    both = left.notna() & right.notna()
    left = left.where(both)
    right = right.where(both)

    valid = both.sum(axis=1)
    lr = left.rank(axis=1)
    rr = right.rank(axis=1)

    lc = lr.sub(lr.mean(axis=1), axis=0)
    rc = rr.sub(rr.mean(axis=1), axis=0)
    numerator = (lc * rc).sum(axis=1)
    denominator = np.sqrt((lc**2).sum(axis=1) * (rc**2).sum(axis=1))

    ic = numerator / denominator.where(denominator > _EPS)
    return ic.where(valid >= 3)


def ic_summary(ic: pd.Series) -> tuple[float, float, float]:
    """Summarise a rank-IC series.

    Returns:
        ``(mean_ic, ic_ir, t_stat)``. ``ic_ir`` is the per-period rank-ICIR
        ``mean / std`` (ddof=1, not annualised); ``t_stat`` is
        ``ic_ir * sqrt(n)``. The t-stat assumes independent IC observations. With
        the 1-bar forward horizon used in search there is no overlap, but serial
        correlation of IC is ignored, so treat it as indicative.
    """
    clean = ic.dropna()
    if len(clean) < 2:
        return float("nan"), float("nan"), float("nan")
    mean = float(clean.mean())
    std = float(clean.std(ddof=1))
    if std <= _EPS:
        return mean, float("nan"), float("nan")
    ir = mean / std
    return mean, float(ir), float(ir * np.sqrt(len(clean)))


# --------------------------------------------------------------------------- #
# Corrected / centralised helpers (metrics audit, 2026-11)
# --------------------------------------------------------------------------- #
def annualized_return(returns: pd.Series, periods_per_year: float) -> float:
    """Annualised arithmetic return: ``mean(R) * periods_per_year``.

    The correct annualisation for the additive (constant-capital) PnL convention.
    It replaces the legacy :func:`cagr` in reports. Units: initial capital per
    year. NaN bars are dropped.
    """
    clean = returns.dropna()
    if clean.empty:
        return float("nan")
    return float(clean.mean() * periods_per_year)


def calmar_ratio(returns: pd.Series, periods_per_year: float) -> float:
    """Calmar ratio: ``annualized_return / MaxDD``.

    Both terms are in initial-capital units, so the ratio is dimensionless. NaN
    when MaxDD is zero or undefined.
    """
    ann = annualized_return(returns, periods_per_year)
    dd = max_drawdown(returns)
    if not np.isfinite(ann) or not np.isfinite(dd) or dd <= _EPS:
        return float("nan")
    return float(ann / dd)


def cost_series(turnover: pd.Series, cost_bps: float) -> pd.Series:
    """Per-bar transaction cost for a round-trip cost of ``cost_bps``.

    ``cost_t = turnover_t * cost_bps / 2e4``, identical to the backtest's
    deduction: each one-way leg pays half the round-trip cost.
    """
    return turnover.fillna(0.0) * (cost_bps / 2e4)


def cumulative_cost(
    turnover: pd.Series,
    cost_bps: float,
    returns: pd.Series | None = None,
) -> float:
    """Exact cumulative transaction cost, in initial-capital units.

    ``sum_t turnover_t * cost_bps / 2e4``. When ``returns`` is given, only bars
    with a valid (non-NaN) return are summed. This matches how the cost enters
    ``total_return``: bars with NaN PnL are dropped from every metric.

    Replaces the earlier approximation ``mean(turnover) * len(returns) * c / 2e4``,
    which mixed NaN-dropped and NaN-included counts.
    """
    costs = cost_series(turnover, cost_bps)
    if returns is not None:
        costs = costs.reindex(returns.index).where(returns.notna())
    return float(costs.sum(skipna=True))


def drawdown_series(returns: pd.Series) -> pd.Series:
    """Drawdown path ``E_t - max_{s<=t} E_s`` (<= 0) in initial-capital units.

    ``-drawdown_series(r).min() == max_drawdown(r)``. NaN returns are treated as
    zero PnL, so the index is preserved for plotting.
    """
    curve = equity_curve(returns)
    return curve - curve.cummax()


def rolling_sharpe(
    returns: pd.Series,
    window: int,
    periods_per_year: float,
    min_periods: int | None = None,
) -> pd.Series:
    """Rolling annualised Sharpe: ``mean / std(ddof=1) * sqrt(ppy)`` over ``window`` bars.

    Zero-volatility windows give NaN. ``min_periods`` defaults to ``window``.
    """
    roll = returns.rolling(window, min_periods=min_periods or window)
    std = roll.std(ddof=1)
    return roll.mean() / std.where(std > _EPS) * np.sqrt(periods_per_year)


def rolling_volatility(
    returns: pd.Series,
    window: int,
    periods_per_year: float,
    min_periods: int | None = None,
) -> pd.Series:
    """Rolling annualised volatility: ``std(ddof=1) * sqrt(ppy)``."""
    roll = returns.rolling(window, min_periods=min_periods or window)
    return roll.std(ddof=1) * np.sqrt(periods_per_year)


#: Standard report labels: one name per metric, used by every script.
METRIC_LABELS: dict[str, str] = {
    "sharpe": "Sharpe",
    "total_return": "Net Return",
    "annualized_return": "Annualized Return",
    "legacy_cagr": "Legacy Additive-Equity Growth",
    "max_drawdown": "MaxDD",
    "volatility": "Annual Vol",
    "calmar": "Calmar",
    "turnover": "Hourly Turnover",
    "daily_turnover": "Daily Turnover",
    "cumulative_cost": "Cumulative Cost",
    "margin": "Margin (bps)",
    "ic": "Rank IC",
    "ir": "Rank ICIR",
}

#: Unit annotation for MaxDD in plots and tables.
MAXDD_UNITS = "initial-capital units"

#: Old column names found in existing artifacts -> standard names.
LEGACY_COLUMN_MAP: dict[str, str] = {
    "Max Drawdown": "MaxDD",
    "CAGR": "Legacy Additive-Equity Growth",
}


def normalize_metric_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Rename legacy metric columns (``Max Drawdown``, ``CAGR``) to standard names.

    Lets scripts read both old artifacts and new outputs. Columns that already
    use the standard name are left alone.
    """
    rename = {
        old: new
        for old, new in LEGACY_COLUMN_MAP.items()
        if old in df.columns and new not in df.columns
    }
    return df.rename(columns=rename)


def annualized_return_from_metrics(
    metrics: PerformanceMetrics, periods_per_year: float = PERIODS_PER_YEAR_1H
) -> float:
    """:func:`annualized_return` from a :class:`PerformanceMetrics` record.

    Exact, because ``total_return / periods`` is the mean of the valid returns.
    """
    if metrics.periods <= 0 or not np.isfinite(metrics.total_return):
        return float("nan")
    return float(metrics.total_return / metrics.periods * periods_per_year)


def calmar_from_metrics(
    metrics: PerformanceMetrics, periods_per_year: float = PERIODS_PER_YEAR_1H
) -> float:
    """:func:`calmar_ratio` from a :class:`PerformanceMetrics` record."""
    ann = annualized_return_from_metrics(metrics, periods_per_year)
    dd = metrics.max_drawdown
    if not np.isfinite(ann) or not np.isfinite(dd) or dd <= _EPS:
        return float("nan")
    return float(ann / dd)


def drawdown_from_equity(equity: pd.Series) -> pd.Series:
    """Drawdown path ``E_t - max_{s<=t} E_s`` from an additive equity curve."""
    return equity - equity.cummax()


def turnover_from_weights(
    weights: pd.DataFrame, index: pd.Index, execution_lag: int = 1
) -> pd.Series:
    """Per-bar one-way turnover of a backtest, rebuilt from its pre-lag target weights.

    Mirrors the backtest: weights are aligned to the return index, lagged by
    ``execution_lag``, then :func:`turnover_series` is applied. Use this with
    ``BacktestResult.weights`` and ``BacktestResult.returns.index``.
    """
    held = weights.reindex(index=index).shift(execution_lag)
    return turnover_series(held)
