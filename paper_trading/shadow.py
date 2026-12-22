"""Shadow books: the published portfolios marked at live mainnet prices.

A shadow book is a forward extension of the research backtest. It uses the
frozen target weights recorded each hour and the research PnL and cost code,
so its numbers are directly comparable with ``artifacts/quantcards/realistic_costs``.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from quantcards.backtest import BacktestConfig, backtest_portfolio, bar_returns_from_close
from quantcards.backtest.costs import CostModelConfig, funding_matrix, realistic_backtest
from shared.evaluation.metrics import PERIODS_PER_YEAR_1H
from .config import PaperConfig, book_slug

logger = logging.getLogger(__name__)

FEE_ONLY = dict(include_spread=False, include_impact=False, include_funding=False)


def cost_scenarios(capital: float) -> dict[str, CostModelConfig]:
    """Same scenario definitions as ``scripts/quantcards/evaluate_realistic_costs.py::scenarios``."""
    base = CostModelConfig(capital_usd=capital)
    return {
        "taker_fee": base.with_(fee_bps_per_side=5.0, **FEE_ONLY),
        "realistic_taker": base.with_(fee_bps_per_side=5.0),
        "maker_bound": base.with_(fee_bps_per_side=2.0, include_spread=False, include_impact=False),
    }


def shadow_book(
    weights: pd.DataFrame,
    close: pd.DataFrame,
    quote_volume: pd.DataFrame,
    funding: pd.DataFrame,
    *,
    capital: float,
) -> tuple[pd.DataFrame, list[dict]]:
    """Per-bar returns and summary rows for one book.

    Args:
        weights: Frozen target weights (pre-lag) from the book's start.
        close: Unmasked 1h close for all symbols, including warm-up history.
        quote_volume: 1h quote volume (sum), including warm-up history.
        funding: Long-format funding records.
        capital: Book size for the spread and impact model.

    Returns:
        ``(returns, rows)``: a frame of per-bar net returns per scenario, and
        one summary dict per scenario.
    """
    cols = weights.columns
    full_returns = bar_returns_from_close(close.reindex(columns=cols))
    returns = full_returns.loc[full_returns.index >= weights.index[0]]
    qv = quote_volume.reindex(columns=cols)
    fund = funding_matrix(funding, returns.index, cols)

    series: dict[str, pd.Series] = {}
    rows: list[dict] = []

    def summarise(name: str, metrics, extra: dict | None = None) -> None:
        net = series[name]
        rows.append(
            {
                "scenario": name,
                "bars": int(net.notna().sum()),
                "net_return": metrics.total_return,
                "annualized_return": float(net.mean() * PERIODS_PER_YEAR_1H) if net.notna().any() else float("nan"),
                "sharpe": metrics.sharpe,
                "annual_vol": metrics.volatility,
                "max_drawdown": metrics.max_drawdown,
                "hourly_turnover": metrics.turnover,
                **(extra or {}),
            }
        )

    for cost in (0.0, 6.0):
        name = f"flat_{cost:g}bps"
        result = backtest_portfolio(weights, returns, config=BacktestConfig(cost_bps=cost))
        series[name] = result.returns
        summarise(name, result.metrics)

    for name, cost_cfg in cost_scenarios(capital).items():
        result = realistic_backtest(
            weights,
            returns,
            cost_config=cost_cfg,
            quote_volume_1h=qv,
            funding_rates=fund,
            returns_history=full_returns,
        )
        series[name] = result.components["net"]
        d = result.diagnostics
        summarise(
            name,
            result.metrics,
            {
                "gross_return": d["gross_return"],
                "fee_cost": d["fee_total"],
                "spread_cost": d["spread_total"],
                "impact_cost": d["impact_total"],
                "funding_pnl": d["funding_total"],
            },
        )
    return pd.DataFrame(series), rows


def run_shadow_books(
    cfg: PaperConfig,
    books: dict[str, pd.DataFrame],
    close: pd.DataFrame,
    quote_volume: pd.DataFrame,
    funding: pd.DataFrame,
) -> pd.DataFrame:
    """Write per-book return files and return the summary table for all books."""
    summary: list[dict] = []
    for key, weights in books.items():
        if len(weights) < 3:
            logger.info("%s: only %d weight rows, shadow PnL skipped", key, len(weights))
            continue
        returns, rows = shadow_book(weights, close, quote_volume, funding, capital=cfg.shadow_capital_usd)
        folder: Path = cfg.books_dir / book_slug(key)
        folder.mkdir(parents=True, exist_ok=True)
        returns.to_csv(folder / "shadow_returns.csv", index_label="timestamp")
        universe, alpha_set, method = key.split("|")
        for row in rows:
            summary.append({"universe": universe, "alpha_set": alpha_set, "method": method, **row})
    table = pd.DataFrame(summary)
    if not table.empty:
        cfg.reports_dir.mkdir(parents=True, exist_ok=True)
        table.to_csv(cfg.reports_dir / "shadow_metrics.csv", index=False)
    return table
