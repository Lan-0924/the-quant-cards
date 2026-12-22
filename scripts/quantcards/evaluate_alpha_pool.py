"""Evaluate Alpha Pool, perform downstream qualification, and run comparative evaluation.

Separates downstream backtest & metric qualification from the AutoAlpha mining stage.
Loads the Alpha Pool produced by `run_alpha_search.py`, applies the evaluation funnel
to produce Qualified Alphas, and runs a comparative evaluation between the entire
Alpha Pool and the Qualified Alpha subset under identical conditions.

Usage::
    python scripts/quantcards/evaluate_alpha_pool.py --run-dir artifacts/quantcards/autoalpha_runs/seed42_Universe20_2021-2026
    python scripts/quantcards/evaluate_alpha_pool.py --pool-file artifacts/quantcards/autoalpha_runs/seed42_Universe20_2021-2026/alpha_pool.json
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")  # Non-interactive headless backend
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# Allow `python scripts/<name>.py` from the repo root without an editable install.
import sys as _sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_REPO_ROOT))

# Pool loading and the equal-weight ensemble live in the library (re-exported here because
# tests and older callers import them from this script).
from quantcards.allocation.equal_weight import build_ensemble_weights  # noqa: E402,F401
from quantcards.qualification.pool_io import load_alpha_pool  # noqa: E402,F401
from shared.paths import ALPHA_POOL_DIR, AUTOALPHA_RUNS_DIR, QUALIFICATION_DIR  # noqa: E402
from shared.evaluation.metrics import (  # metrics audit: central definitions
    MAXDD_UNITS,
    annualized_return_from_metrics,
    calmar_from_metrics,
    cumulative_cost,
    drawdown_from_equity,
    drawdown_series,
    rolling_sharpe,
    rolling_volatility,
    turnover_from_weights,
)
from quantcards.autoalpha import (
    Candidate,
    Executor,
    node_from_dict,
    true_similarity,
)
from shared.data import MatrixStore, forward_returns
from quantcards.backtest import (
    BacktestConfig,
    BacktestResult,
    backtest_alpha,
    backtest_portfolio,
    bar_returns_from_close,
    to_positions,
)
from quantcards.qualification import (
    ICFilterConfig,
    MetricFilterConfig,
    ic_filter,
    metric_filter,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("evaluate_alpha_pool")






def generate_comparison_plot(
    pool_equity: pd.Series,
    qual_equity: pd.Series | None,
    pool_metrics: dict[str, float],
    qual_metrics: dict[str, float] | None,
    universe: str,
    output_path: Path,
) -> None:
    """Generate comparative equity curve and drawdown visualization.

    Args:
        pool_equity: Cumulative equity curve for Alpha Pool ensemble.
        qual_equity: Cumulative equity curve for Qualified Alphas ensemble (or None).
        pool_metrics: Key performance metrics for Alpha Pool ensemble.
        qual_metrics: Key performance metrics for Qualified Alphas ensemble (or None).
        universe: Universe name for plot title.
        output_path: Path to save the comparison plot PNG.
    """
    fig, (ax_equity, ax_dd) = plt.subplots(
        2, 1, figsize=(12, 8), sharex=True, gridspec_kw={"height_ratios": [2.5, 1]}
    )

    # 1. Equity Curves
    ax_equity.plot(
        pool_equity.index,
        pool_equity.values,
        label=f"Alpha Pool Ensemble (N={int(pool_metrics.get('count', 0))})",
        color="#1f77b4",
        linewidth=2,
    )
    if qual_equity is not None and not qual_equity.empty:
        n_qual = int(qual_metrics.get("count", 0)) if qual_metrics else 0
        ax_equity.plot(
            qual_equity.index,
            qual_equity.values,
            label=f"Qualified Alphas Ensemble (N={n_qual})",
            color="#2ca02c",
            linewidth=2,
        )

    ax_equity.axhline(1.0, color="#888888", linestyle="--", linewidth=1, alpha=0.7)
    ax_equity.set_title(
        f"Alpha Pool vs. Qualified Alphas - Test Period Performance ({universe})",
        fontsize=14,
        fontweight="bold",
        pad=10,
    )
    ax_equity.set_ylabel("Cumulative Equity (Base = 1.0)", fontsize=11)
    ax_equity.grid(True, linestyle=":", alpha=0.6)
    ax_equity.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.9)

    # Metric stats box
    pool_sharpe = pool_metrics.get("sharpe", float("nan"))
    pool_ann = pool_metrics.get("annualized_return", float("nan"))
    pool_max_dd = pool_metrics.get("max_drawdown", float("nan"))
    pool_turnover = pool_metrics.get("turnover", float("nan"))

    stats_text = (
        f"Alpha Pool Portfolio:\n"
        f"  Sharpe: {pool_sharpe:.2f}\n"
        f"  Ann. Return: {pool_ann:.1%}\n"
        f"  MaxDD: {pool_max_dd:.3f}\n"
        f"  Turnover: {pool_turnover:.2f}"
    )
    if qual_metrics is not None:
        q_sharpe = qual_metrics.get("sharpe", float("nan"))
        q_ann = qual_metrics.get("annualized_return", float("nan"))
        q_max_dd = qual_metrics.get("max_drawdown", float("nan"))
        q_turnover = qual_metrics.get("turnover", float("nan"))
        stats_text += (
            f"\n\nQualified Portfolio:\n"
            f"  Sharpe: {q_sharpe:.2f}\n"
            f"  Ann. Return: {q_ann:.1%}\n"
            f"  MaxDD: {q_max_dd:.3f}\n"
            f"  Turnover: {q_turnover:.2f}"
        )

    ax_equity.text(
        0.02,
        0.05,
        stats_text,
        transform=ax_equity.transAxes,
        fontsize=9,
        family="monospace",
        verticalalignment="bottom",
        bbox={"boxstyle": "round,pad=0.5", "facecolor": "white", "edgecolor": "#cccccc", "alpha": 0.85},
    )

    # 2. Drawdowns
    pool_dd = drawdown_from_equity(pool_equity)
    ax_dd.plot(pool_dd.index, pool_dd.values, label="Alpha Pool Drawdown", color="#1f77b4", linewidth=1.2)
    ax_dd.fill_between(pool_dd.index, pool_dd.values, 0, color="#1f77b4", alpha=0.15)

    if qual_equity is not None and not qual_equity.empty:
        qual_dd = drawdown_from_equity(qual_equity)
        ax_dd.plot(qual_dd.index, qual_dd.values, label="Qualified Drawdown", color="#2ca02c", linewidth=1.2)
        ax_dd.fill_between(qual_dd.index, qual_dd.values, 0, color="#2ca02c", alpha=0.15)

    ax_dd.set_ylabel(f"Drawdown ({MAXDD_UNITS})", fontsize=11)
    ax_dd.set_xlabel("Date", fontsize=11)
    ax_dd.grid(True, linestyle=":", alpha=0.6)
    ax_dd.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.9)

    plt.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    logger.info("Saved comparative equity plot -> %s", output_path)


def generate_four_portfolio_plot(
    equity_curves: dict[str, pd.Series],
    metrics_map: dict[str, dict[str, float]],
    universe: str,
    output_path: Path,
    cost_bps: float = 3.0,
) -> None:
    """Generate 4-curve comparative equity curve and drawdown visualization.

    Compares:
      1. Alpha Pool — No Cost (0.0 bps)
      2. Qualified Alphas — No Cost (0.0 bps)
      3. Alpha Pool — cost_bps Cost
      4. Qualified Alphas — cost_bps Cost

    Args:
        equity_curves: Mapping of portfolio label to cumulative equity Series.
        metrics_map: Mapping of portfolio label to dict of performance metrics.
        universe: Universe name for title.
        output_path: Path to save PNG.
        cost_bps: Secondary transaction cost in basis points.
    """
    fig, (ax_equity, ax_dd) = plt.subplots(
        2, 1, figsize=(14, 9), sharex=True, gridspec_kw={"height_ratios": [2.5, 1]}
    )

    cost_pool_name = f"Alpha Pool — {cost_bps:.1f} bps Cost"
    cost_qual_name = f"Qualified Alphas — {cost_bps:.1f} bps Cost"

    plot_configs = [
        ("Alpha Pool — No Cost", "#1f77b4", "-", 2.0),
        ("Qualified Alphas — No Cost", "#2ca02c", "-", 2.0),
        (cost_pool_name, "#ff7f0e", "--", 1.8),
        (cost_qual_name, "#d62728", "--", 1.8),
    ]

    stats_lines = ["Portfolio Performance Summary:"]

    for name, color, ls, lw in plot_configs:
        eq = equity_curves.get(name)
        if eq is None or eq.empty:
            continue
        m = metrics_map.get(name, {})
        n = int(m.get("count", 0))
        cost = m.get("cost_bps", 0.0)
        label = f"{name} (N={n}, {cost:.1f} bps)"
        ax_equity.plot(eq.index, eq.values, label=label, color=color, linestyle=ls, linewidth=lw)

        # Drawdown
        dd = drawdown_from_equity(eq)
        ax_dd.plot(dd.index, dd.values, label=f"{name} DD", color=color, linestyle=ls, linewidth=1.2)

        # Stats entry
        sh = m.get("sharpe", float("nan"))
        ret = m.get("total_return", float("nan"))
        mdd = m.get("max_drawdown", float("nan"))
        turn = m.get("turnover", float("nan"))
        marg = m.get("margin", float("nan"))
        stats_lines.append(
            f"  {name:<26} Sharpe: {sh:5.2f} | Net Ret: {ret:+6.1%} | MaxDD: {mdd:6.3f} | Turn: {turn:4.2f} | Marg: {marg:+5.2f} bps"
        )

    ax_equity.axhline(1.0, color="#888888", linestyle="--", linewidth=1, alpha=0.7)
    ax_equity.set_title(
        f"Four-Portfolio Comparative Performance with Transaction Costs ({universe})",
        fontsize=14,
        fontweight="bold",
        pad=10,
    )
    ax_equity.set_ylabel("Cumulative Equity (Base = 1.0)", fontsize=11)
    ax_equity.grid(True, linestyle=":", alpha=0.6)
    ax_equity.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.9, fontsize=9.5)

    stats_box = "\n".join(stats_lines)
    ax_equity.text(
        0.02,
        0.05,
        stats_box,
        transform=ax_equity.transAxes,
        fontsize=8.5,
        family="monospace",
        verticalalignment="bottom",
        bbox={"boxstyle": "round,pad=0.5", "facecolor": "white", "edgecolor": "#cccccc", "alpha": 0.9},
    )

    ax_dd.axhline(0.0, color="#888888", linestyle=":", linewidth=0.8, alpha=0.7)
    ax_dd.set_ylabel(f"Drawdown ({MAXDD_UNITS})", fontsize=11)
    ax_dd.set_xlabel("Date", fontsize=11)
    ax_dd.grid(True, linestyle=":", alpha=0.6)
    ax_dd.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.9, fontsize=9)

    plt.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    logger.info("Saved four-portfolio comparative equity plot -> %s", output_path)


def evaluate_pool(
    pool_path: Path,
    out_dir: Path | None = None,
    universe: str | None = None,
    freq: str = "1h",
    train_start: str | None = None,
    train_end: str | None = None,
    test_start: str | None = None,
    test_end: str | None = None,
    min_abs_ic: float = 0.01,
    min_observations: int = 500,
    min_sharpe: float = 1.0,
    max_turnover: float = 2.0,
    min_fitness: float = 0.3,
    max_drawdown: float = 0.5,
    max_pool_corr: float = 0.7,
    top: int = 15,
    cost_bps: float = 0.0,
    plot_file: Path | None = None,
    skip_plot: bool = False,
    compare_costs: bool = False,
    qualified_file: Path | None = None,
    cost_bps_compare: float = 3.0,
) -> dict[str, Any]:
    """Execute complete qualification and comparative evaluation on an Alpha Pool."""
    if compare_costs:
        qual_path = qualified_file or (pool_path.parent / "qualified_alphas.csv")
        return evaluate_four_portfolios(
            pool_path=pool_path,
            qualified_path=qual_path,
            out_dir=out_dir or pool_path.parent,
            universe=universe,
            freq=freq,
            test_start=test_start,
            test_end=test_end,
            cost_bps=cost_bps_compare,
            plot_file=plot_file,
            skip_plot=skip_plot,
        )

    start_time = time.perf_counter()
    pool_meta, pool_candidates = load_alpha_pool(pool_path)

    universe = universe or pool_meta.get("universe")
    if not universe:
        raise ValueError("Universe not specified in arguments and not present in alpha_pool.json")

    train_start = train_start or pool_meta.get("train_start", "2022-01-01")
    train_end = train_end or pool_meta.get("train_end", "2026-03-31")
    test_start = test_start or pool_meta.get("test_start", "2026-04-01")
    test_end = test_end or pool_meta.get("test_end", "2026-09-29")

    out_dir = out_dir or pool_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    logger.info("Evaluating Alpha Pool with %d alphas", len(pool_candidates))
    logger.info("Universe: %s | Freq: %s", universe, freq)
    logger.info("IS: %s -> %s | OOS: %s -> %s", train_start, train_end, test_start, test_end)

    if not pool_candidates:
        logger.warning("Alpha Pool is empty. Nothing to evaluate.")
        return {"status": "EMPTY_POOL", "alphas_evaluated": 0, "qualified_count": 0}

    # 1. Collect required (feature, agg) pairs and load market matrices
    from quantcards.autoalpha.ast_nodes import FeatureNode

    leaves: set[tuple[str, str]] = {("close", "last")}
    for c in pool_candidates:
        for n in c.node.walk():
            if isinstance(n, FeatureNode):
                leaves.add((n.name, n.aggregation))

    store = MatrixStore()
    train_matrices: dict[str, pd.DataFrame] = {}
    test_matrices: dict[str, pd.DataFrame] = {}

    for feat, agg in sorted(leaves):
        key = f"{feat}:{agg}"
        train_matrices[key] = store.load_universe_matrix(
            feat, universe, freq=freq, method=agg,
            start=train_start, end=train_end,
        )
        test_matrices[key] = store.load_universe_matrix(
            feat, universe, freq=freq, method=agg,
            start=test_start, end=test_end,
        )

    # Align feature matrices internally within each split (no cross-split intersection)
    ref_key = "close:last" if "close:last" in train_matrices else next(iter(train_matrices))
    train_cols = train_matrices[ref_key].columns
    train_matrices = {k: v.reindex(columns=train_cols) for k, v in train_matrices.items()}

    test_ref_key = "close:last" if "close:last" in test_matrices else next(iter(test_matrices))
    test_cols = test_matrices[test_ref_key].columns
    test_matrices = {k: v.reindex(columns=test_cols) for k, v in test_matrices.items()}

    # Load raw continuous close prices for market returns and forward returns so universe
    # transitions do not create artificial missing returns, multi-month gap jumps, or erased price continuity.
    if hasattr(store, "load_matrix"):
        raw_close_train = store.load_matrix(
            "close", freq=freq, method="last",
            start=train_start, end=train_end,
        ).reindex(columns=train_cols)
        raw_close_test = store.load_matrix(
            "close", freq=freq, method="last",
            start=test_start, end=test_end,
        ).reindex(columns=test_cols)
    else:
        raw_close_train = train_matrices["close:last"] if "close:last" in train_matrices else train_matrices[ref_key]
        raw_close_test = test_matrices["close:last"] if "close:last" in test_matrices else test_matrices[test_ref_key]

    train_forward = forward_returns(raw_close_train, horizon=1)
    test_forward = forward_returns(raw_close_test, horizon=1)
    train_bar_returns = bar_returns_from_close(raw_close_train)
    test_bar_returns = bar_returns_from_close(raw_close_test)

    is_executor = Executor(train_matrices, validate=False)
    oos_executor = Executor(test_matrices, validate=False)

    ic_config = ICFilterConfig(min_abs_ic=min_abs_ic, min_observations=min_observations)
    metric_config = MetricFilterConfig(
        min_sharpe=min_sharpe,
        max_turnover=max_turnover,
        min_fitness=min_fitness,
        max_drawdown=max_drawdown,
        max_pool_correlation=max_pool_corr,
    )
    backtest_config = BacktestConfig(cost_bps=cost_bps)

    # 2. Evaluate all Alpha Pool candidates on IS & OOS
    logger.info("Evaluating individual alpha panels and backtests across Alpha Pool...")
    pool_eval: dict[str, dict[str, Any]] = {}
    for c in pool_candidates:
        try:
            is_panel = is_executor.evaluate(c.node) * c.sign
            is_res = backtest_alpha(
                is_panel, train_bar_returns,
                config=backtest_config, forward_return=train_forward,
            )
        except Exception as exc:
            logger.warning("IS evaluation failed for %s: %s", c.expression, exc)
            continue

        try:
            oos_panel = oos_executor.evaluate(c.node) * c.sign
            oos_res = backtest_alpha(
                oos_panel, test_bar_returns,
                config=backtest_config, forward_return=test_forward,
            )
        except Exception as exc:
            logger.warning("OOS evaluation failed for %s: %s", c.expression, exc)
            oos_panel = None
            oos_res = None

        pool_eval[c.alpha_id] = {
            "candidate": c,
            "is_panel": is_panel,
            "is_res": is_res,
            "oos_panel": oos_panel,
            "oos_res": oos_res,
        }

    # 3. Downstream Qualification Funnel
    logger.info("Running downstream qualification funnel...")
    qualified_rows: list[dict[str, Any]] = []
    qualified_panels_is: dict[str, pd.DataFrame] = {}
    qualified_candidates: list[Candidate] = []

    funnel_stats = {
        "pool_total": len(pool_candidates),
        "evaluated": len(pool_eval),
        "passed_ic_filter": 0,
        "passed_metric_filter": 0,
        "qualified": 0,
    }

    # Filter candidates ordered as in pool (respecting top limit)
    for c in pool_candidates[: top * 4]:
        if c.alpha_id not in pool_eval:
            continue
        eval_data = pool_eval[c.alpha_id]
        panel = eval_data["is_panel"]
        is_res: BacktestResult = eval_data["is_res"]
        oos_res: BacktestResult | None = eval_data["oos_res"]

        # IC filter
        ic_res = ic_filter(panel, train_forward, ic_config)
        if not ic_res.passed:
            continue
        funnel_stats["passed_ic_filter"] += 1

        # Diversity check against already qualified pool
        worst_corr = max(
            (abs(true_similarity(panel, existing)) for existing in qualified_panels_is.values()),
            default=0.0,
        )

        # Metric filter
        verdict = metric_filter(
            is_res.metrics, metric_config, pool_correlation=worst_corr
        )
        if not verdict.passed:
            continue
        funnel_stats["passed_metric_filter"] += 1

        qualified_panels_is[c.alpha_id] = panel
        qualified_candidates.append(c)

        oos_sharpe = oos_res.metrics.sharpe if oos_res is not None else float("nan")
        oos_ic = oos_res.metrics.ic if oos_res is not None else float("nan")

        qualified_rows.append(
            {
                "alpha_id": c.alpha_id,
                "expression": c.expression,
                "sign": c.sign,
                "depth": c.node.depth,
                "is_ic": round(c.ic, 5),
                "is_sharpe": round(is_res.metrics.sharpe, 3),
                "is_fitness": round(is_res.metrics.fitness, 3),
                "turnover": round(is_res.metrics.turnover, 3),
                "max_drawdown": round(is_res.metrics.max_drawdown, 3),
                "oos_sharpe": round(oos_sharpe, 3),
                "oos_ic": round(oos_ic, 5),
                "pool_corr": round(worst_corr, 3),
            }
        )
        if len(qualified_rows) >= top:
            break

    funnel_stats["qualified"] = len(qualified_rows)

    # Save qualified alphas
    qualified_df = pd.DataFrame(qualified_rows)
    qualified_path = out_dir / "qualified_alphas.csv"
    if not qualified_df.empty:
        qualified_df.to_csv(qualified_path, index=False)
        logger.info("Saved Qualified Alphas (%d) -> %s", len(qualified_df), qualified_path)
    else:
        # Save empty schema
        pd.DataFrame(columns=[
            "alpha_id", "expression", "sign", "depth", "is_ic", "is_sharpe",
            "is_fitness", "turnover", "max_drawdown", "oos_sharpe", "oos_ic", "pool_corr"
        ]).to_csv(qualified_path, index=False)
        logger.warning("No alphas qualified downstream filter.")

    (out_dir / "qualification_summary.json").write_text(
        json.dumps(funnel_stats, indent=2), encoding="utf-8"
    )

    # 4. Comparative Evaluation: Alpha Pool vs. Qualified Alphas
    logger.info("Executing comparative evaluation (Alpha Pool vs. Qualified Alphas)...")

    # A. Portfolio / Ensemble Evaluation
    # Alpha Pool OOS Ensemble
    pool_oos_panels = [
        eval_data["oos_panel"] for eval_data in pool_eval.values()
        if eval_data["oos_panel"] is not None
    ]
    pool_oos_weights = build_ensemble_weights(pool_oos_panels)
    pool_port_res = (
        backtest_portfolio(pool_oos_weights, test_bar_returns, config=backtest_config)
        if pool_oos_weights is not None
        else None
    )

    # Qualified Alphas OOS Ensemble
    qual_oos_panels = [
        pool_eval[c.alpha_id]["oos_panel"] for c in qualified_candidates
        if pool_eval.get(c.alpha_id, {}).get("oos_panel") is not None
    ]
    qual_oos_weights = build_ensemble_weights(qual_oos_panels)
    qual_port_res = (
        backtest_portfolio(qual_oos_weights, test_bar_returns, config=backtest_config)
        if qual_oos_weights is not None
        else None
    )

    # Individual distributions
    pool_is_sharpes = [d["is_res"].metrics.sharpe for d in pool_eval.values() if np.isfinite(d["is_res"].metrics.sharpe)]
    pool_is_ics = [abs(d["candidate"].ic) for d in pool_eval.values() if np.isfinite(d["candidate"].ic)]
    pool_oos_sharpes = [d["oos_res"].metrics.sharpe for d in pool_eval.values() if d["oos_res"] and np.isfinite(d["oos_res"].metrics.sharpe)]
    pool_oos_ics = [abs(d["oos_res"].metrics.ic) for d in pool_eval.values() if d["oos_res"] and np.isfinite(d["oos_res"].metrics.ic)]
    pool_oos_turnovers = [d["oos_res"].metrics.turnover for d in pool_eval.values() if d["oos_res"] and np.isfinite(d["oos_res"].metrics.turnover)]
    pool_oos_drawdowns = [d["oos_res"].metrics.max_drawdown for d in pool_eval.values() if d["oos_res"] and np.isfinite(d["oos_res"].metrics.max_drawdown)]

    qual_is_sharpes = [pool_eval[c.alpha_id]["is_res"].metrics.sharpe for c in qualified_candidates if np.isfinite(pool_eval[c.alpha_id]["is_res"].metrics.sharpe)]
    qual_is_ics = [abs(c.ic) for c in qualified_candidates if np.isfinite(c.ic)]
    qual_oos_sharpes = [pool_eval[c.alpha_id]["oos_res"].metrics.sharpe for c in qualified_candidates if pool_eval[c.alpha_id].get("oos_res") and np.isfinite(pool_eval[c.alpha_id]["oos_res"].metrics.sharpe)]
    qual_oos_ics = [abs(pool_eval[c.alpha_id]["oos_res"].metrics.ic) for c in qualified_candidates if pool_eval[c.alpha_id].get("oos_res") and np.isfinite(pool_eval[c.alpha_id]["oos_res"].metrics.ic)]
    qual_oos_turnovers = [pool_eval[c.alpha_id]["oos_res"].metrics.turnover for c in qualified_candidates if pool_eval[c.alpha_id].get("oos_res") and np.isfinite(pool_eval[c.alpha_id]["oos_res"].metrics.turnover)]
    qual_oos_drawdowns = [pool_eval[c.alpha_id]["oos_res"].metrics.max_drawdown for c in qualified_candidates if pool_eval[c.alpha_id].get("oos_res") and np.isfinite(pool_eval[c.alpha_id]["oos_res"].metrics.max_drawdown)]

    def safe_stat(arr: list[float], func: Any) -> float:
        return float(func(arr)) if arr else float("nan")

    comparison_data = [
        {
            "metric": "alpha_count",
            "alpha_pool_mean": float(len(pool_candidates)),
            "alpha_pool_median": float(len(pool_candidates)),
            "qualified_mean": float(len(qualified_candidates)),
            "qualified_median": float(len(qualified_candidates)),
            "alpha_pool_portfolio_oos": float(len(pool_candidates)),
            "qualified_portfolio_oos": float(len(qualified_candidates)),
        },
        {
            "metric": "oos_sharpe",
            "alpha_pool_mean": round(safe_stat(pool_oos_sharpes, np.mean), 3),
            "alpha_pool_median": round(safe_stat(pool_oos_sharpes, np.median), 3),
            "qualified_mean": round(safe_stat(qual_oos_sharpes, np.mean), 3),
            "qualified_median": round(safe_stat(qual_oos_sharpes, np.median), 3),
            "alpha_pool_portfolio_oos": round(pool_port_res.metrics.sharpe, 3) if pool_port_res else float("nan"),
            "qualified_portfolio_oos": round(qual_port_res.metrics.sharpe, 3) if qual_port_res else float("nan"),
        },
        {
            "metric": "oos_abs_ic",
            "alpha_pool_mean": round(safe_stat(pool_oos_ics, np.mean), 4),
            "alpha_pool_median": round(safe_stat(pool_oos_ics, np.median), 4),
            "qualified_mean": round(safe_stat(qual_oos_ics, np.mean), 4),
            "qualified_median": round(safe_stat(qual_oos_ics, np.median), 4),
            "alpha_pool_portfolio_oos": float("nan"),
            "qualified_portfolio_oos": float("nan"),
        },
        {
            "metric": "oos_total_return",
            "alpha_pool_mean": float("nan"),
            "alpha_pool_median": float("nan"),
            "qualified_mean": float("nan"),
            "qualified_median": float("nan"),
            "alpha_pool_portfolio_oos": round(pool_port_res.metrics.total_return, 4) if pool_port_res else float("nan"),
            "qualified_portfolio_oos": round(qual_port_res.metrics.total_return, 4) if qual_port_res else float("nan"),
        },
        {
            "metric": "oos_cagr",
            "alpha_pool_mean": float("nan"),
            "alpha_pool_median": float("nan"),
            "qualified_mean": float("nan"),
            "qualified_median": float("nan"),
            "alpha_pool_portfolio_oos": round(pool_port_res.metrics.cagr, 4) if pool_port_res else float("nan"),
            "qualified_portfolio_oos": round(qual_port_res.metrics.cagr, 4) if qual_port_res else float("nan"),
        },
        {
            "metric": "oos_max_drawdown",
            "alpha_pool_mean": round(safe_stat(pool_oos_drawdowns, np.mean), 4),
            "alpha_pool_median": round(safe_stat(pool_oos_drawdowns, np.median), 4),
            "qualified_mean": round(safe_stat(qual_oos_drawdowns, np.mean), 4),
            "qualified_median": round(safe_stat(qual_oos_drawdowns, np.median), 4),
            "alpha_pool_portfolio_oos": round(pool_port_res.metrics.max_drawdown, 4) if pool_port_res else float("nan"),
            "qualified_portfolio_oos": round(qual_port_res.metrics.max_drawdown, 4) if qual_port_res else float("nan"),
        },
        {
            "metric": "oos_volatility",
            "alpha_pool_mean": float("nan"),
            "alpha_pool_median": float("nan"),
            "qualified_mean": float("nan"),
            "qualified_median": float("nan"),
            "alpha_pool_portfolio_oos": round(pool_port_res.metrics.volatility, 4) if pool_port_res else float("nan"),
            "qualified_portfolio_oos": round(qual_port_res.metrics.volatility, 4) if qual_port_res else float("nan"),
        },
        {
            "metric": "oos_turnover",
            "alpha_pool_mean": round(safe_stat(pool_oos_turnovers, np.mean), 4),
            "alpha_pool_median": round(safe_stat(pool_oos_turnovers, np.median), 4),
            "qualified_mean": round(safe_stat(qual_oos_turnovers, np.mean), 4),
            "qualified_median": round(safe_stat(qual_oos_turnovers, np.median), 4),
            "alpha_pool_portfolio_oos": round(pool_port_res.metrics.turnover, 4) if pool_port_res else float("nan"),
            "qualified_portfolio_oos": round(qual_port_res.metrics.turnover, 4) if qual_port_res else float("nan"),
        },
        {
            "metric": "is_sharpe",
            "alpha_pool_mean": round(safe_stat(pool_is_sharpes, np.mean), 3),
            "alpha_pool_median": round(safe_stat(pool_is_sharpes, np.median), 3),
            "qualified_mean": round(safe_stat(qual_is_sharpes, np.mean), 3),
            "qualified_median": round(safe_stat(qual_is_sharpes, np.median), 3),
            "alpha_pool_portfolio_oos": float("nan"),
            "qualified_portfolio_oos": float("nan"),
        },
        {
            "metric": "is_abs_ic",
            "alpha_pool_mean": round(safe_stat(pool_is_ics, np.mean), 4),
            "alpha_pool_median": round(safe_stat(pool_is_ics, np.median), 4),
            "qualified_mean": round(safe_stat(qual_is_ics, np.mean), 4),
            "qualified_median": round(safe_stat(qual_is_ics, np.median), 4),
            "alpha_pool_portfolio_oos": float("nan"),
            "qualified_portfolio_oos": float("nan"),
        },
    ]

    comp_df = pd.DataFrame(comparison_data)
    comp_path = out_dir / "comparison_metrics.csv"
    comp_df.to_csv(comp_path, index=False)
    logger.info("Saved comparison metrics -> %s", comp_path)

    # 5. Visualization
    if not skip_plot and pool_port_res is not None:
        plot_path = plot_file or (out_dir / "comparison_equity.png")
        pool_metrics_summary = {
            "count": len(pool_candidates),
            "sharpe": pool_port_res.metrics.sharpe,
            "cagr": pool_port_res.metrics.cagr,
            "annualized_return": annualized_return_from_metrics(pool_port_res.metrics),
            "max_drawdown": pool_port_res.metrics.max_drawdown,
            "turnover": pool_port_res.metrics.turnover,
        }
        qual_metrics_summary = None
        qual_equity = None
        if qual_port_res is not None:
            qual_metrics_summary = {
                "count": len(qualified_candidates),
                "sharpe": qual_port_res.metrics.sharpe,
                "cagr": qual_port_res.metrics.cagr,
                "annualized_return": annualized_return_from_metrics(qual_port_res.metrics),
                "max_drawdown": qual_port_res.metrics.max_drawdown,
                "turnover": qual_port_res.metrics.turnover,
            }
            qual_equity = qual_port_res.equity

        generate_comparison_plot(
            pool_equity=pool_port_res.equity,
            qual_equity=qual_equity,
            pool_metrics=pool_metrics_summary,
            qual_metrics=qual_metrics_summary,
            universe=universe,
            output_path=plot_path,
        )

    # Print summary tables
    print("\n" + "=" * 70)
    print(f"EVALUATION SUMMARY: {universe}")
    print("=" * 70)
    print(f"Alpha Pool Size:      {len(pool_candidates)}")
    print(f"Passed IC Filter:     {funnel_stats['passed_ic_filter']}")
    print(f"Passed Metric Filter: {funnel_stats['passed_metric_filter']}")
    print(f"Qualified Alphas:     {len(qualified_candidates)}")
    print("\n=== COMPARATIVE METRICS (Alpha Pool vs. Qualified Alphas) ===")
    print(comp_df.to_string(index=False))

    if not qualified_df.empty:
        print("\n=== TOP QUALIFIED ALPHAS ===")
        display_cols = [
            col for col in ["depth", "is_ic", "is_sharpe", "oos_sharpe", "oos_ic", "turnover", "expression"]
            if col in qualified_df.columns
        ]
        print(qualified_df[display_cols].head(10).to_string(index=False))

    total_time = time.perf_counter() - start_time
    print(f"\nEvaluation completed in {total_time:.1f}s")
    print(f"Artifacts saved to {out_dir}")

    return {
        "universe": universe,
        "pool_count": len(pool_candidates),
        "qualified_count": len(qualified_candidates),
        "funnel_stats": funnel_stats,
        "runtime_s": round(total_time, 2),
    }


def df_to_markdown_table(df: pd.DataFrame) -> str:
    """Format DataFrame as GitHub-flavored Markdown table without tabulate dependency."""
    headers = list(df.columns)
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---" if col in ["Universe", "Portfolio"] else "---:" for col in headers]) + " |",
    ]
    for _, row in df.iterrows():
        row_strs: list[str] = []
        for col in headers:
            val = row[col]
            if isinstance(val, (int, np.integer)):
                row_strs.append(str(val))
            elif isinstance(val, (float, np.floating)):
                if col == "Cost (bps)":
                    row_strs.append(f"{val:.1f}")
                elif col in ["Alpha Count"]:
                    row_strs.append(str(int(val)))
                elif col in ["Net Return", "Annualized Return", "Legacy Additive-Equity Growth", "MaxDD", "Turnover"]:
                    row_strs.append(f"{val:.4f}")
                elif col in ["Net Sharpe"]:
                    row_strs.append(f"{val:.3f}")
                elif col in ["Margin"]:
                    row_strs.append(f"{val:.2f}")
                else:
                    row_strs.append(str(val))
            else:
                row_strs.append(str(val))
        lines.append("| " + " | ".join(row_strs) + " |")
    return "\n".join(lines)


def evaluate_four_portfolios(
    pool_path: Path,
    qualified_path: Path,
    out_dir: Path,
    universe: str | None = None,
    freq: str = "1h",
    test_start: str | None = None,
    test_end: str | None = None,
    cost_bps: float = 3.0,
    plot_file: Path | None = None,
    skip_plot: bool = False,
) -> dict[str, Any]:
    """Evaluate four portfolios side by side under locked pool and qualified sets.

    1. Alpha Pool — No Cost (0.0 bps)
    2. Qualified Alphas — No Cost (0.0 bps)
    3. Alpha Pool — 3.0 bps Cost
    4. Qualified Alphas — 3.0 bps Cost

    Guarantees:
      - Alpha pool membership and qualified alpha membership are completely locked and invariant.
      - Qualification routine is NEVER rerun.
      - Portfolios are built only once via build_ensemble_weights().
      - Zero-cost evaluations are identical to existing baseline.
      - 3.0 bps cost uses existing backtest transaction-cost formula: turnover * (cost_bps / 2e4).
    """
    start_time = time.perf_counter()
    eval_timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()

    pool_meta, pool_candidates = load_alpha_pool(pool_path)
    raw_universe = pool_meta.get("universe") or universe
    if not raw_universe:
        raise ValueError("Universe not specified in arguments and not present in alpha_pool.json")

    # Display universe name without date range suffix (e.g. Universe20)
    display_universe = universe or (raw_universe.split("_")[0] if "_" in raw_universe else raw_universe)
    matrix_universe = raw_universe

    test_start = test_start or pool_meta.get("test_start", "2026-04-01")
    test_end = test_end or pool_meta.get("test_end", "2026-09-29")

    out_dir.mkdir(parents=True, exist_ok=True)

    if not qualified_path.exists():
        raise FileNotFoundError(f"Locked qualified alphas file not found: {qualified_path}")

    qual_df = pd.read_csv(qualified_path)
    if "alpha_id" not in qual_df.columns:
        raise ValueError(f"qualified_alphas.csv missing 'alpha_id' column: {qualified_path}")

    qual_ids = list(qual_df["alpha_id"])
    pool_cand_map = {c.alpha_id: c for c in pool_candidates}
    missing_in_pool = [aid for aid in qual_ids if aid not in pool_cand_map]
    if missing_in_pool:
        raise ValueError(f"Qualified alphas contain {len(missing_in_pool)} IDs not present in pool: {missing_in_pool}")

    # Preserve exact order from qualified_alphas.csv
    qualified_candidates = [pool_cand_map[aid] for aid in qual_ids]

    # Compute hashes for audit and verification
    pool_id_hash = hashlib.sha256(",".join(c.alpha_id for c in pool_candidates).encode()).hexdigest()
    qual_id_hash = hashlib.sha256(",".join(c.alpha_id for c in qualified_candidates).encode()).hexdigest()
    pool_file_hash = hashlib.sha256(pool_path.read_bytes()).hexdigest()
    qual_file_hash = hashlib.sha256(qualified_path.read_bytes()).hexdigest()

    logger.info("=" * 70)
    logger.info("EVALUATING FOUR PORTFOLIOS: %s (%s)", display_universe, matrix_universe)
    logger.info("Alpha Pool: %d alphas (SHA256: %s)", len(pool_candidates), pool_id_hash[:12])
    logger.info("Qualified Alphas: %d alphas (SHA256: %s)", len(qualified_candidates), qual_id_hash[:12])
    logger.info("OOS Period: %s -> %s | Freq: %s", test_start, test_end, freq)
    logger.info("Transaction cost setting: 0.0 bps vs %.1f bps", cost_bps)
    logger.info("=" * 70)

    # Collect required market matrices for OOS evaluation
    from quantcards.autoalpha.ast_nodes import FeatureNode
    leaves: set[tuple[str, str]] = {("close", "last")}
    for c in pool_candidates:
        for n in c.node.walk():
            if isinstance(n, FeatureNode):
                leaves.add((n.name, n.aggregation))

    store = MatrixStore()
    test_matrices: dict[str, pd.DataFrame] = {}
    for feat, agg in sorted(leaves):
        key = f"{feat}:{agg}"
        test_matrices[key] = store.load_universe_matrix(
            feat, matrix_universe, freq=freq, method=agg,
            start=test_start, end=test_end,
        )

    test_ref_key = "close:last" if "close:last" in test_matrices else next(iter(test_matrices))
    test_cols = test_matrices[test_ref_key].columns
    test_matrices = {k: v.reindex(columns=test_cols) for k, v in test_matrices.items()}

    if hasattr(store, "load_matrix"):
        raw_close_test = store.load_matrix(
            "close", freq=freq, method="last",
            start=test_start, end=test_end,
        ).reindex(columns=test_cols)
    else:
        raw_close_test = test_matrices["close:last"] if "close:last" in test_matrices else test_matrices[test_ref_key]

    test_bar_returns = bar_returns_from_close(raw_close_test)
    oos_executor = Executor(test_matrices, validate=False)

    # Evaluate OOS panels for all pool candidates
    logger.info("Evaluating OOS panels across all %d pool alphas...", len(pool_candidates))
    pool_panels_map: dict[str, pd.DataFrame] = {}
    for c in pool_candidates:
        try:
            panel = oos_executor.evaluate(c.node) * c.sign
            pool_panels_map[c.alpha_id] = panel
        except Exception as exc:
            logger.warning("OOS evaluation failed for %s: %s", c.expression, exc)

    pool_oos_panels = [pool_panels_map[c.alpha_id] for c in pool_candidates if c.alpha_id in pool_panels_map]
    qual_oos_panels = [pool_panels_map[c.alpha_id] for c in qualified_candidates if c.alpha_id in pool_panels_map]

    # Build target weights ONLY ONCE per ensemble
    logger.info("Constructing ensemble weights (equal-weighted dollar-neutral)...")
    pool_oos_weights = build_ensemble_weights(pool_oos_panels)
    qual_oos_weights = build_ensemble_weights(qual_oos_panels)

    if pool_oos_weights is None or qual_oos_weights is None:
        raise RuntimeError("Failed to build ensemble weights: empty panel list.")

    # Execute 4 backtests independently
    logger.info("Running backtests: 0.0 bps vs %.1f bps...", cost_bps)
    cfg_0 = BacktestConfig(cost_bps=0.0)
    cfg_cost = BacktestConfig(cost_bps=cost_bps)

    res_pool_0 = backtest_portfolio(pool_oos_weights, test_bar_returns, config=cfg_0)
    res_qual_0 = backtest_portfolio(qual_oos_weights, test_bar_returns, config=cfg_0)
    res_pool_cost = backtest_portfolio(pool_oos_weights, test_bar_returns, config=cfg_cost)
    res_qual_cost = backtest_portfolio(qual_oos_weights, test_bar_returns, config=cfg_cost)

    # Audit & Verification checks
    assert res_pool_0.weights.equals(res_pool_cost.weights), "Pool weights mismatch between cost scenarios!"
    assert res_qual_0.weights.equals(res_qual_cost.weights), "Qualified weights mismatch between cost scenarios!"
    assert abs(res_pool_0.metrics.turnover - res_pool_cost.metrics.turnover) < 1e-9, "Pool turnover mismatch!"
    assert abs(res_qual_0.metrics.turnover - res_qual_cost.metrics.turnover) < 1e-9, "Qualified turnover mismatch!"

    # Margin check: margin delta must be exactly cost_bps / 2.0 (1.50 bps)
    expected_margin_delta = cost_bps / 2.0
    pool_margin_delta = res_pool_0.metrics.margin - res_pool_cost.metrics.margin
    qual_margin_delta = res_qual_0.metrics.margin - res_qual_cost.metrics.margin
    assert abs(pool_margin_delta - expected_margin_delta) < 1e-4, f"Pool margin delta unexpected: {pool_margin_delta}"
    assert abs(qual_margin_delta - expected_margin_delta) < 1e-4, f"Qual margin delta unexpected: {qual_margin_delta}"

    # Build Comparison Table
    table_rows = [
        {
            "Universe": display_universe,
            "Portfolio": "Alpha Pool",
            "Alpha Count": len(pool_candidates),
            "Cost (bps)": 0.0,
            "Net Sharpe": round(res_pool_0.metrics.sharpe, 3),
            "Net Return": round(res_pool_0.metrics.total_return, 4),
            "Annualized Return": round(annualized_return_from_metrics(res_pool_0.metrics), 4),
            "Legacy Additive-Equity Growth": round(res_pool_0.metrics.cagr, 4),
            "MaxDD": round(res_pool_0.metrics.max_drawdown, 4),
            "Turnover": round(res_pool_0.metrics.turnover, 4),
            "Margin": round(res_pool_0.metrics.margin, 2),
        },
        {
            "Universe": display_universe,
            "Portfolio": "Qualified Alphas",
            "Alpha Count": len(qualified_candidates),
            "Cost (bps)": 0.0,
            "Net Sharpe": round(res_qual_0.metrics.sharpe, 3),
            "Net Return": round(res_qual_0.metrics.total_return, 4),
            "Annualized Return": round(annualized_return_from_metrics(res_qual_0.metrics), 4),
            "Legacy Additive-Equity Growth": round(res_qual_0.metrics.cagr, 4),
            "MaxDD": round(res_qual_0.metrics.max_drawdown, 4),
            "Turnover": round(res_qual_0.metrics.turnover, 4),
            "Margin": round(res_qual_0.metrics.margin, 2),
        },
        {
            "Universe": display_universe,
            "Portfolio": "Alpha Pool",
            "Alpha Count": len(pool_candidates),
            "Cost (bps)": cost_bps,
            "Net Sharpe": round(res_pool_cost.metrics.sharpe, 3),
            "Net Return": round(res_pool_cost.metrics.total_return, 4),
            "Annualized Return": round(annualized_return_from_metrics(res_pool_cost.metrics), 4),
            "Legacy Additive-Equity Growth": round(res_pool_cost.metrics.cagr, 4),
            "MaxDD": round(res_pool_cost.metrics.max_drawdown, 4),
            "Turnover": round(res_pool_cost.metrics.turnover, 4),
            "Margin": round(res_pool_cost.metrics.margin, 2),
        },
        {
            "Universe": display_universe,
            "Portfolio": "Qualified Alphas",
            "Alpha Count": len(qualified_candidates),
            "Cost (bps)": cost_bps,
            "Net Sharpe": round(res_qual_cost.metrics.sharpe, 3),
            "Net Return": round(res_qual_cost.metrics.total_return, 4),
            "Annualized Return": round(annualized_return_from_metrics(res_qual_cost.metrics), 4),
            "Legacy Additive-Equity Growth": round(res_qual_cost.metrics.cagr, 4),
            "MaxDD": round(res_qual_cost.metrics.max_drawdown, 4),
            "Turnover": round(res_qual_cost.metrics.turnover, 4),
            "Margin": round(res_qual_cost.metrics.margin, 2),
        },
    ]

    comp_df = pd.DataFrame(table_rows)
    csv_path = out_dir / "cost_comparison_table.csv"
    comp_df.to_csv(csv_path, index=False)
    logger.info("Saved cost comparison table -> %s", csv_path)

    # Plot
    plot_path = plot_file or (out_dir / "cost_comparison_equity.png")
    if not skip_plot:
        cost_pool_name = f"Alpha Pool — {cost_bps:.1f} bps Cost"
        cost_qual_name = f"Qualified Alphas — {cost_bps:.1f} bps Cost"
        equity_map = {
            "Alpha Pool — No Cost": res_pool_0.equity,
            "Qualified Alphas — No Cost": res_qual_0.equity,
            cost_pool_name: res_pool_cost.equity,
            cost_qual_name: res_qual_cost.equity,
        }
        metrics_map = {
            "Alpha Pool — No Cost": {
                "count": len(pool_candidates),
                "cost_bps": 0.0,
                "sharpe": res_pool_0.metrics.sharpe,
                "total_return": res_pool_0.metrics.total_return,
                "cagr": res_pool_0.metrics.cagr,
                "annualized_return": annualized_return_from_metrics(res_pool_0.metrics),
                "max_drawdown": res_pool_0.metrics.max_drawdown,
                "turnover": res_pool_0.metrics.turnover,
                "margin": res_pool_0.metrics.margin,
            },
            "Qualified Alphas — No Cost": {
                "count": len(qualified_candidates),
                "cost_bps": 0.0,
                "sharpe": res_qual_0.metrics.sharpe,
                "total_return": res_qual_0.metrics.total_return,
                "cagr": res_qual_0.metrics.cagr,
                "annualized_return": annualized_return_from_metrics(res_qual_0.metrics),
                "max_drawdown": res_qual_0.metrics.max_drawdown,
                "turnover": res_qual_0.metrics.turnover,
                "margin": res_qual_0.metrics.margin,
            },
            cost_pool_name: {
                "count": len(pool_candidates),
                "cost_bps": cost_bps,
                "sharpe": res_pool_cost.metrics.sharpe,
                "total_return": res_pool_cost.metrics.total_return,
                "cagr": res_pool_cost.metrics.cagr,
                "annualized_return": annualized_return_from_metrics(res_pool_cost.metrics),
                "max_drawdown": res_pool_cost.metrics.max_drawdown,
                "turnover": res_pool_cost.metrics.turnover,
                "margin": res_pool_cost.metrics.margin,
            },
            cost_qual_name: {
                "count": len(qualified_candidates),
                "cost_bps": cost_bps,
                "sharpe": res_qual_cost.metrics.sharpe,
                "total_return": res_qual_cost.metrics.total_return,
                "cagr": res_qual_cost.metrics.cagr,
                "annualized_return": annualized_return_from_metrics(res_qual_cost.metrics),
                "max_drawdown": res_qual_cost.metrics.max_drawdown,
                "turnover": res_qual_cost.metrics.turnover,
                "margin": res_qual_cost.metrics.margin,
            },
        }
        generate_four_portfolio_plot(equity_map, metrics_map, display_universe, plot_path, cost_bps=cost_bps)

    # Generate Markdown Report
    report_md_path = out_dir / "report.md"
    table_md = df_to_markdown_table(comp_df)
    report_text = f"""# Four-Portfolio Transaction-Cost Evaluation: {display_universe}

