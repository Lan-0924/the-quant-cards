"""Pre-trade checks. Any violation blocks order submission for the cycle."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .config import PaperConfig


def pre_trade_violations(
    cfg: PaperConfig,
    target_weights: pd.Series,
    *,
    target_bar: pd.Timestamp,
    expected_bar: pd.Timestamp,
    coverage: float,
    margin_balance: float | None = None,
    peak_margin_balance: float | None = None,
    kill_file: Path | None = None,
) -> list[str]:
    """Reasons not to trade this cycle (empty list means go).

    Args:
        cfg: Limits.
        target_weights: Target weight per symbol for the executed book.
        target_bar: Bar the target was computed from.
        expected_bar: Last fully closed hourly bar according to exchange time.
        coverage: Share of the book's symbols that have the latest 5m bar.
        margin_balance: Current testnet margin balance, if known.
        peak_margin_balance: Highest margin balance seen so far, if known.
        kill_file: Path whose existence stops trading.
    """
    violations: list[str] = []
    kill_file = kill_file if kill_file is not None else cfg.kill_file
    if kill_file.exists():
        violations.append(f"kill switch present: {kill_file}")

    if target_bar != expected_bar:
        violations.append(f"stale target: computed from {target_bar}, expected {expected_bar}")
    if coverage < cfg.min_symbol_coverage:
        violations.append(f"data coverage {coverage:.0%} below {cfg.min_symbol_coverage:.0%}")

    weights = target_weights.dropna()
    if weights.empty or float(weights.abs().sum()) == 0.0:
        violations.append("target weights are empty")
    else:
        gross = float(weights.abs().sum())
        if gross > cfg.max_gross:
            violations.append(f"gross exposure {gross:.3f} above {cfg.max_gross}")

    if margin_balance is not None:
        if margin_balance <= 0:
            violations.append("testnet margin balance is not positive")
        elif cfg.total_capital_usdt > cfg.max_leverage * margin_balance:
            violations.append(
                f"capital {cfg.total_capital_usdt:,.0f} exceeds {cfg.max_leverage:g}x margin balance {margin_balance:,.0f}"
            )
        if peak_margin_balance and margin_balance < peak_margin_balance * (1.0 - cfg.max_drawdown_frac):
            violations.append(
                f"margin balance {margin_balance:,.0f} is more than {cfg.max_drawdown_frac:.0%} below peak {peak_margin_balance:,.0f}"
            )
    return violations


def pre_trade_warnings(cfg: PaperConfig, target_weights: pd.Series) -> list[str]:
    """Conditions worth logging that do not stop trading."""
    warnings: list[str] = []
    weights = target_weights.dropna()
    if not weights.empty:
        biggest = float(weights.abs().max())
        if biggest > cfg.max_symbol_weight:
            warnings.append(
                f"concentration: {weights.abs().idxmax()} is {biggest:.1%} of the book (above {cfg.max_symbol_weight:.0%})"
            )
    return warnings
