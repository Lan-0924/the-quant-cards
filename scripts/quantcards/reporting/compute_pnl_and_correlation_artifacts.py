"""Compute In-Sample & Out-of-Sample portfolio returns and alpha correlation diagnostics for Universe20."""

import json
import logging
from pathlib import Path
import sys
import time

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from shared.paths import ALPHA_POOL_DIR, QUANTCARDS_REPORTS_DIR  # noqa: E402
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
from shared.data import MatrixStore
from quantcards.autoalpha import Executor, FeatureNode
from quantcards.backtest import (
    BacktestConfig,
    bar_returns_from_close,
    backtest_portfolio,
    to_positions,
)
from quantcards.allocation import MVOConfig, build_mvo_ensemble_weights
from quantcards.backtest.engine import _pnl_from_weights
from scripts.quantcards.evaluate_alpha_pool import build_ensemble_weights, load_alpha_pool

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("pnl_correlation_builder")

FIGURES_DIR = QUANTCARDS_REPORTS_DIR / "alpha_combination" / "figures_pnl_corr"
TABLES_DIR = QUANTCARDS_REPORTS_DIR / "alpha_combination" / "tables_pnl_corr"
FIGURES_DIR.mkdir(parents=True, exist_ok=True)
TABLES_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.size": 10,
    "axes.labelsize": 11,
    "axes.titlesize": 12,
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
    "legend.fontsize": 9,
    "figure.titlesize": 13,
    "lines.linewidth": 1.6,
    "grid.alpha": 0.5,
    "grid.linestyle": ":",
})