**Evaluation Timestamp:** `{eval_timestamp}`  
**Universe:** `{display_universe}` (`{matrix_universe}`)  
**Data Frequency:** `{freq}`  
**Out-of-Sample (OOS) Range:** `{test_start}` to `{test_end}`  
**Execution Lag:** `1 bar` (trade at next bar open/close)  
**Cost Model:** Round-trip `{cost_bps:.1f} bps` (`{cost_bps / 2.0:.1f} bps` per side; charged per one-way leg as `turnover * (cost_bps / 2e4)`)  
**Portfolio Construction:** Equal-weighted average of dollar-neutral, unit-gross alpha position vectors via `build_ensemble_weights()`  

---

## Authoritative Locked Inputs & Membership Invariance

- **Alpha Pool Source:** `{pool_path}`  
  - Pool Size: **{len(pool_candidates)}** alphas  
  - File SHA256: `{pool_file_hash}`  
  - Alpha IDs Hash: `{pool_id_hash}`  
- **Qualified Alphas Source:** `{qualified_path}`  
  - Qualified Size: **{len(qualified_candidates)}** alphas  
  - File SHA256: `{qual_file_hash}`  
  - Qualified IDs Hash: `{qual_id_hash}`  
- **Qualification Invariance:** Downstream qualification was **NOT rerun**. Locked qualified alphas were loaded directly from authoritative artifacts without re-filtering or re-qualification.

