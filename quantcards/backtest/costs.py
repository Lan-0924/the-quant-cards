"""Execution-realistic portfolio cost model.

The research backtest (:func:`quantcards.backtest.engine.backtest_portfolio`)
charges one flat fee on turnover. That is the right tool for comparing alphas,
but it leaves out three costs a live Binance USDT-M book actually pays:

1. **Exchange fees**: a per-side fee on traded notional (taker or maker).
2. **Bid-ask spread**: a taker crosses half the spread on every trade. Without
   historical order-book data, the half-spread is estimated from each symbol's
   trailing 24h quote volume, using a tiered schedule (:class:`CostModelConfig`).
3. **Market impact**: the square-root law,
   ``impact = Y * sigma_daily * sqrt(Q / V_daily)``, applied per asset per trade.
   ``Q`` is the traded notional in USD, so this cost depends on capital.
4. **Funding**: perpetual-futures funding settled on the position held at each
   funding timestamp. A positive rate means longs pay shorts:
   ``pnl_i = -w_i * rate_i``.

All liquidity inputs (volume, volatility) are trailing and shifted by one bar.
A trade executed at the start of bar ``t`` therefore only uses information from
bars ``<= t-1``, so no look-ahead is introduced.

Gross PnL and turnover come from :func:`_pnl_from_weights`, the same function the
research backtest uses. With spread, impact and funding switched off and
``fee_bps_per_side = cost_bps / 2``, :func:`realistic_backtest` therefore
reproduces ``backtest_portfolio(cost_bps=...)`` exactly (see tests).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from .engine import BacktestConfig, _pnl_from_weights, _summarize
from shared.evaluation.metrics import PerformanceMetrics

_EPS = 1e-12

#: Default half-spread schedule: (minimum trailing-24h quote volume in USD,
#: half-spread in bps). Checked top-down, so the first matching tier wins.
#: These are assumptions for Binance USDT-M perpetuals (BTC/ETH sit near one
#: tick; small caps quote several bps wide). They should be replaced with
#: spreads measured during paper trading.
DEFAULT_SPREAD_TIERS: tuple[tuple[float, float], ...] = (
    (1_000_000_000.0, 0.25),
    (200_000_000.0, 0.75),
    (50_000_000.0, 1.5),
    (10_000_000.0, 3.0),
    (0.0, 6.0),
)


@dataclass(frozen=True, slots=True)
class CostModelConfig:
    """Parameters of the realistic cost model.

    Attributes:
        fee_bps_per_side: Exchange fee per one-way trade, in bps of notional.
            Binance USDT-M VIP0: taker 5.0, maker 2.0.
        include_spread: Charge half the bid-ask spread on every trade.
        spread_tiers: ``(min_24h_quote_volume_usd, half_spread_bps)`` tiers.
        spread_multiplier: Scales every tier (stress testing).
        include_impact: Charge square-root market impact.
        impact_coef: ``Y`` in the square-root law (literature: ~0.5-1.5).
        capital_usd: Book size. Weights have unit gross exposure, so a weight
            change of ``dw`` trades ``|dw| * capital_usd`` USD.
        include_funding: Apply perpetual funding payments.
        volume_window_hours: Trailing window for daily dollar volume ``V``.
        vol_window_hours: Trailing window for daily volatility ``sigma``.
    """

    fee_bps_per_side: float = 5.0
    include_spread: bool = True
    spread_tiers: tuple[tuple[float, float], ...] = field(default=DEFAULT_SPREAD_TIERS)
    spread_multiplier: float = 1.0
    include_impact: bool = True
    impact_coef: float = 1.0
    capital_usd: float = 1_000_000.0
    include_funding: bool = True
    volume_window_hours: int = 24
    vol_window_hours: int = 168

    def __post_init__(self) -> None:
        if self.fee_bps_per_side < 0:
            raise ValueError("fee_bps_per_side must be >= 0")
        if self.capital_usd <= 0:
            raise ValueError("capital_usd must be > 0")
        if self.impact_coef < 0 or self.spread_multiplier < 0:
            raise ValueError("impact_coef and spread_multiplier must be >= 0")
        thresholds = [t for t, _ in self.spread_tiers]
        if thresholds != sorted(thresholds, reverse=True) or thresholds[-1] != 0.0:
            raise ValueError("spread_tiers must be sorted by descending volume and end at 0.0")

    def with_(self, **kwargs: object) -> "CostModelConfig":
        """Return a copy with some fields replaced."""
        return replace(self, **kwargs)


@dataclass(slots=True)
class RealisticBacktestResult:
    """Output of :func:`realistic_backtest`.

    Attributes:
        metrics: Metric set computed on the net return series.
        components: Per-bar ``gross, fee, spread, impact, funding, net`` (all in
            return units, i.e. fractions of capital). Costs are positive numbers.
            Funding is signed PnL (positive = received).
        turnover: Per-bar one-way turnover ``sum|dw|``.
        diagnostics: Scalar summary (cost totals, participation, coverage).
    """

    metrics: PerformanceMetrics
    components: pd.DataFrame
    turnover: pd.Series
    diagnostics: dict[str, float]


# --------------------------------------------------------------------------- #
# Inputs
# --------------------------------------------------------------------------- #
def held_positions(weights: pd.DataFrame, bar_returns: pd.DataFrame, execution_lag: int = 1) -> pd.DataFrame:
    """Positions held during each bar, aligned exactly as in :func:`_pnl_from_weights`."""
    missing = weights.columns.difference(bar_returns.columns)
    if not missing.empty:
        bar_returns = bar_returns.reindex(columns=weights.columns.union(bar_returns.columns))
    aligned_w, _ = weights.align(bar_returns, join="inner")
    return aligned_w.shift(execution_lag)


def trailing_daily_dollar_volume(quote_volume_1h: pd.DataFrame, window_hours: int = 24) -> pd.DataFrame:
    """Trailing 24h USD volume known *before* each bar opens (shifted one bar)."""
    min_periods = max(1, window_hours // 2)
    daily = quote_volume_1h.rolling(window_hours, min_periods=min_periods).sum() * (
        24.0 / window_hours
    )
    return daily.shift(1)


def trailing_daily_volatility(bar_returns: pd.DataFrame, window_hours: int = 168) -> pd.DataFrame:
    """Trailing daily return volatility (hourly std * sqrt(24)), shifted one bar."""
    min_periods = max(2, window_hours // 4)
    return (bar_returns.rolling(window_hours, min_periods=min_periods).std() * np.sqrt(24.0)).shift(1)


def half_spread_bps(daily_volume: pd.DataFrame, config: CostModelConfig) -> pd.DataFrame:
    """Map trailing daily volume to a half-spread (bps) using the tier schedule.

    Missing or zero volume falls into the widest (last) tier.
    """
    vol = daily_volume.fillna(0.0).to_numpy()
    out = np.full(vol.shape, config.spread_tiers[-1][1], dtype="float64")
    assigned = np.zeros(vol.shape, dtype=bool)
    for threshold, bps in config.spread_tiers:
        hit = (~assigned) & (vol >= threshold)
        out[hit] = bps
        assigned |= hit
    return pd.DataFrame(out * config.spread_multiplier, index=daily_volume.index, columns=daily_volume.columns)


def funding_matrix(
    funding: pd.DataFrame,
    index: pd.DatetimeIndex,
    columns: pd.Index,
) -> pd.DataFrame:
    """Turn long-format funding records into a bar-aligned rate matrix.

    Args:
        funding: Columns ``symbol``, ``funding_time`` (UTC datetime), ``funding_rate``.
        index: Hourly bar index (bar open times).
        columns: Symbols.

    Returns:
        Matrix of funding rates. Entry ``[t, s]`` is the rate settled at the
        **end** of bar ``t``: a payment at time ``T`` lands on the bar that opens
        at ``floor_hour(T) - 1h``. That bar's held position is the one open at
        ``T``, before the next rebalance. Bars without a settlement are 0.
    """
    if funding.empty:
        return pd.DataFrame(0.0, index=index, columns=columns)
    f = funding[funding["symbol"].isin(columns)].copy()
    ts = pd.to_datetime(f["funding_time"], utc=True).dt.floor("h") - pd.Timedelta(hours=1)
    if index.tz is None:
        ts = ts.dt.tz_localize(None)
    f["bar"] = ts.astype(index.dtype)
    wide = f.pivot_table(index="bar", columns="symbol", values="funding_rate", aggfunc="sum")
    return wide.reindex(index=index, columns=columns).fillna(0.0)


# --------------------------------------------------------------------------- #
# Backtest
# --------------------------------------------------------------------------- #
def realistic_backtest(
    weights: pd.DataFrame,
    bar_returns: pd.DataFrame,
    *,
    cost_config: CostModelConfig,
    quote_volume_1h: pd.DataFrame | None = None,
    funding_rates: pd.DataFrame | None = None,
    returns_history: pd.DataFrame | None = None,
    backtest_config: BacktestConfig | None = None,
) -> RealisticBacktestResult:
    """Backtest a target-weight panel under the realistic cost model.

    Args:
        weights: Target weights (pre-lag), unit gross exposure.
        bar_returns: Contemporaneous bar returns from raw close prices.
        cost_config: Cost model parameters.
        quote_volume_1h: Hourly USD quote volume (required for spread or impact).
        funding_rates: Bar-aligned funding-rate matrix from :func:`funding_matrix`
            (required when ``include_funding``).
        returns_history: Bar returns that include a warm-up period before the
            evaluation window, used only for trailing volatility. Defaults to
            ``bar_returns``. ``quote_volume_1h`` may likewise start before the window.
        backtest_config: Lag / annualisation. ``cost_bps`` here is ignored: all
            costs come from ``cost_config``.
    """
    bt_cfg = backtest_config or BacktestConfig()
    bt_cfg = BacktestConfig(
        periods_per_year=bt_cfg.periods_per_year,
        execution_lag=bt_cfg.execution_lag,
        cost_bps=0.0,
        min_names=bt_cfg.min_names,
    )
    cfg = cost_config

    gross, turnover = _pnl_from_weights(weights, bar_returns, bt_cfg)
    held = held_positions(weights, bar_returns, bt_cfg.execution_lag)
    trade = held.fillna(0.0).diff().abs()  # same definition as turnover_series
    idx, cols = trade.index, trade.columns

    fee = turnover * (cfg.fee_bps_per_side / 1e4)

    need_liquidity = cfg.include_spread or cfg.include_impact
    if need_liquidity and quote_volume_1h is None:
        raise ValueError("quote_volume_1h is required when spread or impact is enabled")

    spread = pd.Series(0.0, index=idx)
    impact = pd.Series(0.0, index=idx)
    diag: dict[str, float] = {}

    if need_liquidity:
        qv = quote_volume_1h.reindex(columns=cols)
        # Use the full history available in quote_volume_1h for the trailing
        # windows, then align to the evaluation bars.
        daily_v = trailing_daily_dollar_volume(qv, cfg.volume_window_hours).reindex(index=idx)
        traded_usd = trade * cfg.capital_usd
        trading = trade > _EPS
        missing_v = trading & (daily_v.isna() | (daily_v <= 0))
        diag["trades_missing_volume_frac"] = float(missing_v.to_numpy().sum() / max(trading.to_numpy().sum(), 1))

        if cfg.include_spread:
            hs = half_spread_bps(daily_v, cfg)
            spread = (trade * hs / 1e4).sum(axis=1)

        if cfg.include_impact and cfg.impact_coef > 0:
            br_full = (returns_history if returns_history is not None else bar_returns).reindex(columns=cols)
            sigma = trailing_daily_volatility(br_full, cfg.vol_window_hours).reindex(index=idx)
            # Fallbacks: a missing sigma takes the cross-sectional median for that
            # bar. A missing or zero volume takes the cross-sectional minimum
            # positive volume for that bar (conservative: the least liquid name).
            sigma = sigma.T.fillna(sigma.median(axis=1)).T
            v_floor = daily_v.where(daily_v > 0).min(axis=1)
            v_eff = daily_v.where(daily_v > 0).T.fillna(v_floor).T
            participation = traded_usd / v_eff
            impact_frac = cfg.impact_coef * sigma * np.sqrt(participation.clip(lower=0.0))
            impact = (trade * impact_frac).sum(axis=1, min_count=0).fillna(0.0)
            part_traded = participation.where(trading)
            diag["participation_median"] = float(np.nanmedian(part_traded.to_numpy())) if trading.to_numpy().any() else 0.0
            diag["participation_p99"] = float(np.nanpercentile(part_traded.to_numpy(), 99)) if trading.to_numpy().any() else 0.0
            diag["participation_max"] = float(np.nanmax(part_traded.to_numpy())) if trading.to_numpy().any() else 0.0

    funding_pnl = pd.Series(0.0, index=idx)
    if cfg.include_funding:
        if funding_rates is None:
            raise ValueError("funding_rates is required when include_funding is True")
        rates = funding_rates.reindex(index=idx, columns=cols).fillna(0.0)
        open_pos = held.fillna(0.0)
        funding_pnl = -(open_pos * rates).sum(axis=1)

    total_cost = fee + spread + impact
    net = gross - total_cost.reindex(gross.index).fillna(0.0) + funding_pnl.reindex(gross.index).fillna(0.0)

    components = pd.DataFrame(
        {"gross": gross, "fee": fee, "spread": spread, "impact": impact, "funding": funding_pnl, "net": net}
    )
    held_for_counts = held.reindex(net.index)
    metrics = _summarize(net, turnover, bt_cfg, held_for_counts, None)

    valid = net.notna()
    sum_turnover = float(turnover[valid].sum())
    diag.update(
        {
            "gross_return": float(gross[valid].sum()),
            "fee_total": float(fee[valid].sum()),
            "spread_total": float(spread[valid].sum()),
            "impact_total": float(impact[valid].sum()),
            "funding_total": float(funding_pnl[valid].sum()),
            "net_return": float(net[valid].sum()),
            "sum_turnover": sum_turnover,
            # Per-side fee (bps) at which the net cumulative return is exactly zero,
            # holding spread, impact and funding fixed (net is linear in the fee).
            "breakeven_fee_bps_per_side": (
                float((gross[valid].sum() - spread[valid].sum() - impact[valid].sum() + funding_pnl[valid].sum()) / sum_turnover * 1e4)
                if sum_turnover > _EPS
                else float("nan")
            ),
        }
    )
    return RealisticBacktestResult(metrics=metrics, components=components, turnover=turnover, diagnostics=diag)


__all__ = [
    "DEFAULT_SPREAD_TIERS",
    "CostModelConfig",
    "RealisticBacktestResult",
    "funding_matrix",
    "half_spread_bps",
    "held_positions",
    "realistic_backtest",
    "trailing_daily_dollar_volume",
    "trailing_daily_volatility",
]