def main():
    t_start = time.time()
    logger.info("Starting PnL and Alpha Correlation artifacts calculation...")

    universe = "Universe20"
    matrix_universe = "Universe20_2021-2026"
    is_start = "2022-01-01"
    is_eval_start = "2022-01-31 00:00:00"  # After 720h warmup
    is_end = "2026-03-31 23:00:00"
    oos_start = "2026-04-01 00:00:00"
    oos_end = "2026-09-29 00:00:00"
    warmup_start = "2026-03-01 00:00:00"

    # Transaction cost conventions:
    # Intended reference: 3.0 bps per side = 6.0 bps round-trip (cost = turnover * (3.0 / 1e4) = turnover * 0.00030)
    # Earlier experiment: 1.5 bps per side = 3.0 bps round-trip (cost = turnover * (3.0 / 2e4) = turnover * 0.00015)
    cost_per_side_ref = 3.0  # 3.0 bps per side
    cost_roundtrip_ref = 6.0

    # 1. Load Pool & Qualified Alphas
    pool_file = ALPHA_POOL_DIR / "Universe20_pool" / "alpha_pool.json"
    qual_file = ALPHA_POOL_DIR / "Universe20_pool" / "qualified_alphas.csv"
    meta, pool_candidates = load_alpha_pool(pool_file)
    qual_df = pd.read_csv(qual_file)
    qual_ids = list(qual_df["alpha_id"])
    cand_map = {c.alpha_id: c for c in pool_candidates}
    qual_candidates = [cand_map[aid] for aid in qual_ids]
    pool_ids = [c.alpha_id for c in pool_candidates]

    logger.info("Loaded %d pool candidates and %d qualified candidates", len(pool_candidates), len(qual_candidates))

    # 2. Identify required feature leaves
    leaves = {("close", "last")}
    for c in pool_candidates:
        for n in c.node.walk():
            if isinstance(n, FeatureNode):
                leaves.add((n.name, n.aggregation))
    logger.info("Total unique feature leaves: %d", len(leaves))

    store = MatrixStore()
    
    # Load IS Matrices
    logger.info("Loading In-Sample feature matrices (%s to %s)...", is_start, is_end)
    is_matrices = {}
    for feat, agg in sorted(leaves):
        is_matrices[f"{feat}:{agg}"] = store.load_universe_matrix(
            feat, matrix_universe, freq="1h", method=agg, start=is_start, end=is_end
        )
    ref_key = "close:last"
    test_cols = is_matrices[ref_key].columns
    is_matrices = {k: v.reindex(columns=test_cols) for k, v in is_matrices.items()}

    raw_close_is = store.load_matrix("close", freq="1h", method="last", start=is_start, end=is_end).reindex(columns=test_cols)
    bar_returns_is = bar_returns_from_close(raw_close_is)

    # Load OOS Matrices + Warmup
    logger.info("Loading Out-of-Sample feature matrices (%s to %s)...", warmup_start, oos_end)
    oos_matrices = {}
    warmup_matrices = {}
    for feat, agg in sorted(leaves):
        warmup_matrices[f"{feat}:{agg}"] = store.load_universe_matrix(
            feat, matrix_universe, freq="1h", method=agg, start=warmup_start, end=oos_start
        )
        oos_matrices[f"{feat}:{agg}"] = store.load_universe_matrix(
            feat, matrix_universe, freq="1h", method=agg, start=oos_start, end=oos_end
        )
    oos_matrices = {k: v.reindex(columns=test_cols) for k, v in oos_matrices.items()}
    warmup_matrices = {k: v.reindex(columns=test_cols) for k, v in warmup_matrices.items()}

    raw_close_oos = store.load_matrix("close", freq="1h", method="last", start=oos_start, end=oos_end).reindex(columns=test_cols)
    raw_close_warmup = store.load_matrix("close", freq="1h", method="last", start=warmup_start, end=oos_start).reindex(columns=test_cols)
    bar_returns_oos = bar_returns_from_close(raw_close_oos)
    raw_close_full_oos = pd.concat([raw_close_warmup.iloc[:-1], raw_close_oos])
    full_bar_returns_oos = bar_returns_from_close(raw_close_full_oos)

    # 3. Evaluate Alpha Panels
    logger.info("Evaluating alpha panels on IS...")
    is_executor = Executor(is_matrices, validate=False)
    pool_is_panels = [is_executor.evaluate(c.node) * c.sign for c in pool_candidates]
    qual_is_panels = [is_executor.evaluate(c.node) * c.sign for c in qual_candidates]

    logger.info("Evaluating alpha panels on OOS and Warmup...")
    oos_executor = Executor(oos_matrices, validate=False)
    warmup_executor = Executor(warmup_matrices, validate=False)
    
    pool_oos_panels = [oos_executor.evaluate(c.node) * c.sign for c in pool_candidates]
    pool_full_oos_panels = [
        pd.concat([(warmup_executor.evaluate(c.node) * c.sign).iloc[:-1], oos_p])
        for c, oos_p in zip(pool_candidates, pool_oos_panels)
    ]

    qual_oos_panels = [oos_executor.evaluate(c.node) * c.sign for c in qual_candidates]
    qual_full_oos_panels = [
        pd.concat([(warmup_executor.evaluate(c.node) * c.sign).iloc[:-1], oos_p])
        for c, oos_p in zip(qual_candidates, qual_oos_panels)
    ]

    # 4. Compute Component Alpha Returns for Correlation Analysis
    logger.info("Computing component-alpha historical returns on IS and OOS...")
    alpha_rets_is_pool = {}
    alpha_rets_is_qual = {}
    for c, p in zip(pool_candidates, pool_is_panels):
        pos = to_positions(p)
        pnl, _ = _pnl_from_weights(pos, bar_returns_is, BacktestConfig(cost_bps=0.0))
        alpha_rets_is_pool[c.alpha_id] = pnl.fillna(0.0)
    for c, p in zip(qual_candidates, qual_is_panels):
        pos = to_positions(p)
        pnl, _ = _pnl_from_weights(pos, bar_returns_is, BacktestConfig(cost_bps=0.0))
        alpha_rets_is_qual[c.alpha_id] = pnl.fillna(0.0)

    alpha_rets_oos_pool = {}
    alpha_rets_oos_qual = {}
    for c, p in zip(pool_candidates, pool_oos_panels):
        pos = to_positions(p)
        pnl, _ = _pnl_from_weights(pos, bar_returns_oos, BacktestConfig(cost_bps=0.0))
        alpha_rets_oos_pool[c.alpha_id] = pnl.fillna(0.0)
    for c, p in zip(qual_candidates, qual_oos_panels):
        pos = to_positions(p)
        pnl, _ = _pnl_from_weights(pos, bar_returns_oos, BacktestConfig(cost_bps=0.0))
        alpha_rets_oos_qual[c.alpha_id] = pnl.fillna(0.0)

    df_rets_is_pool = pd.DataFrame(alpha_rets_is_pool)
    df_rets_is_qual = pd.DataFrame(alpha_rets_is_qual)
    df_rets_oos_pool = pd.DataFrame(alpha_rets_oos_pool)
    df_rets_oos_qual = pd.DataFrame(alpha_rets_oos_qual)

    # Save component alpha returns
    df_rets_is_qual.to_csv(TABLES_DIR / "component_alpha_returns_is_qual.csv")
    df_rets_oos_qual.to_csv(TABLES_DIR / "component_alpha_returns_oos_qual.csv")
    logger.info("Component alpha returns saved")

    # 5. Build IS Portfolios (EW and Walk-Forward MVO)
    logger.info("Building In-Sample Equal Weight Portfolios...")
    pool_is_ew_weights = build_ensemble_weights(pool_is_panels)
    qual_is_ew_weights = build_ensemble_weights(qual_is_panels)

    # Filter IS to eval window (after first 720h warmup)
    eval_is_idx = pool_is_ew_weights.loc[is_eval_start:].index
    pool_is_ew_weights = pool_is_ew_weights.loc[eval_is_idx]
    qual_is_ew_weights = qual_is_ew_weights.loc[eval_is_idx]
    bar_returns_is_eval = bar_returns_is.loc[eval_is_idx]

    logger.info("Building In-Sample Walk-Forward MVO Portfolios (720h lookback, weekly rebalance)...")
    mvo_cfg = MVOConfig(lookback_hours=720, rebalance_hours=168, max_weight=0.25)
    
    pool_is_mvo_weights, pool_is_alpha_w, diag_is_pool = build_mvo_ensemble_weights(
        panels=pool_is_panels,
        alpha_ids=pool_ids,
        bar_returns=bar_returns_is,
        config=mvo_cfg,
        eval_start=is_eval_start,
        eval_end=is_end,
    )

    qual_is_mvo_weights, qual_is_alpha_w, diag_is_qual = build_mvo_ensemble_weights(
        panels=qual_is_panels,
        alpha_ids=qual_ids,
        bar_returns=bar_returns_is,
        config=mvo_cfg,
        eval_start=is_eval_start,
        eval_end=is_end,
    )

    # 6. Build OOS Portfolios
    logger.info("Building Out-of-Sample Portfolios (EW & MVO)...")
    pool_oos_ew_weights = build_ensemble_weights(pool_oos_panels)
    qual_oos_ew_weights = build_ensemble_weights(qual_oos_panels)

    pool_oos_mvo_weights, pool_oos_alpha_w, diag_oos_pool = build_mvo_ensemble_weights(
        panels=pool_full_oos_panels,
        alpha_ids=pool_ids,
        bar_returns=full_bar_returns_oos,
        config=mvo_cfg,
        eval_start=oos_start,
        eval_end=oos_end,
    )

    qual_oos_mvo_weights, qual_oos_alpha_w, diag_oos_qual = build_mvo_ensemble_weights(
        panels=qual_full_oos_panels,
        alpha_ids=qual_ids,
        bar_returns=full_bar_returns_oos,
        config=mvo_cfg,
        eval_start=oos_start,
        eval_end=oos_end,
    )

    # 7. Run Backtests: Gross (0.0 bps) and Net (3.0 bps per side = 6.0 bps round-trip)
    # Also compute 1.5 bps per side = 3.0 bps round-trip for comparison
    logger.info("Executing In-Sample and Out-of-Sample Portfolio Backtests...")

    # IS Backtests (3.0 bps per side: cost_bps=6.0 in BacktestConfig)
    cfg_gross = BacktestConfig(cost_bps=0.0)
    cfg_net_ref = BacktestConfig(cost_bps=6.0)  # 3.0 bps per side (6.0 bps round trip)
    cfg_net_3bps = BacktestConfig(cost_bps=3.0) # 1.5 bps per side (3.0 bps round trip)

    # IS Runs
    res_is_pool_ew_g = backtest_portfolio(pool_is_ew_weights, bar_returns_is_eval, config=cfg_gross)
    res_is_pool_ew_n = backtest_portfolio(pool_is_ew_weights, bar_returns_is_eval, config=cfg_net_ref)
    res_is_pool_mvo_g = backtest_portfolio(pool_is_mvo_weights, bar_returns_is_eval, config=cfg_gross)
    res_is_pool_mvo_n = backtest_portfolio(pool_is_mvo_weights, bar_returns_is_eval, config=cfg_net_ref)

    res_is_qual_ew_g = backtest_portfolio(qual_is_ew_weights, bar_returns_is_eval, config=cfg_gross)
    res_is_qual_ew_n = backtest_portfolio(qual_is_ew_weights, bar_returns_is_eval, config=cfg_net_ref)
    res_is_qual_mvo_g = backtest_portfolio(qual_is_mvo_weights, bar_returns_is_eval, config=cfg_gross)
    res_is_qual_mvo_n = backtest_portfolio(qual_is_mvo_weights, bar_returns_is_eval, config=cfg_net_ref)

    # OOS Runs
    res_oos_pool_ew_g = backtest_portfolio(pool_oos_ew_weights, bar_returns_oos, config=cfg_gross)
    res_oos_pool_ew_n = backtest_portfolio(pool_oos_ew_weights, bar_returns_oos, config=cfg_net_ref)
    res_oos_pool_mvo_g = backtest_portfolio(pool_oos_mvo_weights, bar_returns_oos, config=cfg_gross)
    res_oos_pool_mvo_n = backtest_portfolio(pool_oos_mvo_weights, bar_returns_oos, config=cfg_net_ref)

    res_oos_qual_ew_g = backtest_portfolio(qual_oos_ew_weights, bar_returns_oos, config=cfg_gross)
    res_oos_qual_ew_n = backtest_portfolio(qual_oos_ew_weights, bar_returns_oos, config=cfg_net_ref)
    res_oos_qual_mvo_g = backtest_portfolio(qual_oos_mvo_weights, bar_returns_oos, config=cfg_gross)
    res_oos_qual_mvo_n = backtest_portfolio(qual_oos_mvo_weights, bar_returns_oos, config=cfg_net_ref)

    # 8. Save Portfolio Return Series
    pnl_df_is = pd.DataFrame({
        "Pool — EW Gross": res_is_pool_ew_g.returns,
        "Pool — EW Net (3.0 bps/side)": res_is_pool_ew_n.returns,
        "Pool — MVO Gross": res_is_pool_mvo_g.returns,
        "Pool — MVO Net (3.0 bps/side)": res_is_pool_mvo_n.returns,
        "Qual — EW Gross": res_is_qual_ew_g.returns,
        "Qual — EW Net (3.0 bps/side)": res_is_qual_ew_n.returns,
        "Qual — MVO Gross": res_is_qual_mvo_g.returns,
        "Qual — MVO Net (3.0 bps/side)": res_is_qual_mvo_n.returns,
    })
    pnl_df_is.to_csv(TABLES_DIR / "is_portfolio_returns.csv")

    pnl_df_oos = pd.DataFrame({
        "Pool — EW Gross": res_oos_pool_ew_g.returns,
        "Pool — EW Net (3.0 bps/side)": res_oos_pool_ew_n.returns,
        "Pool — MVO Gross": res_oos_pool_mvo_g.returns,
        "Pool — MVO Net (3.0 bps/side)": res_oos_pool_mvo_n.returns,
        "Qual — EW Gross": res_oos_qual_ew_g.returns,
        "Qual — EW Net (3.0 bps/side)": res_oos_qual_ew_n.returns,
        "Qual — MVO Gross": res_oos_qual_mvo_g.returns,
        "Qual — MVO Net (3.0 bps/side)": res_oos_qual_mvo_n.returns,
    })
    pnl_df_oos.to_csv(TABLES_DIR / "oos_portfolio_returns.csv")
    logger.info("Saved IS and OOS portfolio return files")

    # Helper function for metrics
    def summarize_run(name, aset, period, res, count, cost_label):
        m = res.metrics
        c_cost = (
            cumulative_cost(turnover_from_weights(res.weights, res.returns.index), 6.0, res.returns)
            if "Net" in name else 0.0
        )  # "Net" runs use cfg_net_ref = BacktestConfig(cost_bps=6.0)
        return {
            "Period": period,
            "Alpha Set": aset,
            "Strategy": name,
            "Cost Regime": cost_label,
            "Alpha Count": count,
            "Sharpe": round(m.sharpe, 3),
            "Total PnL (units)": round(m.total_return, 4),
            "Annualized Return": round(annualized_return_from_metrics(m), 4),
            "Legacy Additive-Equity Growth": round(m.cagr, 4),
            "Annual Vol": round(m.volatility, 4),
            "MaxDD": round(m.max_drawdown, 4),
            "Hourly Turnover": round(m.turnover, 4),
            "Daily Turnover": round(m.turnover * 24.0, 2),
            "Cumulative Cost": round(c_cost, 4),
            "Margin (bps)": round(m.margin, 2),
            "Calmar": round(calmar_from_metrics(m), 2),
        }

    # Assemble Table 2 (IS Performance)
    is_rows = [
        summarize_run("Equal Weight Gross", "Full Alpha Pool", "In-Sample", res_is_pool_ew_g, 87, "0.0 bps"),
        summarize_run("Equal Weight Net", "Full Alpha Pool", "In-Sample", res_is_pool_ew_n, 87, "3.0 bps/side (6.0 bps RT)"),
        summarize_run("MVO Gross", "Full Alpha Pool", "In-Sample", res_is_pool_mvo_g, 87, "0.0 bps"),
        summarize_run("MVO Net", "Full Alpha Pool", "In-Sample", res_is_pool_mvo_n, 87, "3.0 bps/side (6.0 bps RT)"),
        summarize_run("Equal Weight Gross", "Qualified Subset", "In-Sample", res_is_qual_ew_g, 15, "0.0 bps"),
        summarize_run("Equal Weight Net", "Qualified Subset", "In-Sample", res_is_qual_ew_n, 15, "3.0 bps/side (6.0 bps RT)"),
        summarize_run("MVO Gross", "Qualified Subset", "In-Sample", res_is_qual_mvo_g, 15, "0.0 bps"),
        summarize_run("MVO Net", "Qualified Subset", "In-Sample", res_is_qual_mvo_n, 15, "3.0 bps/side (6.0 bps RT)"),
    ]
    df_table_2 = pd.DataFrame(is_rows)
    df_table_2.to_csv(TABLES_DIR / "table_2_is_performance.csv", index=False)

    # Assemble Table 3 (OOS Performance)
    oos_rows = [
        summarize_run("Equal Weight Gross", "Full Alpha Pool", "Out-of-Sample", res_oos_pool_ew_g, 87, "0.0 bps"),
        summarize_run("Equal Weight Net", "Full Alpha Pool", "Out-of-Sample", res_oos_pool_ew_n, 87, "3.0 bps/side (6.0 bps RT)"),
        summarize_run("MVO Gross", "Full Alpha Pool", "Out-of-Sample", res_oos_pool_mvo_g, 87, "0.0 bps"),
        summarize_run("MVO Net", "Full Alpha Pool", "Out-of-Sample", res_oos_pool_mvo_n, 87, "3.0 bps/side (6.0 bps RT)"),
        summarize_run("Equal Weight Gross", "Qualified Subset", "Out-of-Sample", res_oos_qual_ew_g, 15, "0.0 bps"),
        summarize_run("Equal Weight Net", "Qualified Subset", "Out-of-Sample", res_oos_qual_ew_n, 15, "3.0 bps/side (6.0 bps RT)"),
        summarize_run("MVO Gross", "Qualified Subset", "Out-of-Sample", res_oos_qual_mvo_g, 15, "0.0 bps"),
        summarize_run("MVO Net", "Qualified Subset", "Out-of-Sample", res_oos_qual_mvo_n, 15, "3.0 bps/side (6.0 bps RT)"),
    ]
    df_table_3 = pd.DataFrame(oos_rows)
    df_table_3.to_csv(TABLES_DIR / "table_3_oos_performance.csv", index=False)

    # Assemble Table 1 (Experiment & Integrity)
    table_1_rows = [
        {"Item": "Universe", "Specification": "Universe20 (Top 20 Liquid Cryptocurrencies)"},
        {"Item": "Component Alphas Evaluated", "Specification": "Full Alpha Pool (N=87) & Qualified Alpha Subset (N=15)"},
        {"Item": "In-Sample (IS) Date Range", "Specification": "2022-01-01 to 2026-03-31 (37,201 total bars; 36,481 evaluated bars post-warmup)"},
        {"Item": "Out-of-Sample (OOS) Date Range", "Specification": "2026-04-01 00:00:00 to 2026-09-29 00:00:00 (4,345 evaluated bars)"},
        {"Item": "MVO Trailing Lookback", "Specification": "720 hours (30 calendar days), strictly preceding formation bar T_k"},
        {"Item": "MVO Rebalance Interval", "Specification": "168 hours (weekly); 217 rebalances in IS, 26 rebalances in OOS"},
        {"Item": "Transaction Cost Model", "Specification": "3.0 bps per side (6.0 bps round trip); charged on traded notional leg"},
        {"Item": "Hourly Turnover Definition", "Specification": "sum(|w[t] - w[t-1]|) across symbols; unit gross exposure 1.0"},
        {"Item": "Daily Turnover Definition", "Specification": "Hourly turnover * 24.0 (trading intensity in capital units traded per day)"},
        {"Item": "Return Accumulation Convention", "Specification": "Additive cumulative PnL: sum(R_t) matching dollar-neutral uncompounded book"},
        {"Item": "Annualization Convention", "Specification": "8,760 hours/year (24 * 365, crypto 24/7 continuous)"},
        {"Item": "Correlation Estimator", "Specification": "Pearson correlation on individual alpha portfolio return series (w_i * R_market)"},
    ]
    pd.DataFrame(table_1_rows).to_csv(TABLES_DIR / "table_1_integrity.csv", index=False)

    # Assemble Table 4 (Transaction Cost Impact)
    cost_impact_rows = []
    for p_name, g_r, n_r, aset in [
        ("IS Full Pool EW", res_is_pool_ew_g, res_is_pool_ew_n, "Full Pool"),
        ("IS Full Pool MVO", res_is_pool_mvo_g, res_is_pool_mvo_n, "Full Pool"),
        ("IS Qual Subset EW", res_is_qual_ew_g, res_is_qual_ew_n, "Qualified"),
        ("IS Qual Subset MVO", res_is_qual_mvo_g, res_is_qual_mvo_n, "Qualified"),
        ("OOS Full Pool EW", res_oos_pool_ew_g, res_oos_pool_ew_n, "Full Pool"),
        ("OOS Full Pool MVO", res_oos_pool_mvo_g, res_oos_pool_mvo_n, "Full Pool"),
        ("OOS Qual Subset EW", res_oos_qual_ew_g, res_oos_qual_ew_n, "Qualified"),
        ("OOS Qual Subset MVO", res_oos_qual_mvo_g, res_oos_qual_mvo_n, "Qualified"),
    ]:
        cost_impact_rows.append({
            "Configuration": p_name,
            "Alpha Set": aset,
            "Gross Sharpe": round(g_r.metrics.sharpe, 3),
            "Net Sharpe": round(n_r.metrics.sharpe, 3),
            "Sharpe Drag": round(g_r.metrics.sharpe - n_r.metrics.sharpe, 3),
            "Gross Return": round(g_r.metrics.total_return, 4),
            "Net Return": round(n_r.metrics.total_return, 4),
            "Return Drag": round(g_r.metrics.total_return - n_r.metrics.total_return, 4),
            "Daily Turnover": round(n_r.metrics.turnover * 24.0, 2),
            "Gross Margin (bps)": round(g_r.metrics.margin, 2),
            "Net Margin (bps)": round(n_r.metrics.margin, 2),
            "Margin Delta (bps)": round(g_r.metrics.margin - n_r.metrics.margin, 2),
        })
    pd.DataFrame(cost_impact_rows).to_csv(TABLES_DIR / "table_4_transaction_cost_impact.csv", index=False)

    # 9. Correlation Analysis (Matrices & Distributions)
    logger.info("Computing Pairwise Correlation Matrices and Distributions...")
    corr_is_pool = df_rets_is_pool.corr()
    corr_is_qual = df_rets_is_qual.corr()
    corr_oos_pool = df_rets_oos_pool.corr()
    corr_oos_qual = df_rets_oos_qual.corr()

    def get_pairwise_corrs(corr_df):
        mat = corr_df.values
        idx = np.triu_indices_from(mat, k=1)
        pairs = []
        cols = corr_df.columns
        for r, c in zip(idx[0], idx[1]):
            pairs.append((cols[r], cols[c], mat[r, c]))
        return pairs

    pairs_is_pool = get_pairwise_corrs(corr_is_pool)
    pairs_is_qual = get_pairwise_corrs(corr_is_qual)
    pairs_oos_pool = get_pairwise_corrs(corr_oos_pool)
    pairs_oos_qual = get_pairwise_corrs(corr_oos_qual)

    def stats_from_pairs(pairs, name, period, total_alphas):
        vals = np.array([p[2] for p in pairs])
        return {
            "Period": period,
            "Alpha Set": name,
            "Alphas Count": total_alphas,
            "Pairs Count": len(vals),
            "Mean Corr": round(float(np.mean(vals)), 4),
            "Median Corr": round(float(np.median(vals)), 4),
            "Std Corr": round(float(np.std(vals)), 4),
            "25th Pct": round(float(np.percentile(vals, 25)), 4),
            "75th Pct": round(float(np.percentile(vals, 75)), 4),
            "90th Pct": round(float(np.percentile(vals, 90)), 4),
            "95th Pct": round(float(np.percentile(vals, 95)), 4),
            "Fraction > 0.70": f"{np.mean(vals > 0.7):.2%}",
            "Fraction > 0.90": f"{np.mean(vals > 0.9):.2%}",
        }

    table_5_rows = [
        stats_from_pairs(pairs_is_pool, "Full Alpha Pool", "In-Sample (IS)", 87),
        stats_from_pairs(pairs_oos_pool, "Full Alpha Pool", "Out-of-Sample (OOS)", 87),
        stats_from_pairs(pairs_is_qual, "Qualified Subset", "In-Sample (IS)", 15),
        stats_from_pairs(pairs_oos_qual, "Qualified Subset", "Out-of-Sample (OOS)", 15),
    ]
    df_table_5 = pd.DataFrame(table_5_rows)
    df_table_5.to_csv(TABLES_DIR / "table_5_alpha_correlation_summary.csv", index=False)

    # Table 7: Top Correlated Alpha Pairs and Stability
    # Build pair-to-pair comparison for Pool
    pair_map_is = {(p[0], p[1]): p[2] for p in pairs_is_pool}
    pair_rows_comp = []
    qual_set = set(qual_ids)
    for a1, a2, oos_c in pairs_oos_pool:
        is_c = pair_map_is.get((a1, a2), pair_map_is.get((a2, a1), np.nan))
        both_qual = (a1 in qual_set) and (a2 in qual_set)
        pair_rows_comp.append({
            "Alpha ID A": a1,
            "Alpha ID B": a2,
            "IS Correlation": round(is_c, 4),
            "OOS Correlation": round(oos_c, 4),
            "Correlation Shift (OOS - IS)": round(oos_c - is_c, 4),
            "Abs Change": round(abs(oos_c - is_c), 4),
            "Both in Qualified": both_qual,
        })
    df_pairs_comp = pd.DataFrame(pair_rows_comp)
    df_pairs_comp.sort_values(by="OOS Correlation", ascending=False).to_csv(TABLES_DIR / "all_pairwise_correlations_is_oos.csv", index=False)

    # Top 15 correlated pairs in OOS
    top_corr_table = df_pairs_comp.sort_values(by="OOS Correlation", ascending=False).head(15)
    top_corr_table.to_csv(TABLES_DIR / "table_top_correlated_pairs.csv", index=False)

    # Table 6: Diversification and Concentration
    neff_is_pool = 1.0 / np.sum(pool_is_alpha_w.values**2, axis=1)
    neff_is_qual = 1.0 / np.sum(qual_is_alpha_w.values**2, axis=1)
    neff_oos_pool = 1.0 / np.sum(pool_oos_alpha_w.values**2, axis=1)
    neff_oos_qual = 1.0 / np.sum(qual_oos_alpha_w.values**2, axis=1)

    def top5_share(w_df):
        return np.sum(np.sort(w_df.values, axis=1)[:, -5:], axis=1)

    table_6_rows = [
        {
            "Period": "In-Sample",
            "Alpha Set": "Full Alpha Pool",
            "Eligible Alphas (N)": 87,
            "EW Nominal Diversification": 87,
            "MVO Mean N_eff": round(float(np.mean(neff_is_pool)), 2),
            "MVO Min N_eff": round(float(np.min(neff_is_pool)), 2),
            "MVO Mean Max Weight": f"{np.mean(np.max(pool_is_alpha_w.values, axis=1)):.1%}",
            "MVO Mean Top-5 Share": f"{np.mean(top5_share(pool_is_alpha_w)):.1%}",
            "Mean Pairwise Correlation": f"{np.mean([p[2] for p in pairs_is_pool]):.3f}",
            "Pairs > 0.70": f"{np.sum(np.array([p[2] for p in pairs_is_pool]) > 0.7)}",
        },
        {
            "Period": "Out-of-Sample",
            "Alpha Set": "Full Alpha Pool",
            "Eligible Alphas (N)": 87,
            "EW Nominal Diversification": 87,
            "MVO Mean N_eff": round(float(np.mean(neff_oos_pool)), 2),
            "MVO Min N_eff": round(float(np.min(neff_oos_pool)), 2),
            "MVO Mean Max Weight": f"{np.mean(np.max(pool_oos_alpha_w.values, axis=1)):.1%}",
            "MVO Mean Top-5 Share": f"{np.mean(top5_share(pool_oos_alpha_w)):.1%}",
            "Mean Pairwise Correlation": f"{np.mean([p[2] for p in pairs_oos_pool]):.3f}",
            "Pairs > 0.70": f"{np.sum(np.array([p[2] for p in pairs_oos_pool]) > 0.7)}",
        },
        {
            "Period": "In-Sample",
            "Alpha Set": "Qualified Subset",
            "Eligible Alphas (N)": 15,
            "EW Nominal Diversification": 15,
            "MVO Mean N_eff": round(float(np.mean(neff_is_qual)), 2),
            "MVO Min N_eff": round(float(np.min(neff_is_qual)), 2),
            "MVO Mean Max Weight": f"{np.mean(np.max(qual_is_alpha_w.values, axis=1)):.1%}",
            "MVO Mean Top-5 Share": f"{np.mean(top5_share(qual_is_alpha_w)):.1%}",
            "Mean Pairwise Correlation": f"{np.mean([p[2] for p in pairs_is_qual]):.3f}",
            "Pairs > 0.70": f"{np.sum(np.array([p[2] for p in pairs_is_qual]) > 0.7)}",
        },
        {
            "Period": "Out-of-Sample",
            "Alpha Set": "Qualified Subset",
            "Eligible Alphas (N)": 15,
            "EW Nominal Diversification": 15,
            "MVO Mean N_eff": round(float(np.mean(neff_oos_qual)), 2),
            "MVO Min N_eff": round(float(np.min(neff_oos_qual)), 2),
            "MVO Mean Max Weight": f"{np.mean(np.max(qual_oos_alpha_w.values, axis=1)):.1%}",
            "MVO Mean Top-5 Share": f"{np.mean(top5_share(qual_oos_alpha_w)):.1%}",
            "Mean Pairwise Correlation": f"{np.mean([p[2] for p in pairs_oos_qual]):.3f}",
            "Pairs > 0.70": f"{np.sum(np.array([p[2] for p in pairs_oos_qual]) > 0.7)}",
        },
    ]
    pd.DataFrame(table_6_rows).to_csv(TABLES_DIR / "table_6_diversification_concentration.csv", index=False)

    # -------------------------------------------------------------
    # GENERATE PRIORITY A: PnL CHARTS
    # -------------------------------------------------------------
    logger.info("Generating Chart A1: Cumulative PnL IS...")
    fig, axes = plt.subplots(2, 1, figsize=(14, 9), sharex=True)
    # Panel 1: Full Pool IS
    axes[0].plot(pnl_df_is.index, pnl_df_is["Pool — EW Gross"].cumsum(), label=f"EW Gross (Sharpe {res_is_pool_ew_g.metrics.sharpe:.2f}, PnL {res_is_pool_ew_g.metrics.total_return:.2f})", color="#1f77b4", lw=2)
    axes[0].plot(pnl_df_is.index, pnl_df_is["Pool — MVO Gross"].cumsum(), label=f"MVO Gross (Sharpe {res_is_pool_mvo_g.metrics.sharpe:.2f}, PnL {res_is_pool_mvo_g.metrics.total_return:.2f})", color="#17becf", lw=2)
    axes[0].plot(pnl_df_is.index, pnl_df_is["Pool — EW Net (3.0 bps/side)"].cumsum(), label=f"EW Net (Sharpe {res_is_pool_ew_n.metrics.sharpe:.2f}, PnL {res_is_pool_ew_n.metrics.total_return:.2f})", color="#1f77b4", ls="--", lw=1.8)
    axes[0].plot(pnl_df_is.index, pnl_df_is["Pool — MVO Net (3.0 bps/side)"].cumsum(), label=f"MVO Net (Sharpe {res_is_pool_mvo_n.metrics.sharpe:.2f}, PnL {res_is_pool_mvo_n.metrics.total_return:.2f})", color="#17becf", ls="--", lw=1.8)
    axes[0].axhline(0.0, color="#888888", ls=":", lw=1)
    axes[0].set_title("Full Alpha Pool (N=87) — In-Sample Cumulative PnL (2022–2026, Universe20)", fontweight="bold")
    axes[0].set_ylabel("Normalized Cumulative PnL")
    axes[0].grid(True)
    axes[0].legend(loc="upper left")

    # Panel 2: Qual Subset IS
    axes[1].plot(pnl_df_is.index, pnl_df_is["Qual — EW Gross"].cumsum(), label=f"EW Gross (Sharpe {res_is_qual_ew_g.metrics.sharpe:.2f}, PnL {res_is_qual_ew_g.metrics.total_return:.2f})", color="#2ca02c", lw=2)
    axes[1].plot(pnl_df_is.index, pnl_df_is["Qual — MVO Gross"].cumsum(), label=f"MVO Gross (Sharpe {res_is_qual_mvo_g.metrics.sharpe:.2f}, PnL {res_is_qual_mvo_g.metrics.total_return:.2f})", color="#ff7f0e", lw=2)
    axes[1].plot(pnl_df_is.index, pnl_df_is["Qual — EW Net (3.0 bps/side)"].cumsum(), label=f"EW Net (Sharpe {res_is_qual_ew_n.metrics.sharpe:.2f}, PnL {res_is_qual_ew_n.metrics.total_return:.2f})", color="#2ca02c", ls="--", lw=1.8)
    axes[1].plot(pnl_df_is.index, pnl_df_is["Qual — MVO Net (3.0 bps/side)"].cumsum(), label=f"MVO Net (Sharpe {res_is_qual_mvo_n.metrics.sharpe:.2f}, PnL {res_is_qual_mvo_n.metrics.total_return:.2f})", color="#ff7f0e", ls="--", lw=1.8)
    axes[1].axhline(0.0, color="#888888", ls=":", lw=1)
    axes[1].set_title("Qualified Alpha Subset (N=15) — In-Sample Cumulative PnL (2022–2026, Universe20)", fontweight="bold")
    axes[1].set_ylabel("Normalized Cumulative PnL")
    axes[1].set_xlabel("Date (Hourly Bars)")
    axes[1].grid(True)
    axes[1].legend(loc="upper left")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart_A1_cumulative_pnl_is.png", dpi=200)
    plt.close(fig)

    logger.info("Generating Chart A2: Cumulative PnL OOS...")
    fig, axes = plt.subplots(2, 1, figsize=(14, 9), sharex=True)
    # Panel 1: Full Pool OOS
    axes[0].plot(pnl_df_oos.index, pnl_df_oos["Pool — EW Gross"].cumsum(), label=f"EW Gross (Sharpe {res_oos_pool_ew_g.metrics.sharpe:.2f}, PnL {res_oos_pool_ew_g.metrics.total_return:.2f})", color="#1f77b4", lw=2)
    axes[0].plot(pnl_df_oos.index, pnl_df_oos["Pool — MVO Gross"].cumsum(), label=f"MVO Gross (Sharpe {res_oos_pool_mvo_g.metrics.sharpe:.2f}, PnL {res_oos_pool_mvo_g.metrics.total_return:.2f})", color="#17becf", lw=2)
    axes[0].plot(pnl_df_oos.index, pnl_df_oos["Pool — EW Net (3.0 bps/side)"].cumsum(), label=f"EW Net (Sharpe {res_oos_pool_ew_n.metrics.sharpe:.2f}, PnL {res_oos_pool_ew_n.metrics.total_return:.2f})", color="#1f77b4", ls="--", lw=1.8)
    axes[0].plot(pnl_df_oos.index, pnl_df_oos["Pool — MVO Net (3.0 bps/side)"].cumsum(), label=f"MVO Net (Sharpe {res_oos_pool_mvo_n.metrics.sharpe:.2f}, PnL {res_oos_pool_mvo_n.metrics.total_return:.2f})", color="#17becf", ls="--", lw=1.8)
    axes[0].axhline(0.0, color="#888888", ls=":", lw=1)
    axes[0].set_title("Full Alpha Pool (N=87) — Out-of-Sample Cumulative PnL (2026-04 to 2026-09, Universe20)", fontweight="bold")
    axes[0].set_ylabel("Normalized Cumulative PnL")
    axes[0].grid(True)
    axes[0].legend(loc="upper left")

    # Panel 2: Qual Subset OOS
    axes[1].plot(pnl_df_oos.index, pnl_df_oos["Qual — EW Gross"].cumsum(), label=f"EW Gross (Sharpe {res_oos_qual_ew_g.metrics.sharpe:.2f}, PnL {res_oos_qual_ew_g.metrics.total_return:.2f})", color="#2ca02c", lw=2)
    axes[1].plot(pnl_df_oos.index, pnl_df_oos["Qual — MVO Gross"].cumsum(), label=f"MVO Gross (Sharpe {res_oos_qual_mvo_g.metrics.sharpe:.2f}, PnL {res_oos_qual_mvo_g.metrics.total_return:.2f})", color="#ff7f0e", lw=2)
    axes[1].plot(pnl_df_oos.index, pnl_df_oos["Qual — EW Net (3.0 bps/side)"].cumsum(), label=f"EW Net (Sharpe {res_oos_qual_ew_n.metrics.sharpe:.2f}, PnL {res_oos_qual_ew_n.metrics.total_return:.2f})", color="#2ca02c", ls="--", lw=1.8)
    axes[1].plot(pnl_df_oos.index, pnl_df_oos["Qual — MVO Net (3.0 bps/side)"].cumsum(), label=f"MVO Net (Sharpe {res_oos_qual_mvo_n.metrics.sharpe:.2f}, PnL {res_oos_qual_mvo_n.metrics.total_return:.2f})", color="#ff7f0e", ls="--", lw=1.8)
    axes[1].axhline(0.0, color="#888888", ls=":", lw=1)
    axes[1].set_title("Qualified Alpha Subset (N=15) — Out-of-Sample Cumulative PnL (2026-04 to 2026-09, Universe20)", fontweight="bold")
    axes[1].set_ylabel("Normalized Cumulative PnL")
    axes[1].set_xlabel("Date (Hourly Bars)")
    axes[1].grid(True)
    axes[1].legend(loc="upper left")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart_A2_cumulative_pnl_oos.png", dpi=200)
    plt.close(fig)

    logger.info("Generating Chart A3: Periodic Daily PnL...")
    # Resample to daily returns for clean visualization
    daily_pnl_is = pnl_df_is.resample("1D").sum()
    daily_pnl_oos = pnl_df_oos.resample("1D").sum()

    fig, axes = plt.subplots(2, 2, figsize=(16, 9))
    # IS Pool
    axes[0, 0].plot(daily_pnl_is.index, daily_pnl_is["Pool — EW Gross"], label="EW Gross", color="#1f77b4", alpha=0.7, lw=1)
    axes[0, 0].plot(daily_pnl_is.index, daily_pnl_is["Pool — MVO Gross"], label="MVO Gross", color="#17becf", alpha=0.7, lw=1)
    axes[0, 0].axhline(0, color="black", ls=":", lw=0.8)
    axes[0, 0].set_title("IS Daily Periodic PnL — Full Alpha Pool", fontweight="bold")
    axes[0, 0].set_ylabel("Daily PnL (Units)")
    axes[0, 0].grid(True)
    axes[0, 0].legend()

    # IS Qual
    axes[0, 1].plot(daily_pnl_is.index, daily_pnl_is["Qual — EW Gross"], label="EW Gross", color="#2ca02c", alpha=0.7, lw=1)
    axes[0, 1].plot(daily_pnl_is.index, daily_pnl_is["Qual — MVO Gross"], label="MVO Gross", color="#ff7f0e", alpha=0.7, lw=1)
    axes[0, 1].axhline(0, color="black", ls=":", lw=0.8)
    axes[0, 1].set_title("IS Daily Periodic PnL — Qualified Alpha Subset", fontweight="bold")
    axes[0, 1].grid(True)
    axes[0, 1].legend()

    # OOS Pool
    axes[1, 0].plot(daily_pnl_oos.index, daily_pnl_oos["Pool — EW Gross"], label="EW Gross", color="#1f77b4", alpha=0.7, lw=1)
    axes[1, 0].plot(daily_pnl_oos.index, daily_pnl_oos["Pool — MVO Gross"], label="MVO Gross", color="#17becf", alpha=0.7, lw=1)
    axes[1, 0].axhline(0, color="black", ls=":", lw=0.8)
    axes[1, 0].set_title("Test Period Daily Periodic PnL — Full Alpha Pool", fontweight="bold")
    axes[1, 0].set_ylabel("Daily PnL (Units)")
    axes[1, 0].grid(True)
    axes[1, 0].legend()

    # OOS Qual
    axes[1, 1].plot(daily_pnl_oos.index, daily_pnl_oos["Qual — EW Gross"], label="EW Gross", color="#2ca02c", alpha=0.7, lw=1)
    axes[1, 1].plot(daily_pnl_oos.index, daily_pnl_oos["Qual — MVO Gross"], label="MVO Gross", color="#ff7f0e", alpha=0.7, lw=1)
    axes[1, 1].axhline(0, color="black", ls=":", lw=0.8)
    axes[1, 1].set_title("Test Period Daily Periodic PnL — Qualified Alpha Subset", fontweight="bold")
    axes[1, 1].grid(True)
    axes[1, 1].legend()

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart_A3_periodic_pnl.png", dpi=200)
    plt.close(fig)

    logger.info("Generating Chart A4: Drawdown Curves...")
    fig, axes = plt.subplots(2, 2, figsize=(16, 9))

    def calc_dd(ret_series):
        return drawdown_series(ret_series)

    # IS Pool DD
    axes[0, 0].plot(pnl_df_is.index, calc_dd(pnl_df_is["Pool — EW Gross"]), label=f"EW Gross (MaxDD {abs(calc_dd(pnl_df_is['Pool — EW Gross']).min()):.3f})", color="#1f77b4")
    axes[0, 0].plot(pnl_df_is.index, calc_dd(pnl_df_is["Pool — MVO Gross"]), label=f"MVO Gross (MaxDD {abs(calc_dd(pnl_df_is['Pool — MVO Gross']).min()):.3f})", color="#17becf")
    axes[0, 0].plot(pnl_df_is.index, calc_dd(pnl_df_is["Pool — EW Net (3.0 bps/side)"]), label="EW Net", color="#1f77b4", ls="--")
    axes[0, 0].plot(pnl_df_is.index, calc_dd(pnl_df_is["Pool — MVO Net (3.0 bps/side)"]), label="MVO Net", color="#17becf", ls="--")
    axes[0, 0].set_title("In-Sample Drawdown — Full Alpha Pool", fontweight="bold")
    axes[0, 0].set_ylabel(f"Drawdown ({MAXDD_UNITS})")
    axes[0, 0].grid(True)
    axes[0, 0].legend(loc="lower left", fontsize=8)

    # IS Qual DD
    axes[0, 1].plot(pnl_df_is.index, calc_dd(pnl_df_is["Qual — EW Gross"]), label=f"EW Gross (MaxDD {abs(calc_dd(pnl_df_is['Qual — EW Gross']).min()):.3f})", color="#2ca02c")
    axes[0, 1].plot(pnl_df_is.index, calc_dd(pnl_df_is["Qual — MVO Gross"]), label=f"MVO Gross (MaxDD {abs(calc_dd(pnl_df_is['Qual — MVO Gross']).min()):.3f})", color="#ff7f0e")
    axes[0, 1].plot(pnl_df_is.index, calc_dd(pnl_df_is["Qual — EW Net (3.0 bps/side)"]), label="EW Net", color="#2ca02c", ls="--")
    axes[0, 1].plot(pnl_df_is.index, calc_dd(pnl_df_is["Qual — MVO Net (3.0 bps/side)"]), label="MVO Net", color="#ff7f0e", ls="--")
    axes[0, 1].set_title("In-Sample Drawdown — Qualified Alpha Subset", fontweight="bold")
    axes[0, 1].grid(True)
    axes[0, 1].legend(loc="lower left", fontsize=8)

    # OOS Pool DD
    axes[1, 0].plot(pnl_df_oos.index, calc_dd(pnl_df_oos["Pool — EW Gross"]), label=f"EW Gross (MaxDD {abs(calc_dd(pnl_df_oos['Pool — EW Gross']).min()):.3f})", color="#1f77b4")
    axes[1, 0].plot(pnl_df_oos.index, calc_dd(pnl_df_oos["Pool — MVO Gross"]), label=f"MVO Gross (MaxDD {abs(calc_dd(pnl_df_oos['Pool — MVO Gross']).min()):.3f})", color="#17becf")
    axes[1, 0].plot(pnl_df_oos.index, calc_dd(pnl_df_oos["Pool — EW Net (3.0 bps/side)"]), label="EW Net", color="#1f77b4", ls="--")
    axes[1, 0].plot(pnl_df_oos.index, calc_dd(pnl_df_oos["Pool — MVO Net (3.0 bps/side)"]), label="MVO Net", color="#17becf", ls="--")
    axes[1, 0].set_title("Test Period Drawdown — Full Alpha Pool", fontweight="bold")
    axes[1, 0].set_ylabel(f"Drawdown ({MAXDD_UNITS})")
    axes[1, 0].grid(True)
    axes[1, 0].legend(loc="lower left", fontsize=8)

    # OOS Qual DD
    axes[1, 1].plot(pnl_df_oos.index, calc_dd(pnl_df_oos["Qual — EW Gross"]), label=f"EW Gross (MaxDD {abs(calc_dd(pnl_df_oos['Qual — EW Gross']).min()):.3f})", color="#2ca02c")
    axes[1, 1].plot(pnl_df_oos.index, calc_dd(pnl_df_oos["Qual — MVO Gross"]), label=f"MVO Gross (MaxDD {abs(calc_dd(pnl_df_oos['Qual — MVO Gross']).min()):.3f})", color="#ff7f0e")
    axes[1, 1].plot(pnl_df_oos.index, calc_dd(pnl_df_oos["Qual — EW Net (3.0 bps/side)"]), label="EW Net", color="#2ca02c", ls="--")
    axes[1, 1].plot(pnl_df_oos.index, calc_dd(pnl_df_oos["Qual — MVO Net (3.0 bps/side)"]), label="MVO Net", color="#ff7f0e", ls="--")
    axes[1, 1].set_title("Test Period Drawdown — Qualified Alpha Subset", fontweight="bold")
    axes[1, 1].grid(True)
    axes[1, 1].legend(loc="lower left", fontsize=8)

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart_A4_drawdown_curves.png", dpi=200)
    plt.close(fig)

    logger.info("Generating Chart A5: Rolling Performance...")
    fig, axes = plt.subplots(2, 1, figsize=(14, 9), sharex=True)
    w_roll = 720
    def roll_sharpe(s):
        return rolling_sharpe(s, w_roll, 8760.0)

    # IS Rolling Sharpe
    axes[0].plot(pnl_df_is.index, roll_sharpe(pnl_df_is["Pool — EW Gross"]), label="Pool EW Gross", color="#1f77b4")
    axes[0].plot(pnl_df_is.index, roll_sharpe(pnl_df_is["Pool — MVO Gross"]), label="Pool MVO Gross", color="#17becf")
    axes[0].plot(pnl_df_is.index, roll_sharpe(pnl_df_is["Qual — EW Gross"]), label="Qual EW Gross", color="#2ca02c")
    axes[0].plot(pnl_df_is.index, roll_sharpe(pnl_df_is["Qual — MVO Gross"]), label="Qual MVO Gross", color="#ff7f0e")
    axes[0].axhline(0, color="black", ls=":", lw=1)
    axes[0].set_title("In-Sample Rolling 30-Day Sharpe Ratio (2022–2026)", fontweight="bold")
    axes[0].set_ylabel("Rolling Sharpe (720h)")
    axes[0].grid(True)
    axes[0].legend(loc="upper left")

    # OOS Rolling Sharpe
    axes[1].plot(pnl_df_oos.index, roll_sharpe(pnl_df_oos["Pool — EW Gross"]), label="Pool EW Gross", color="#1f77b4")
    axes[1].plot(pnl_df_oos.index, roll_sharpe(pnl_df_oos["Pool — MVO Gross"]), label="Pool MVO Gross", color="#17becf")
    axes[1].plot(pnl_df_oos.index, roll_sharpe(pnl_df_oos["Qual — EW Gross"]), label="Qual EW Gross", color="#2ca02c")
    axes[1].plot(pnl_df_oos.index, roll_sharpe(pnl_df_oos["Qual — MVO Gross"]), label="Qual MVO Gross", color="#ff7f0e")
    axes[1].axhline(0, color="black", ls=":", lw=1)
    axes[1].set_title("Test Period Rolling 30-Day Sharpe Ratio (2026-04 to 2026-09)", fontweight="bold")
    axes[1].set_ylabel("Rolling Sharpe (720h)")
    axes[1].set_xlabel("Date")
    axes[1].grid(True)
    axes[1].legend(loc="upper left")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart_A5_rolling_performance.png", dpi=200)
    plt.close(fig)

    logger.info("Generating Chart A6: Gross-to-Net PnL Drag...")
    fig, axes = plt.subplots(1, 2, figsize=(15, 6))

    # IS Cost Drag
    drag_is_pool_ew = (pnl_df_is["Pool — EW Gross"] - pnl_df_is["Pool — EW Net (3.0 bps/side)"]).cumsum()
    drag_is_pool_mvo = (pnl_df_is["Pool — MVO Gross"] - pnl_df_is["Pool — MVO Net (3.0 bps/side)"]).cumsum()
    drag_is_qual_ew = (pnl_df_is["Qual — EW Gross"] - pnl_df_is["Qual — EW Net (3.0 bps/side)"]).cumsum()
    drag_is_qual_mvo = (pnl_df_is["Qual — MVO Gross"] - pnl_df_is["Qual — MVO Net (3.0 bps/side)"]).cumsum()

    axes[0].plot(pnl_df_is.index, drag_is_pool_ew, label="Pool EW Drag", color="#1f77b4")
    axes[0].plot(pnl_df_is.index, drag_is_pool_mvo, label="Pool MVO Drag", color="#17becf")
    axes[0].plot(pnl_df_is.index, drag_is_qual_ew, label="Qual EW Drag", color="#2ca02c")
    axes[0].plot(pnl_df_is.index, drag_is_qual_mvo, label="Qual MVO Drag", color="#ff7f0e")
    axes[0].set_title("In-Sample Cumulative Transaction Cost Drag (3.0 bps/side)", fontweight="bold")
    axes[0].set_ylabel("Cumulative Cost (Units)")
    axes[0].grid(True)
    axes[0].legend(loc="upper left")

    # OOS Cost Drag
    drag_oos_pool_ew = (pnl_df_oos["Pool — EW Gross"] - pnl_df_oos["Pool — EW Net (3.0 bps/side)"]).cumsum()
    drag_oos_pool_mvo = (pnl_df_oos["Pool — MVO Gross"] - pnl_df_oos["Pool — MVO Net (3.0 bps/side)"]).cumsum()
    drag_oos_qual_ew = (pnl_df_oos["Qual — EW Gross"] - pnl_df_oos["Qual — EW Net (3.0 bps/side)"]).cumsum()
    drag_oos_qual_mvo = (pnl_df_oos["Qual — MVO Gross"] - pnl_df_oos["Qual — MVO Net (3.0 bps/side)"]).cumsum()

    axes[1].plot(pnl_df_oos.index, drag_oos_pool_ew, label="Pool EW Drag", color="#1f77b4")
    axes[1].plot(pnl_df_oos.index, drag_oos_pool_mvo, label="Pool MVO Drag", color="#17becf")
    axes[1].plot(pnl_df_oos.index, drag_oos_qual_ew, label="Qual EW Drag", color="#2ca02c")
    axes[1].plot(pnl_df_oos.index, drag_oos_qual_mvo, label="Qual MVO Drag", color="#ff7f0e")
    axes[1].set_title("Test Period Cumulative Transaction Cost Drag (3.0 bps/side)", fontweight="bold")
    axes[1].set_ylabel("Cumulative Cost (Units)")
    axes[1].grid(True)
    axes[1].legend(loc="upper left")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart_A6_cost_drag.png", dpi=200)
    plt.close(fig)

    logger.info("Generating Chart A7: IS-to-OOS Comparison...")
    fig, axes = plt.subplots(1, 2, figsize=(15, 6))
    
    # Sharpe Comparison
    categories = ["Pool EW Gross", "Pool EW Net", "Pool MVO Gross", "Pool MVO Net",
                  "Qual EW Gross", "Qual EW Net", "Qual MVO Gross", "Qual MVO Net"]
    is_sharpes = [
        res_is_pool_ew_g.metrics.sharpe, res_is_pool_ew_n.metrics.sharpe,
        res_is_pool_mvo_g.metrics.sharpe, res_is_pool_mvo_n.metrics.sharpe,
        res_is_qual_ew_g.metrics.sharpe, res_is_qual_ew_n.metrics.sharpe,
        res_is_qual_mvo_g.metrics.sharpe, res_is_qual_mvo_n.metrics.sharpe,
    ]
    oos_sharpes = [
        res_oos_pool_ew_g.metrics.sharpe, res_oos_pool_ew_n.metrics.sharpe,
        res_oos_pool_mvo_g.metrics.sharpe, res_oos_pool_mvo_n.metrics.sharpe,
        res_oos_qual_ew_g.metrics.sharpe, res_oos_qual_ew_n.metrics.sharpe,
        res_oos_qual_mvo_g.metrics.sharpe, res_oos_qual_mvo_n.metrics.sharpe,
    ]
    x = np.arange(len(categories))
    w = 0.35

    axes[0].bar(x - w/2, is_sharpes, w, label="In-Sample (IS)", color="#1f77b4", edgecolor="black", lw=0.5)
    axes[0].bar(x + w/2, oos_sharpes, w, label="Test Period", color="#ff7f0e", edgecolor="black", lw=0.5)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(categories, rotation=45, ha="right", fontsize=8)
    axes[0].axhline(0, color="black", lw=1)
    axes[0].set_title("IS vs Test Period Sharpe Ratio Across Configurations", fontweight="bold")
    axes[0].set_ylabel("Annualized Sharpe")
    axes[0].grid(True)
    axes[0].legend()

    # Daily Turnover Comparison
    is_to = [
        res_is_pool_ew_g.metrics.turnover * 24, res_is_pool_ew_n.metrics.turnover * 24,
        res_is_pool_mvo_g.metrics.turnover * 24, res_is_pool_mvo_n.metrics.turnover * 24,
        res_is_qual_ew_g.metrics.turnover * 24, res_is_qual_ew_n.metrics.turnover * 24,
        res_is_qual_mvo_g.metrics.turnover * 24, res_is_qual_mvo_n.metrics.turnover * 24,
    ]
    oos_to = [
        res_oos_pool_ew_g.metrics.turnover * 24, res_oos_pool_ew_n.metrics.turnover * 24,
        res_oos_pool_mvo_g.metrics.turnover * 24, res_oos_pool_mvo_n.metrics.turnover * 24,
        res_oos_qual_ew_g.metrics.turnover * 24, res_oos_qual_ew_n.metrics.turnover * 24,
        res_oos_qual_mvo_g.metrics.turnover * 24, res_oos_qual_mvo_n.metrics.turnover * 24,
    ]
    axes[1].bar(x - w/2, is_to, w, label="In-Sample (IS)", color="#1f77b4", edgecolor="black", lw=0.5)
    axes[1].bar(x + w/2, oos_to, w, label="Test Period", color="#ff7f0e", edgecolor="black", lw=0.5)
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(categories, rotation=45, ha="right", fontsize=8)
    axes[1].set_title("IS vs Test Period Daily Turnover (x Traded Capital)", fontweight="bold")
    axes[1].set_ylabel("Daily Turnover")
    axes[1].grid(True)
    axes[1].legend()

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart_A7_is_vs_oos_comparison.png", dpi=200)
    plt.close(fig)

    # -------------------------------------------------------------
    # GENERATE PRIORITY B: ALPHA CORRELATION CHARTS
    # -------------------------------------------------------------
    logger.info("Generating Chart B1: Alpha Correlation Matrices...")
    fig, axes = plt.subplots(2, 2, figsize=(16, 14))

    # Helper for matrix plot
    def plot_matrix(ax, cmat, title, annot=False):
        cax = ax.imshow(cmat.values, cmap="coolwarm", vmin=-0.4, vmax=0.7, aspect="auto")
        ax.set_title(title, fontweight="bold")
        if annot:
            lbls = [c[:6] for c in cmat.columns]
            ax.set_xticks(range(len(lbls)))
            ax.set_xticklabels(lbls, rotation=45, ha="right", fontsize=8)
            ax.set_yticks(range(len(lbls)))
            ax.set_yticklabels(lbls, fontsize=8)
            for i in range(len(lbls)):
                for j in range(len(lbls)):
                    val = cmat.iloc[i, j]
                    c = "white" if abs(val) > 0.4 else "black"
                    ax.text(j, i, f"{val:.2f}", ha="center", va="center", color=c, fontsize=7)
        else:
            ax.set_xticks([])
            ax.set_yticks([])
        return cax

    plot_matrix(axes[0, 0], corr_is_pool, "Full Alpha Pool (N=87) — IS Correlation Matrix")
    cax = plot_matrix(axes[0, 1], corr_is_qual, "Qualified Alphas (N=15) — IS Correlation Matrix", annot=True)
    plot_matrix(axes[1, 0], corr_oos_pool, "Full Alpha Pool (N=87) — Test Period Correlation Matrix")
    plot_matrix(axes[1, 1], corr_oos_qual, "Qualified Alphas (N=15) — Test Period Correlation Matrix", annot=True)
    
    fig.colorbar(cax, ax=axes.ravel().tolist(), label="Pearson Return Correlation", shrink=0.8)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart_B1_alpha_correlation_matrix.png", dpi=200)
    plt.close(fig)

    logger.info("Generating Chart B2: Pairwise Correlation Distribution...")
    fig, axes = plt.subplots(1, 2, figsize=(15, 6))
    bins = np.linspace(-0.4, 0.9, 50)

    # Pool Distributions
    axes[0].hist([p[2] for p in pairs_is_pool], bins=bins, alpha=0.5, label="IS (Mean 0.088)", color="#1f77b4", density=True)
    axes[0].hist([p[2] for p in pairs_oos_pool], bins=bins, alpha=0.5, label="Test Period (Mean 0.096)", color="#ff7f0e", density=True)
    axes[0].axvline(0.7, color="red", ls="--", label="Redundancy Hurdle (0.70)")
    axes[0].set_title("Full Alpha Pool (N=87) — Pairwise Return Correlation Distribution", fontweight="bold")
    axes[0].set_xlabel("Pairwise Correlation")
    axes[0].set_ylabel("Density")
    axes[0].grid(True)
    axes[0].legend()

    # Qual Distributions
    axes[1].hist([p[2] for p in pairs_is_qual], bins=bins, alpha=0.5, label="IS (Mean 0.075)", color="#2ca02c", density=True)
    axes[1].hist([p[2] for p in pairs_oos_qual], bins=bins, alpha=0.5, label="Test Period (Mean 0.084)", color="#d62728", density=True)
    axes[1].axvline(0.7, color="red", ls="--", label="Redundancy Hurdle (0.70)")
    axes[1].set_title("Qualified Alpha Subset (N=15) — Pairwise Correlation Distribution", fontweight="bold")
    axes[1].set_xlabel("Pairwise Correlation")
    axes[1].set_ylabel("Density")
    axes[1].grid(True)
    axes[1].legend()

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart_B2_correlation_distribution.png", dpi=200)
    plt.close(fig)

    logger.info("Generating Chart B4: Correlation Stability IS vs OOS...")
    fig, axes = plt.subplots(1, 2, figsize=(15, 6))

    # Scatter of IS vs OOS correlations (Pool)
    is_vals = [pair_map_is.get((p[0], p[1]), pair_map_is.get((p[1], p[0], np.nan))) for p in pairs_oos_pool]
    oos_vals = [p[2] for p in pairs_oos_pool]
    valid_mask = ~np.isnan(is_vals)
    is_v = np.array(is_vals)[valid_mask]
    oos_v = np.array(oos_vals)[valid_mask]

    axes[0].scatter(is_v, oos_v, alpha=0.25, color="#1f77b4", s=20)
    axes[0].plot([-0.4, 0.9], [-0.4, 0.9], "r--", lw=1.5, label="Identity Line (y=x)")
    axes[0].set_title("Pairwise Correlation Stability: IS vs. Test Period (Full Pool)", fontweight="bold")
    axes[0].set_xlabel("In-Sample Pairwise Correlation")
    axes[0].set_ylabel("Test Period Pairwise Correlation")
    axes[0].grid(True)
    axes[0].legend()

    # Histogram of Correlation Shifts (OOS - IS)
    diffs = oos_v - is_v
    axes[1].hist(diffs, bins=50, color="#17becf", edgecolor="black", lw=0.5)
    axes[1].axvline(0, color="black", lw=1)
    axes[1].axvline(np.mean(diffs), color="red", ls="--", label=f"Mean Shift ({np.mean(diffs):+.3f})")
    axes[1].set_title("Distribution of Pairwise Correlation Shifts (Test Period minus IS)", fontweight="bold")
    axes[1].set_xlabel("Correlation Shift (Delta)")
    axes[1].set_ylabel("Frequency")
    axes[1].grid(True)
    axes[1].legend()

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart_B4_correlation_stability.png", dpi=200)
    plt.close(fig)

    logger.info("Generating Chart B5: MVO Weights vs Correlation...")
    fig, axes = plt.subplots(1, 2, figsize=(15, 6))

    # Average correlation of each alpha with all other alphas (OOS)
    avg_corr_pool = (corr_oos_pool.sum() - 1.0) / (len(corr_oos_pool) - 1)
    mean_w_pool = pool_oos_alpha_w.mean()

    axes[0].scatter(avg_corr_pool, mean_w_pool, color="#17becf", s=50, edgecolor="black", lw=0.5)
    axes[0].axhline(1.0 / len(pool_ids), color="black", ls=":", label="EW Baseline")
    axes[0].set_title("Full Pool: Mean MVO Weight vs. Factor Average Correlation", fontweight="bold")
    axes[0].set_xlabel("Average Pairwise Correlation with Pool")
    axes[0].set_ylabel("Mean MVO Allocation Weight")
    axes[0].grid(True)
    axes[0].legend()

    avg_corr_qual = (corr_oos_qual.sum() - 1.0) / (len(corr_oos_qual) - 1)
    mean_w_qual = qual_oos_alpha_w.mean()

    axes[1].scatter(avg_corr_qual, mean_w_qual, color="#ff7f0e", s=80, edgecolor="black", lw=0.5)
    for aid in qual_ids:
        axes[1].annotate(aid[:6], (avg_corr_qual[aid], mean_w_qual[aid]), textcoords="offset points", xytext=(4, 4), fontsize=8)
    axes[1].axhline(0.25, color="red", ls="--", label="Max Weight Cap (25%)")
    axes[1].axhline(1.0 / len(qual_ids), color="black", ls=":", label="EW Baseline (6.7%)")
    axes[1].set_title("Qualified Subset: Mean MVO Weight vs. Factor Average Correlation", fontweight="bold")
    axes[1].set_xlabel("Average Pairwise Correlation with Subset")
    axes[1].set_ylabel("Mean MVO Allocation Weight")
    axes[1].grid(True)
    axes[1].legend()

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart_B5_mvo_weights_vs_correlation.png", dpi=200)
    plt.close(fig)

    logger.info("Generating Chart B6: Effective Diversification...")
    fig, axes = plt.subplots(2, 1, figsize=(14, 9), sharex=True)

    # Panel 1: N_eff
    axes[0].plot(pool_oos_alpha_w.index, neff_oos_pool, label=f"Pool MVO (Mean N_eff = {np.mean(neff_oos_pool):.1f})", color="#17becf", lw=2)
    axes[0].plot(qual_oos_alpha_w.index, neff_oos_qual, label=f"Qual MVO (Mean N_eff = {np.mean(neff_oos_qual):.1f})", color="#ff7f0e", lw=2)
    axes[0].axhline(87, color="#17becf", ls="--", alpha=0.7, label="Pool Nominal EW (N=87)")
    axes[0].axhline(15, color="#ff7f0e", ls="--", alpha=0.7, label="Qual Nominal EW (N=15)")
    axes[0].axhline(4.0, color="red", ls=":", lw=1.5, label="Cap-Bound Minimum (4 alphas @ 25%)")
    axes[0].set_title("Effective Strategy Breadth N_eff = 1 / sum(w_i^2) Through Time", fontweight="bold")
    axes[0].set_ylabel("Effective Number of Alphas")
    axes[0].grid(True)
    axes[0].legend(loc="upper right")

    # Panel 2: Top-5 Weight Share
    axes[1].plot(pool_oos_alpha_w.index, top5_share(pool_oos_alpha_w), label="Pool MVO Top-5 Share", color="#17becf", lw=2)
    axes[1].plot(qual_oos_alpha_w.index, top5_share(qual_oos_alpha_w), label="Qual MVO Top-5 Share", color="#ff7f0e", lw=2)
    axes[1].axhline(5 / 87, color="#17becf", ls="--", alpha=0.7, label="Pool EW Top-5 Share (5.7%)")
    axes[1].axhline(5 / 15, color="#ff7f0e", ls="--", alpha=0.7, label="Qual EW Top-5 Share (33.3%)")
    axes[1].axhline(1.0, color="red", ls=":", lw=1.5, label="100% Concentration")
    axes[1].set_title("Top-5 Alpha Weight Share Through Time", fontweight="bold")
    axes[1].set_ylabel("Combined Weight of Top 5 Alphas")
    axes[1].set_xlabel("Date")
    axes[1].grid(True)
    axes[1].legend(loc="upper right")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart_B6_effective_diversification.png", dpi=200)
    plt.close(fig)

    logger.info("All PnL and correlation artifacts generated successfully in %.2f seconds!", time.time() - t_start)

if __name__ == "__main__":
    main()