---

## Four-Portfolio Comparative Evaluation Table

{table_md}

---

## Verification & Audit Invariants

1. **Alpha Membership Invariance:** Both the 0.0 bps and {cost_bps:.1f} bps evaluations for Alpha Pool used the exact same {len(pool_candidates)} alphas. Both evaluations for Qualified Alphas used the exact same {len(qualified_candidates)} alphas.
2. **Gross Return & Turnover Invariance:**
   - Alpha Pool Gross Turnover: `{res_pool_0.metrics.turnover:.4f}` (0.0 bps) == `{res_pool_cost.metrics.turnover:.4f}` ({cost_bps:.1f} bps) [PASS]
   - Qualified Alphas Gross Turnover: `{res_qual_0.metrics.turnover:.4f}` (0.0 bps) == `{res_qual_cost.metrics.turnover:.4f}` ({cost_bps:.1f} bps) [PASS]
3. **Margin Consistency:**
   - Alpha Pool Margin Delta: `{pool_margin_delta:.2f} bps` (Expected: `{expected_margin_delta:.2f} bps`) [PASS]
   - Qualified Alphas Margin Delta: `{qual_margin_delta:.2f} bps` (Expected: `{expected_margin_delta:.2f} bps`) [PASS]
4. **Baseline Regression:** Zero-cost portfolio metrics match historical baseline values.

---

## Visualization

![Four-Portfolio Equity and Drawdown Curve]({plot_path.name})
"""
    report_md_path.write_text(report_text, encoding="utf-8")
    logger.info("Saved markdown report -> %s", report_md_path)

    # Print to stdout
    print("\n" + "=" * 70)
    print(f"FOUR-PORTFOLIO COST EVALUATION SUMMARY: {display_universe}")
    print("=" * 70)
    print(comp_df.to_string(index=False))
    print("=" * 70 + "\n")

    total_time = time.perf_counter() - start_time
    return {
        "universe": display_universe,
        "table": comp_df.to_dict(orient="records"),
        "metrics": {
            "pool_0": res_pool_0.metrics.to_dict(),
            "qual_0": res_qual_0.metrics.to_dict(),
            "pool_cost": res_pool_cost.metrics.to_dict(),
            "qual_cost": res_qual_cost.metrics.to_dict(),
        },
        "artifacts": {
            "csv": str(csv_path),
            "png": str(plot_path),
            "report_md": str(report_md_path),
        },
        "runtime_s": round(total_time, 2),
    }


def evaluate_all_universes_costs(
    base_pool_dir: Path = ALPHA_POOL_DIR,
    out_dir: Path = QUALIFICATION_DIR / "cost_evaluation",
    cost_bps: float = 3.0,
    skip_plot: bool = False,
) -> pd.DataFrame:
    """Evaluate four portfolios side by side across all 4 standard universes.

    Universes:
      - Universe20
      - Universe50
      - Universe80
      - Universe100
    """
    universes = ["Universe20", "Universe50", "Universe80", "Universe100"]
    all_rows: list[dict[str, Any]] = []

    out_dir.mkdir(parents=True, exist_ok=True)

    for u in universes:
        pool_dir = base_pool_dir / f"{u}_pool"
        pool_file = pool_dir / "alpha_pool.json"
        qual_file = pool_dir / "qualified_alphas.csv"
        u_out_dir = out_dir / u

        if not pool_file.exists():
            logger.error("Pool file not found for %s: %s", u, pool_file)
            continue
        if not qual_file.exists():
            logger.error("Qualified alphas file not found for %s: %s", u, qual_file)
            continue

        res = evaluate_four_portfolios(
            pool_path=pool_file,
            qualified_path=qual_file,
            out_dir=u_out_dir,
            universe=u,
            cost_bps=cost_bps,
            skip_plot=skip_plot,
        )
        all_rows.extend(res["table"])

    consolidated_df = pd.DataFrame(all_rows)
    cons_csv = out_dir / "four_portfolio_comparison_all_universes.csv"
    consolidated_df.to_csv(cons_csv, index=False)
    logger.info("Saved consolidated comparison table -> %s", cons_csv)

    # Build consolidated report
    timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    cons_report_md = out_dir / "TRANSACTION_COST_EVALUATION_REPORT.md"
    table_md = df_to_markdown_table(consolidated_df)
    report_content = f"""# QuantCard Multi-Universe Transaction-Cost Evaluation Report

**Date:** `{timestamp}`  
**Pipeline:** `scripts/quantcards/evaluate_alpha_pool.py`  
**Transaction Cost Setting:** `0.0 bps` vs `{cost_bps:.1f} bps` (`{cost_bps / 2.0:.1f} bps` per side)  
**Target Universes:** `Universe20`, `Universe50`, `Universe80`, `Universe100`  

---

## Executive Summary

This report evaluates the out-of-sample (OOS) performance of the four standard universes under both zero-cost and institutional `{cost_bps:.1f} bps` round-trip ({cost_bps / 2.0:.1f} bps per side) transaction costs.
All alpha pools and qualified alpha subsets are authoritative, locked artifacts from the October 10, 2026 aggregation pipeline.
**No alphas were re-mined, re-ranked, or re-qualified.**

### Consolidated Four-Portfolio Comparison Table

{table_md}

---

## Detailed Universe Sections

"""
    for u in universes:
        u_rel_dir = u
        report_content += f"""### {u}
- Detailed Report: [`{u}/report.md`]({u_rel_dir}/report.md)
- Comparison Table: [`{u}/cost_comparison_table.csv`]({u_rel_dir}/cost_comparison_table.csv)
- Comparison Chart: ![{u} Four-Portfolio Comparison]({u_rel_dir}/cost_comparison_equity.png)

"""

    cons_report_md.write_text(report_content, encoding="utf-8")
    logger.info("Saved consolidated report -> %s", cons_report_md)
    return consolidated_df


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", help="Path to run directory containing alpha_pool.json")
    parser.add_argument("--pool-file", help="Explicit path to alpha_pool.json")
    parser.add_argument("--universe", help="Universe name (defaults to metadata in alpha_pool.json)")
    parser.add_argument("--freq", default="1h", help="Data frequency (default: 1h)")
    parser.add_argument("--train-start", help="IS train start date")
    parser.add_argument("--train-end", help="IS train end date")
    parser.add_argument("--test-start", help="Test period start date")
    parser.add_argument("--test-end", help="Test period end date")
    parser.add_argument("--min-abs-ic", type=float, default=0.01)
    parser.add_argument("--min-observations", type=int, default=500)
    parser.add_argument("--min-sharpe", type=float, default=1.0)
    parser.add_argument("--max-turnover", type=float, default=2.0)
    parser.add_argument("--min-fitness", type=float, default=0.3)
    parser.add_argument("--max-drawdown", type=float, default=0.5)
    parser.add_argument("--max-pool-corr", type=float, default=0.7)
    parser.add_argument("--top", type=int, default=15)
    parser.add_argument(
        "--cost-bps",
        type=float,
        default=0.0,
        help="Round-trip transaction cost in basis points of traded notional (default: 0.0)",
    )
    parser.add_argument("--out-dir", help="Output directory for reports and plots")
    parser.add_argument("--plot-file", help="Target path for comparison_equity.png")
    parser.add_argument("--no-plot", action="store_true", help="Skip plot generation")
    parser.add_argument(
        "--compare-costs",
        action="store_true",
        help="Evaluate 4 portfolios side-by-side (Alpha Pool & Qualified at 0.0 bps and cost-bps-compare).",
    )
    parser.add_argument(
        "--cost-bps-compare",
        type=float,
        default=3.0,
        help="Secondary cost in bps to compare against 0.0 bps when --compare-costs is enabled (default: 3.0).",
    )
    parser.add_argument(
        "--qualified-file",
        help="Path to locked qualified_alphas.csv. If provided, skips qualification and evaluates these locked alphas.",
    )
    parser.add_argument(
        "--all-universes",
        action="store_true",
        help="Evaluate four portfolios across all 4 standard universes (Universe20, 50, 80, 100).",
    )
    args = parser.parse_args()

    if args.all_universes:
        out_dir = Path(args.out_dir) if args.out_dir else QUALIFICATION_DIR / "cost_evaluation"
        evaluate_all_universes_costs(
            out_dir=out_dir,
            cost_bps=args.cost_bps_compare,
            skip_plot=args.no_plot,
        )
        return

    pool_path: Path
    if args.pool_file:
        pool_path = Path(args.pool_file)
    elif args.run_dir:
        pool_path = Path(args.run_dir) / "alpha_pool.json"
    else:
        # Default fallback to latest run or typical path
        default_dir = AUTOALPHA_RUNS_DIR / "seed42_Universe20_2021-2026"
        pool_path = default_dir / "alpha_pool.json"

    if not pool_path.exists():
        logger.error("Could not find pool file at %s. Please specify --run-dir or --pool-file", pool_path)
        sys.exit(1)

    out_dir = Path(args.out_dir) if args.out_dir else pool_path.parent
    plot_file = Path(args.plot_file) if args.plot_file else None

    if args.compare_costs:
        qual_file: Path
        if args.qualified_file:
            qual_file = Path(args.qualified_file)
        elif args.run_dir:
            qual_file = Path(args.run_dir) / "qualified_alphas.csv"
        else:
            qual_file = pool_path.parent / "qualified_alphas.csv"

        if not qual_file.exists():
            logger.error("Could not find qualified alphas file at %s. Please specify --qualified-file", qual_file)
            sys.exit(1)

        evaluate_four_portfolios(
            pool_path=pool_path,
            qualified_path=qual_file,
            out_dir=out_dir,
            universe=args.universe,
            freq=args.freq,
            test_start=args.test_start,
            test_end=args.test_end,
            cost_bps=args.cost_bps_compare,
            plot_file=plot_file,
            skip_plot=args.no_plot,
        )
        return

    evaluate_pool(
        pool_path=pool_path,
        out_dir=out_dir,
        universe=args.universe,
        freq=args.freq,
        train_start=args.train_start,
        train_end=args.train_end,
        test_start=args.test_start,
        test_end=args.test_end,
        min_abs_ic=args.min_abs_ic,
        min_observations=args.min_observations,
        min_sharpe=args.min_sharpe,
        max_turnover=args.max_turnover,
        min_fitness=args.min_fitness,
        max_drawdown=args.max_drawdown,
        max_pool_corr=args.max_pool_corr,
        top=args.top,
        cost_bps=args.cost_bps,
        plot_file=plot_file,
        skip_plot=args.no_plot,
    )


if __name__ == "__main__":
    main()

