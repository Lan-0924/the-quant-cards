"""Generate all publication-grade figures and machine-readable tables for EW vs MVO report using pure matplotlib."""

import json
import logging
from pathlib import Path
import sys

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import shared.evaluation.metrics as qm  # metrics audit: central definitions
from shared.paths import ALPHA_POOL_DIR, QUANTCARDS_REPORTS_DIR, MVO_3BPS_DIR, DATA_RESULTS_DIR  # noqa: E402
from shared.data import MatrixStore
from quantcards.backtest import bar_returns_from_close, to_positions, BacktestConfig
from quantcards.backtest.engine import _pnl_from_weights
from quantcards.autoalpha import Executor, FeatureNode
from scripts.quantcards.evaluate_alpha_pool import load_alpha_pool

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("generate_report_artifacts")

FIGURES_DIR = QUANTCARDS_REPORTS_DIR / "alpha_combination" / "figures"
TABLES_DIR = QUANTCARDS_REPORTS_DIR / "alpha_combination" / "tables"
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

UNIVERSES = ["Universe20", "Universe50", "Universe80", "Universe100"]
PPY = 8760.0


def _legend(prefix: str, rets: pd.Series) -> str:
    """Legend text computed from the series (replaces stale hard-coded numbers)."""
    return f"{prefix} (Sharpe {qm.sharpe_ratio(rets, PPY):.2f}, Ann. Return {qm.annualized_return(rets, PPY):.1%})"

def load_metrics_data():
    cons_path = MVO_3BPS_DIR / "consolidated_comparison_metrics.csv"
    df = qm.normalize_metric_columns(pd.read_csv(cons_path))
    if "Annualized Return" not in df.columns:
        # Exact mean(R) * 8760 from the stored per-bar return series of each config.
        ann = []
        for _, r in df.iterrows():
            rets = load_returns_data(r["Universe"])
            col = f"{'Pool' if r['Alpha Set'] == 'Alpha Pool' else 'Qual'} — {r['Method']} ({r['Cost (bps)']:.1f} bps)"
            ann.append(qm.annualized_return(rets[col], PPY))
        df["Annualized Return"] = ann
    df["Calmar"] = df["Annualized Return"] / df["MaxDD"].where(df["MaxDD"] > 0)
    return df

def load_returns_data(universe="Universe20"):
    ret_path = MVO_3BPS_DIR / Path(f"{universe}/portfolio_returns.csv")
    df = pd.read_csv(ret_path, index_col=0, encoding="utf-8")
    df.index = pd.to_datetime(df.index)
    df.columns = [
        "Pool — Equal Weight (0.0 bps)",
        "Pool — Equal Weight (3.0 bps)",
        "Pool — MVO (0.0 bps)",
        "Pool — MVO (3.0 bps)",
        "Qual — Equal Weight (0.0 bps)",
        "Qual — Equal Weight (3.0 bps)",
        "Qual — MVO (0.0 bps)",
        "Qual — MVO (3.0 bps)",
    ]
    return df

def load_alpha_weights(universe="Universe20"):
    wp_path = MVO_3BPS_DIR / Path(f"{universe}/alpha_weights_pool.csv")
    wq_path = MVO_3BPS_DIR / Path(f"{universe}/alpha_weights_qual.csv")
    wp = pd.read_csv(wp_path, index_col=0)
    wp.index = pd.to_datetime(wp.index)
    wq = pd.read_csv(wq_path, index_col=0)
    wq.index = pd.to_datetime(wq.index)
    return wp, wq

def load_rebacktest_data():
    p = DATA_RESULTS_DIR / "rebacktest_existing_alpha_pool_20261003_121335.parquet"
    return pd.read_parquet(p)

def main():
    logger.info("Loading baseline and experiment datasets...")
    metrics_df = load_metrics_data()
    ret_u20 = load_returns_data("Universe20")
    wp_u20, wq_u20 = load_alpha_weights("Universe20")
    rebacktest_df = load_rebacktest_data()

    # Table C: Consolidated OOS Performance
    table_c = metrics_df.copy()
    table_c.to_csv(TABLES_DIR / "table_C_oos_performance.csv", index=False)
    logger.info("Saved Table C")

    # Table A: Experiment Configuration
    config_rows = [
        {"Parameter": "Asset Universes", "Value": "Universe20, Universe50, Universe80, Universe100 (standardized crypto)", "Notes": "Fixed top-N liquid tokens"},
        {"Parameter": "Alpha Sets Evaluated", "Value": "Full Alpha Pool (87 to 137 alphas) & Qualified Alpha Subset (15 alphas)", "Notes": "Strictly frozen SHA256 invariant"},
        {"Parameter": "Configurations per Alpha Set", "Value": "4 (EW 0bps, EW 3bps, MVO 0bps, MVO 3bps)", "Notes": "8 primary combinations per universe"},
        {"Parameter": "In-Sample (IS) Training Range", "Value": "2022-01-01 to 2026-03-31 (37,201 hourly bars, ~4.25 yrs)", "Notes": "Used for AutoAlpha mining & qualification"},
        {"Parameter": "Test Period Range", "Value": "2026-04-01 to 2026-09-29 (4,345 hourly bars, ~6 months)", "Notes": "Walk-forward evaluation window"},
        {"Parameter": "Warmup History Range", "Value": "2026-03-01 to 2026-03-31 (720 hourly bars)", "Notes": "Preceding lookback for first Test Period rebalance"},
        {"Parameter": "Data & Evaluation Frequency", "Value": "1 hour (continuous market close)", "Notes": "1-bar execution lag (trade at next bar close)"},
        {"Parameter": "Annualization Factor", "Value": "8,760 periods/year (24 * 365, crypto 24/7)", "Notes": "Consistent across all metrics"},
        {"Parameter": "MVO Estimation Lookback (W)", "Value": "720 hours (30 calendar days)", "Notes": "Rolling trailing window prior to T_k"},
        {"Parameter": "MVO Rebalance Interval", "Value": "168 hours (weekly)", "Notes": "26 rebalance events in Test Period"},
        {"Parameter": "MVO Covariance Estimator", "Value": "Ledoit–Wolf (2004) analytical shrinkage", "Notes": "F = Tr(S)/N * I spherical target"},
        {"Parameter": "Covariance Numerical Floor", "Value": "Eigenvalue floor lambda_min >= 1e-8 via LAPACK eigh", "Notes": "Strict positive definiteness guarantee"},
        {"Parameter": "MVO Expected Return Estimator", "Value": "Trailing sample mean of component alpha returns", "Notes": "mu_hat = 1/W * sum(r_{i,t})"},
        {"Parameter": "Risk-Free Rate (r_f)", "Value": "0.0", "Notes": "Standard dollar-neutral crypto benchmark"},
        {"Parameter": "MVO Objective", "Value": "Maximize Sharpe ratio: w^T mu / sqrt(w^T Sigma w)", "Notes": "Long-only, fully invested sum(w)=1"},
        {"Parameter": "Weight Constraints", "Value": "w_i >= 0, w_i <= 0.25 (25% concentration cap)", "Notes": "Feasibility guard max(0.25, 1/N)"},
        {"Parameter": "Solver Algorithm", "Value": "Scipy SLSQP with analytical gradient", "Notes": "maxiter=500, tol=1e-6"},
        {"Parameter": "Deterministic Fallback", "Value": "Equal Weight (w_i = 1/N)", "Notes": "Triggered on solver failure or non-positive mu"},
        {"Parameter": "Transaction Cost Model", "Value": "3.0 bps round-trip (1.5 bps per one-way leg)", "Notes": "Cost = turnover * (3.0 / 2e4)"},
        {"Parameter": "Position Scaling Convention", "Value": "Cross-sectional demean + scale to gross=1.0 via to_positions()", "Notes": "Dollar-neutral, unit gross exposure"},
    ]
    pd.DataFrame(config_rows).to_csv(TABLES_DIR / "table_A_experiment_configuration.csv", index=False)
    logger.info("Saved Table A")

    # Table B: IS Performance Breakdown
    table_b_rows = []
    for u in UNIVERSES:
        sub = rebacktest_df[rebacktest_df["universe"].str.contains(u)]
        table_b_rows.append({
            "Universe": u,
            "Alpha Set": "Full Alpha Pool",
            "Count": len(sub),
            "IS Sharpe (Mean)": round(sub["new_is_sharpe"].mean(), 3),
            "IS Sharpe (Median)": round(sub["new_is_sharpe"].median(), 3),
            "IS Sharpe (Std)": round(sub["new_is_sharpe"].std(), 3),
            "IS IC (Mean)": round(sub["new_is_ic"].mean(), 4),
            "IS Annualized Return (Mean)": round((sub["new_is_total_return"] / sub["new_is_periods"] * PPY).mean(), 4),
            "IS MaxDD (Mean)": round(sub["new_is_max_drawdown"].mean(), 4),
            "IS Turnover (Mean)": round(sub["new_is_turnover"].mean(), 4),
            "Portfolio IS Status": "NOT BACKTESTED (Artifact Missing)",
        })
        q_sub = sub[sub["new_is_qualified"] == True]
        table_b_rows.append({
            "Universe": u,
            "Alpha Set": "Qualified Alphas",
            "Count": len(q_sub),
            "IS Sharpe (Mean)": round(q_sub["new_is_sharpe"].mean(), 3),
            "IS Sharpe (Median)": round(q_sub["new_is_sharpe"].median(), 3),
            "IS Sharpe (Std)": round(q_sub["new_is_sharpe"].std(), 3),
            "IS IC (Mean)": round(q_sub["new_is_ic"].mean(), 4),
            "IS Annualized Return (Mean)": round((q_sub["new_is_total_return"] / q_sub["new_is_periods"] * PPY).mean(), 4),
            "IS MaxDD (Mean)": round(q_sub["new_is_max_drawdown"].mean(), 4),
            "IS Turnover (Mean)": round(q_sub["new_is_turnover"].mean(), 4),
            "Portfolio IS Status": "NOT BACKTESTED (Artifact Missing)",
        })
    pd.DataFrame(table_b_rows).to_csv(TABLES_DIR / "table_B_is_alpha_performance.csv", index=False)
    logger.info("Saved Table B")

    # Table D: Cost Impact Analysis
    table_d_rows = []
    for u in UNIVERSES:
        u_df = metrics_df[metrics_df["Universe"] == u]
        for s in ["Alpha Pool", "Qualified Alphas"]:
            for m in ["Equal Weight", "MVO"]:
                g = u_df[(u_df["Alpha Set"] == s) & (u_df["Method"] == m) & (u_df["Cost (bps)"] == 0.0)].iloc[0]
                n = u_df[(u_df["Alpha Set"] == s) & (u_df["Method"] == m) & (u_df["Cost (bps)"] == 3.0)].iloc[0]
                table_d_rows.append({
                    "Universe": u,
                    "Alpha Set": s,
                    "Method": m,
                    "Gross Sharpe": round(g["Net Sharpe"], 3),
                    "Net Sharpe": round(n["Net Sharpe"], 3),
                    "Sharpe Delta": round(n["Net Sharpe"] - g["Net Sharpe"], 3),
                    "Gross Annualized Return": round(g["Annualized Return"], 4),
                    "Net Annualized Return": round(n["Annualized Return"], 4),
                    "Annualized Return Drag": round(g["Annualized Return"] - n["Annualized Return"], 4),
                    "Gross Return": round(g["Net Return"], 4),
                    "Net Return": round(n["Net Return"], 4),
                    "Cumulative Cost": round(n["Cumulative Cost"], 4),
                    "Daily Turnover": round(n["Daily Turnover"], 2),
                    "Gross Margin (bps)": round(g["Margin (bps)"], 2),
                    "Net Margin (bps)": round(n["Margin (bps)"], 2),
                    "Margin Delta (bps)": round(g["Margin (bps)"] - n["Margin (bps)"], 2),
                })
    pd.DataFrame(table_d_rows).to_csv(TABLES_DIR / "table_D_cost_impact.csv", index=False)
    logger.info("Saved Table D")

    # Table E: MVO Weight Diagnostics
    table_e_rows = []
    for u in UNIVERSES:
        diag_path = MVO_3BPS_DIR / Path(f"{u}/optimization_diagnostics.json")
        with open(diag_path, "r", encoding="utf-8") as f:
            diag_json = json.load(f)
        for k, name in [("pool_diagnostics", "Alpha Pool"), ("qual_diagnostics", "Qualified Alphas")]:
            d = diag_json[k]
            table_e_rows.append({
                "Universe": u,
                "Alpha Set": name,
                "Rebalances": d["total_rebalances"],
                "Mean N_eff": round(d["mean_neff"], 2),
                "Min N_eff": round(d["min_neff"], 2),
                "Max N_eff": round(d["max_neff"], 2),
                "Mean Max Weight": round(d["mean_max_weight"], 4),
                "Max Weight Observed": round(d["max_weight_observed"], 4),
                "Mean Active Alphas": round(d["mean_active_alphas"], 1),
                "Mean Shrinkage Intensity (delta*)": round(d["mean_shrinkage"], 4),
                "Mean Condition Number": round(d["mean_condition_number"], 2),
                "Failures Count": d["failures_count"],
                "Fallback Count": d["fallback_count"],
                "Fallback Rate": f"{d['fallback_rate']:.1%}",
            })
    pd.DataFrame(table_e_rows).to_csv(TABLES_DIR / "table_E_mvo_weight_diagnostics.csv", index=False)
    logger.info("Saved Table E")

    # Table F: Method-Level Comparison
    table_f_rows = []
    for u in UNIVERSES:
        u_df = metrics_df[metrics_df["Universe"] == u]
        for s in ["Alpha Pool", "Qualified Alphas"]:
            for cost in [0.0, 3.0]:
                ew = u_df[(u_df["Alpha Set"] == s) & (u_df["Method"] == "Equal Weight") & (u_df["Cost (bps)"] == cost)].iloc[0]
                mvo = u_df[(u_df["Alpha Set"] == s) & (u_df["Method"] == "MVO") & (u_df["Cost (bps)"] == cost)].iloc[0]
                table_f_rows.append({
                    "Universe": u,
                    "Alpha Set": s,
                    "Cost Scenario": f"{cost:.1f} bps",
                    "EW Sharpe": round(ew["Net Sharpe"], 3),
                    "MVO Sharpe": round(mvo["Net Sharpe"], 3),
                    "Sharpe Delta (MVO - EW)": round(mvo["Net Sharpe"] - ew["Net Sharpe"], 3),
                    "EW Annualized Return": round(ew["Annualized Return"], 4),
                    "MVO Annualized Return": round(mvo["Annualized Return"], 4),
                    "Annualized Return Delta (MVO - EW)": round(mvo["Annualized Return"] - ew["Annualized Return"], 4),
                    "EW MaxDD": round(ew["MaxDD"], 4),
                    "MVO MaxDD": round(mvo["MaxDD"], 4),
                    "MaxDD Delta (MVO - EW)": round(mvo["MaxDD"] - ew["MaxDD"], 4),
                    "EW Annual Vol": round(ew["Annual Vol"], 4),
                    "MVO Annual Vol": round(mvo["Annual Vol"], 4),
                    "Vol Delta (MVO - EW)": round(mvo["Annual Vol"] - ew["Annual Vol"], 4),
                    "EW Daily Turnover": round(ew["Daily Turnover"], 2),
                    "MVO Daily Turnover": round(mvo["Daily Turnover"], 2),
                    "Turnover Delta (MVO - EW)": round(mvo["Daily Turnover"] - ew["Daily Turnover"], 2),
                    "EW Margin (bps)": round(ew["Margin (bps)"], 2),
                    "MVO Margin (bps)": round(mvo["Margin (bps)"], 2),
                    "Margin Delta (MVO - EW)": round(mvo["Margin (bps)"] - ew["Margin (bps)"], 2),
                })
    pd.DataFrame(table_f_rows).to_csv(TABLES_DIR / "table_F_method_comparison.csv", index=False)
    logger.info("Saved Table F")

    # -------------------------------------------------------------
    # 14 CHARTS USING MATPLOTLIB
    # -------------------------------------------------------------

    # Chart 1: Cumulative Equity Curves
    logger.info("Generating Chart 1...")
    fig, axes = plt.subplots(2, 1, figsize=(14, 10), sharex=True)
    eq_curves = {c: 1.0 + ret_u20[c].cumsum() for c in ret_u20.columns}
    axes[0].plot(ret_u20.index, eq_curves["Pool — Equal Weight (0.0 bps)"], label=_legend("EW — 0.0 bps", ret_u20["Pool — Equal Weight (0.0 bps)"]), color="#1f77b4", lw=2.0)
    axes[0].plot(ret_u20.index, eq_curves["Pool — MVO (0.0 bps)"], label=_legend("MVO — 0.0 bps", ret_u20["Pool — MVO (0.0 bps)"]), color="#17becf", lw=2.0)
    axes[0].plot(ret_u20.index, eq_curves["Pool — Equal Weight (3.0 bps)"], label=_legend("EW — 3.0 bps", ret_u20["Pool — Equal Weight (3.0 bps)"]), color="#1f77b4", ls="--", lw=1.8)
    axes[0].plot(ret_u20.index, eq_curves["Pool — MVO (3.0 bps)"], label=_legend("MVO — 3.0 bps", ret_u20["Pool — MVO (3.0 bps)"]), color="#17becf", ls="--", lw=1.8)
    axes[0].axhline(1.0, color="#888888", ls=":", lw=1)
    axes[0].set_title("Full Alpha Pool (N=87) — Cumulative Equity Curves (Universe20)", fontweight="bold")
    axes[0].set_ylabel("Normalized Equity (Base = 1.0)")
    axes[0].grid(True)
    axes[0].legend(loc="upper left", framealpha=0.9)

    axes[1].plot(ret_u20.index, eq_curves["Qual — Equal Weight (0.0 bps)"], label=_legend("EW — 0.0 bps", ret_u20["Qual — Equal Weight (0.0 bps)"]), color="#2ca02c", lw=2.0)
    axes[1].plot(ret_u20.index, eq_curves["Qual — MVO (0.0 bps)"], label=_legend("MVO — 0.0 bps", ret_u20["Qual — MVO (0.0 bps)"]), color="#ff7f0e", lw=2.0)
    axes[1].plot(ret_u20.index, eq_curves["Qual — Equal Weight (3.0 bps)"], label=_legend("EW — 3.0 bps", ret_u20["Qual — Equal Weight (3.0 bps)"]), color="#2ca02c", ls="--", lw=1.8)
    axes[1].plot(ret_u20.index, eq_curves["Qual — MVO (3.0 bps)"], label=_legend("MVO — 3.0 bps", ret_u20["Qual — MVO (3.0 bps)"]), color="#ff7f0e", ls="--", lw=1.8)
    axes[1].axhline(1.0, color="#888888", ls=":", lw=1)
    axes[1].set_title("Qualified Alpha Subset (N=15) — Cumulative Equity Curves (Universe20)", fontweight="bold")
    axes[1].set_ylabel("Normalized Equity (Base = 1.0)")
    axes[1].set_xlabel("Test Period Date (2026-04-01 to 2026-09-29)")
    axes[1].grid(True)
    axes[1].legend(loc="upper left", framealpha=0.9)

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart01_cumulative_equity.png", dpi=200)
    plt.close(fig)

    # Chart 2: IS vs OOS Sharpe Ratio
    logger.info("Generating Chart 2...")
    fig, axes = plt.subplots(1, 2, figsize=(15, 6))
    
    # Subplot A: Boxplot of Individual Alpha IS Sharpe
    box_data = []
    box_labels = []
    for u in UNIVERSES:
        sub = rebacktest_df[rebacktest_df["universe"].str.contains(u)]
        box_data.append(sub[sub["new_is_qualified"] == False]["new_is_sharpe"].dropna().values)
        box_labels.append(f"{u}\nUnqual")
        box_data.append(sub[sub["new_is_qualified"] == True]["new_is_sharpe"].dropna().values)
        box_labels.append(f"{u}\nQual")
    
    bp = axes[0].boxplot(box_data, tick_labels=box_labels, patch_artist=True)
    for i, patch in enumerate(bp["boxes"]):
        patch.set_facecolor("#1f77b4" if i % 2 == 1 else "#aec7e8")
    axes[0].axhline(1.0, color="red", ls="--", lw=1, label="Hurdle (SR=1.0)")
    axes[0].set_title("Component-Alpha In-Sample (IS) Sharpe Distributions", fontweight="bold")
    axes[0].set_ylabel("In-Sample Annualized Sharpe")
    axes[0].grid(True)
    axes[0].legend(loc="upper left")

    # Subplot B: Grouped Bar Chart of Qualified Portfolio OOS Sharpe
    q_df = metrics_df[metrics_df["Alpha Set"] == "Qualified Alphas"]
    x = np.arange(len(UNIVERSES))
    width = 0.2
    configs = [("Equal Weight", 0.0, "#2ca02c", "EW (0.0 bps)"),
               ("MVO", 0.0, "#ff7f0e", "MVO (0.0 bps)"),
               ("Equal Weight", 3.0, "#98df8a", "EW (3.0 bps)"),
               ("MVO", 3.0, "#ffbb78", "MVO (3.0 bps)")]
    
    for i, (m, c, color, lbl) in enumerate(configs):
        vals = [q_df[(q_df["Universe"] == u) & (q_df["Method"] == m) & (q_df["Cost (bps)"] == c)]["Net Sharpe"].values[0] for u in UNIVERSES]
        axes[1].bar(x + i * width - 1.5 * width, vals, width, label=lbl, color=color, edgecolor="black", lw=0.5)
    
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(UNIVERSES)
    axes[1].axhline(0.0, color="black", lw=1)
    axes[1].set_title("Qualified Portfolio Realized Test Period Sharpe Ratios", fontweight="bold")
    axes[1].set_ylabel("Test Period Sharpe Ratio")
    axes[1].set_xlabel("Universe")
    axes[1].grid(True)
    axes[1].legend(loc="upper left")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart02_is_vs_oos_sharpe.png", dpi=200)
    plt.close(fig)

    # Chart 3: IS vs OOS Annualized Return
    logger.info("Generating Chart 3...")
    fig, axes = plt.subplots(1, 2, figsize=(15, 6))

    # Subplot A: Mean IS CAGR for Component Alphas
    x = np.arange(len(UNIVERSES))
    width = 0.35
    is_cagr_pool = [rebacktest_df[rebacktest_df["universe"].str.contains(u)].pipe(lambda x: (x["new_is_total_return"] / x["new_is_periods"] * PPY).mean()) for u in UNIVERSES]
    is_cagr_qual = [rebacktest_df[rebacktest_df["universe"].str.contains(u) & (rebacktest_df["new_is_qualified"] == True)].pipe(lambda x: (x["new_is_total_return"] / x["new_is_periods"] * PPY).mean()) for u in UNIVERSES]
    axes[0].bar(x - width/2, is_cagr_pool, width, label="All Pool Alphas", color="#1f77b4", edgecolor="black", lw=0.5)
    axes[0].bar(x + width/2, is_cagr_qual, width, label="Qualified Alphas", color="#2ca02c", edgecolor="black", lw=0.5)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(UNIVERSES)
    axes[0].set_title("Component-Alpha Mean IS Annualized Return (2022–2026)", fontweight="bold")
    axes[0].set_ylabel("Annualized Return (mean × 8760)")
    axes[0].grid(True)
    axes[0].legend(loc="upper left")

    # Subplot B: Qualified Portfolio OOS CAGR
    width = 0.2
    for i, (m, c, color, lbl) in enumerate(configs):
        vals = [q_df[(q_df["Universe"] == u) & (q_df["Method"] == m) & (q_df["Cost (bps)"] == c)]["Annualized Return"].values[0] for u in UNIVERSES]
        axes[1].bar(x + i * width - 1.5 * width, vals, width, label=lbl, color=color, edgecolor="black", lw=0.5)
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(UNIVERSES)
    axes[1].axhline(0.0, color="black", lw=1)
    axes[1].set_title("Qualified Portfolio Test Period Annualized Return (Gross vs Net)", fontweight="bold")
    axes[1].set_ylabel("Test Period Annualized Return")
    axes[1].grid(True)
    axes[1].legend(loc="upper left")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart03_is_vs_oos_cagr.png", dpi=200)
    plt.close(fig)

    # Chart 4: Drawdown Curves
    logger.info("Generating Chart 4...")
    fig, axes = plt.subplots(2, 1, figsize=(14, 9), sharex=True)

    for col, color, ls in [
        ("Pool — Equal Weight (0.0 bps)", "#1f77b4", "-"),
        ("Pool — MVO (0.0 bps)", "#17becf", "-"),
        ("Pool — Equal Weight (3.0 bps)", "#1f77b4", "--"),
        ("Pool — MVO (3.0 bps)", "#17becf", "--"),
    ]:
        eq = eq_curves[col]
        dd = qm.drawdown_from_equity(eq)
        axes[0].plot(ret_u20.index, dd, label=f"{col} (MaxDD {abs(dd.min()):.3f})", color=color, ls=ls)
    axes[0].set_title("Full Alpha Pool Drawdowns (Universe20)", fontweight="bold")
    axes[0].set_ylabel("Drawdown")
    axes[0].grid(True)
    axes[0].legend(loc="lower left")

    for col, color, ls in [
        ("Qual — Equal Weight (0.0 bps)", "#2ca02c", "-"),
        ("Qual — MVO (0.0 bps)", "#ff7f0e", "-"),
        ("Qual — Equal Weight (3.0 bps)", "#2ca02c", "--"),
        ("Qual — MVO (3.0 bps)", "#ff7f0e", "--"),
    ]:
        eq = eq_curves[col]
        dd = qm.drawdown_from_equity(eq)
        axes[1].plot(ret_u20.index, dd, label=f"{col} (MaxDD {abs(dd.min()):.3f})", color=color, ls=ls)
    axes[1].set_title("Qualified Alpha Subset Drawdowns (Universe20)", fontweight="bold")
    axes[1].set_ylabel("Drawdown")
    axes[1].set_xlabel("Test Period Date")
    axes[1].grid(True)
    axes[1].legend(loc="lower left")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart04_drawdown_curves.png", dpi=200)
    plt.close(fig)

    # Chart 5: Rolling Sharpe Ratio
    logger.info("Generating Chart 5...")
    fig, axes = plt.subplots(2, 1, figsize=(14, 9), sharex=True)
    window = 720

    def rolling_sharpe(s, w=720):
        return qm.rolling_sharpe(s, w, PPY)

    for col, color, ls in [
        ("Pool — Equal Weight (0.0 bps)", "#1f77b4", "-"),
        ("Pool — MVO (0.0 bps)", "#17becf", "-"),
        ("Pool — Equal Weight (3.0 bps)", "#1f77b4", "--"),
        ("Pool — MVO (3.0 bps)", "#17becf", "--"),
    ]:
        rs = rolling_sharpe(ret_u20[col], window)
        axes[0].plot(ret_u20.index, rs, label=col, color=color, ls=ls)
    axes[0].axhline(0.0, color="black", ls=":", lw=1)
    axes[0].set_title("Full Alpha Pool — Rolling 30-Day Sharpe Ratio (Universe20)", fontweight="bold")
    axes[0].set_ylabel("Annualized Sharpe (720h)")
    axes[0].grid(True)
    axes[0].legend(loc="upper right")

    for col, color, ls in [
        ("Qual — Equal Weight (0.0 bps)", "#2ca02c", "-"),
        ("Qual — MVO (0.0 bps)", "#ff7f0e", "-"),
        ("Qual — Equal Weight (3.0 bps)", "#2ca02c", "--"),
        ("Qual — MVO (3.0 bps)", "#ff7f0e", "--"),
    ]:
        rs = rolling_sharpe(ret_u20[col], window)
        axes[1].plot(ret_u20.index, rs, label=col, color=color, ls=ls)
    axes[1].axhline(0.0, color="black", ls=":", lw=1)
    axes[1].set_title("Qualified Alpha Subset — Rolling 30-Day Sharpe Ratio (Universe20)", fontweight="bold")
    axes[1].set_ylabel("Annualized Sharpe (720h)")
    axes[1].set_xlabel("Date")
    axes[1].grid(True)
    axes[1].legend(loc="upper right")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart05_rolling_sharpe.png", dpi=200)
    plt.close(fig)

    # Chart 6: Rolling Volatility
    logger.info("Generating Chart 6...")
    fig, axes = plt.subplots(2, 1, figsize=(14, 9), sharex=True)

    def rolling_vol(s, w=720):
        return qm.rolling_volatility(s, w, PPY)

    for col, color, ls in [
        ("Pool — Equal Weight (0.0 bps)", "#1f77b4", "-"),
        ("Pool — MVO (0.0 bps)", "#17becf", "-"),
    ]:
        rv = rolling_vol(ret_u20[col], window)
        axes[0].plot(ret_u20.index, rv, label=col, color=color, ls=ls)
    axes[0].set_title("Full Alpha Pool — Rolling 30-Day Annualized Volatility (Universe20)", fontweight="bold")
    axes[0].set_ylabel("Annual Volatility")
    axes[0].grid(True)
    axes[0].legend(loc="upper right")

    for col, color, ls in [
        ("Qual — Equal Weight (0.0 bps)", "#2ca02c", "-"),
        ("Qual — MVO (0.0 bps)", "#ff7f0e", "-"),
    ]:
        rv = rolling_vol(ret_u20[col], window)
        axes[1].plot(ret_u20.index, rv, label=col, color=color, ls=ls)
    axes[1].set_title("Qualified Alpha Subset — Rolling 30-Day Annualized Volatility (Universe20)", fontweight="bold")
    axes[1].set_ylabel("Annual Volatility")
    axes[1].set_xlabel("Date")
    axes[1].grid(True)
    axes[1].legend(loc="upper right")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart06_rolling_volatility.png", dpi=200)
    plt.close(fig)

    # Chart 7: Turnover and Transaction Cost Comparison
    logger.info("Generating Chart 7...")
    fig, (ax_to, ax_cost) = plt.subplots(1, 2, figsize=(15, 6))
    cost_df = metrics_df[metrics_df["Cost (bps)"] == 3.0]
    
    x = np.arange(len(UNIVERSES))
    width = 0.2
    c_labels = [
        ("Alpha Pool", "Equal Weight", "#1f77b4", "Pool EW"),
        ("Alpha Pool", "MVO", "#17becf", "Pool MVO"),
        ("Qualified Alphas", "Equal Weight", "#2ca02c", "Qual EW"),
        ("Qualified Alphas", "MVO", "#ff7f0e", "Qual MVO"),
    ]
    for i, (aset, m, color, lbl) in enumerate(c_labels):
        to_vals = [cost_df[(cost_df["Universe"] == u) & (cost_df["Alpha Set"] == aset) & (cost_df["Method"] == m)]["Daily Turnover"].values[0] for u in UNIVERSES]
        cost_vals = [cost_df[(cost_df["Universe"] == u) & (cost_df["Alpha Set"] == aset) & (cost_df["Method"] == m)]["Cumulative Cost"].values[0] for u in UNIVERSES]
        ax_to.bar(x + i*width - 1.5*width, to_vals, width, label=lbl, color=color, edgecolor="black", lw=0.5)
        ax_cost.bar(x + i*width - 1.5*width, cost_vals, width, label=lbl, color=color, edgecolor="black", lw=0.5)

    ax_to.set_xticks(x)
    ax_to.set_xticklabels(UNIVERSES)
    ax_to.set_title("Average Daily Portfolio Turnover", fontweight="bold")
    ax_to.set_ylabel("Daily Turnover (x Capital)")
    ax_to.grid(True)
    ax_to.legend(loc="upper left")

    ax_cost.set_xticks(x)
    ax_cost.set_xticklabels(UNIVERSES)
    ax_cost.set_title("Cumulative Transaction Cost Drag (3.0 bps round-trip)", fontweight="bold")
    ax_cost.set_ylabel("Cumulative Cost (Fraction of Portfolio)")
    ax_cost.grid(True)
    ax_cost.legend(loc="upper left")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart07_turnover_cost_comparison.png", dpi=200)
    plt.close(fig)

    # Chart 8: MVO Alpha Weight Distribution
    logger.info("Generating Chart 8...")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6))
    final_wp = wp_u20.iloc[-1].sort_values(ascending=False)
    final_wq = wq_u20.iloc[-1].sort_values(ascending=False)

    ax1.bar(range(len(final_wp)), final_wp.values, color="#17becf", alpha=0.85, edgecolor="black", lw=0.3)
    ax1.axhline(0.25, color="red", ls="--", label="Max Weight Cap (25.0%)")
    ax1.axhline(1.0 / len(final_wp), color="black", ls=":", label=f"Equal Weight Baseline ({1.0/len(final_wp):.2%})")
    ax1.set_title(f"Full Pool MVO Final Weight Distribution (N={len(final_wp)}, Universe20)", fontweight="bold")
    ax1.set_ylabel("Allocation Weight")
    ax1.set_xlabel("Alphas Ranked by Weight")
    ax1.grid(True)
    ax1.legend(loc="upper right")

    ax2.bar(range(len(final_wq)), final_wq.values, color="#ff7f0e", alpha=0.85, edgecolor="black", lw=0.5)
    ax2.axhline(0.25, color="red", ls="--", label="Max Weight Cap (25.0%)")
    ax2.axhline(1.0 / len(final_wq), color="black", ls=":", label=f"Equal Weight Baseline ({1.0/len(final_wq):.2%})")
    ax2.set_xticks(range(len(final_wq)))
    ax2.set_xticklabels([aid[:6] for aid in final_wq.index], rotation=45, ha="right")
    ax2.set_title(f"Qualified MVO Final Weight Distribution (N={len(final_wq)}, Universe20)", fontweight="bold")
    ax2.set_ylabel("Allocation Weight")
    ax2.set_xlabel("Alpha Identifier Prefix")
    ax2.grid(True)
    ax2.legend(loc="upper right")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart08_alpha_weight_distribution.png", dpi=200)
    plt.close(fig)

    # Chart 9: MVO Weight Evolution Heatmap
    logger.info("Generating Chart 9...")
    rebal_idx = np.arange(0, len(wq_u20), 168)
    weekly_wq = wq_u20.iloc[rebal_idx]
    
    fig, ax = plt.subplots(figsize=(14, 8))
    cax = ax.imshow(weekly_wq.T.values, cmap="YlOrRd", aspect="auto", vmin=0.0, vmax=0.25)
    cbar = fig.colorbar(cax, ax=ax, label="MVO Weight a_i(t)")

    xtick_labels = [weekly_wq.index[i].strftime("%m-%d") for i in range(len(weekly_wq))]
    ax.set_xticks(range(len(weekly_wq)))
    ax.set_xticklabels(xtick_labels, rotation=45, ha="right")
    ax.set_yticks(range(len(weekly_wq.columns)))
    ax.set_yticklabels([aid[:8] for aid in weekly_wq.columns])
    ax.set_title("Qualified MVO Alpha Weight Evolution Across 26 Weekly Rebalances (Universe20)", fontweight="bold")
    ax.set_xlabel("Rebalance Date (2026 MM-DD)")
    ax.set_ylabel("Alpha Identifier (Prefix)")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart09_weight_evolution_heatmap.png", dpi=200)
    plt.close(fig)

    # Chart 10: Effective Number of Alphas (N_eff)
    logger.info("Generating Chart 10...")
    neff_pool = 1.0 / np.sum(wp_u20.values**2, axis=1)
    neff_qual = 1.0 / np.sum(wq_u20.values**2, axis=1)

    fig, ax = plt.subplots(figsize=(14, 6))
    ax.plot(wp_u20.index, neff_pool, label=f"Full Pool MVO (Mean N_eff = {np.mean(neff_pool):.1f})", color="#17becf", lw=2)
    ax.plot(wq_u20.index, neff_qual, label=f"Qualified MVO (Mean N_eff = {np.mean(neff_qual):.1f})", color="#ff7f0e", lw=2)
    ax.axhline(87.0, color="#17becf", ls="--", alpha=0.7, label="Full Pool Max Theoretical (N=87)")
    ax.axhline(15.0, color="#ff7f0e", ls="--", alpha=0.7, label="Qualified Max Theoretical (N=15)")
    ax.axhline(4.0, color="red", ls=":", lw=1.5, label="Cap-Bound Minimum N_eff (4 alphas at 25%)")
    
    ax.set_title("Effective Number of Alphas N_eff,t = 1 / sum(a_i^2) Through Time (Universe20)", fontweight="bold")
    ax.set_ylabel("Effective Number of Alphas (N_eff)")
    ax.set_xlabel("Date")
    ax.grid(True)
    ax.legend(loc="upper right", framealpha=0.9)

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart10_effective_alphas_neff.png", dpi=200)
    plt.close(fig)

    # Chart 11: Return Distribution
    logger.info("Generating Chart 11...")
    fig, axes = plt.subplots(1, 2, figsize=(15, 6))
    bins = np.linspace(-0.06, 0.06, 80)

    axes[0].hist(ret_u20["Pool — Equal Weight (0.0 bps)"], bins=bins, alpha=0.5, label="Pool EW", color="#1f77b4", density=True)
    axes[0].hist(ret_u20["Pool — MVO (0.0 bps)"], bins=bins, alpha=0.5, label="Pool MVO", color="#17becf", density=True)
    axes[0].set_title("Full Alpha Pool Hourly Return Distribution (Universe20)", fontweight="bold")
    axes[0].set_xlabel("Hourly Period Return")
    axes[0].set_ylabel("Empirical Density")
    axes[0].grid(True)
    axes[0].legend(loc="upper left")

    axes[1].hist(ret_u20["Qual — Equal Weight (0.0 bps)"], bins=bins, alpha=0.5, label="Qual EW", color="#2ca02c", density=True)
    axes[1].hist(ret_u20["Qual — MVO (0.0 bps)"], bins=bins, alpha=0.5, label="Qual MVO", color="#ff7f0e", density=True)
    axes[1].set_title("Qualified Alpha Subset Hourly Return Distribution (Universe20)", fontweight="bold")
    axes[1].set_xlabel("Hourly Period Return")
    axes[1].set_ylabel("Empirical Density")
    axes[1].grid(True)
    axes[1].legend(loc="upper left")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart11_return_distribution.png", dpi=200)
    plt.close(fig)

    # Chart 12: Risk–Return Scatter Plot
    logger.info("Generating Chart 12...")
    fig, ax = plt.subplots(figsize=(13, 8))
    vols = np.linspace(0.1, 1.2, 100)
    for sr in [0.0, 1.0, 2.0, 4.0, 8.0]:
        ax.plot(vols, sr * vols, ":", color="#aaaaaa", lw=1)
        ax.text(1.12, sr * 1.12, f"SR={sr:.1f}", color="#888888", fontsize=8)

    markers = {"Universe20": "o", "Universe50": "s", "Universe80": "^", "Universe100": "D"}
    colors = {
        ("Alpha Pool", "Equal Weight"): "#1f77b4",
        ("Alpha Pool", "MVO"): "#17becf",
        ("Qualified Alphas", "Equal Weight"): "#2ca02c",
        ("Qualified Alphas", "MVO"): "#ff7f0e",
    }

    for _, row in metrics_df.iterrows():
        c = colors[(row["Alpha Set"], row["Method"])]
        m = markers[row["Universe"]]
        alpha_val = 1.0 if row["Cost (bps)"] == 0.0 else 0.5
        edge_c = "black" if row["Cost (bps)"] == 3.0 else c
        ax.scatter(row["Annual Vol"], row["Annualized Return"], color=c, marker=m, s=120, alpha=alpha_val, edgecolors=edge_c, lw=1.5)
        short_label = f"{row['Universe'][:3]}:{row['Method'][:2]}:{row['Alpha Set'][:4]}:{int(row['Cost (bps)'])}b"
        ax.annotate(short_label, (row["Annual Vol"], row["Annualized Return"]), textcoords="offset points", xytext=(4, 4), fontsize=7.5, alpha=0.9)

    ax.set_title("Risk–Return Landscape Across Universes and Configurations", fontweight="bold")
    ax.set_xlabel("Annualized Volatility")
    ax.set_ylabel("Annualized Return (mean × 8760)")
    ax.set_xlim(0.15, 1.1)
    ax.set_ylim(-0.8, 7.5)
    ax.grid(True)

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart12_risk_return_scatter.png", dpi=200)
    plt.close(fig)

    # Chart 13: Performance Difference (MVO minus EW)
    logger.info("Generating Chart 13...")
    fig, axes = plt.subplots(2, 2, figsize=(15, 10))
    comp_df = pd.read_csv(TABLES_DIR / "table_F_method_comparison.csv")
    x = np.arange(len(UNIVERSES))
    width = 0.2

    # Scenarios for comparison: Pool 0bps, Pool 3bps, Qual 0bps, Qual 3bps
    scenarios = [
        ("Alpha Pool", "0.0 bps", "#17becf", "Pool (0 bps)"),
        ("Alpha Pool", "3.0 bps", "#1f77b4", "Pool (3 bps)"),
        ("Qualified Alphas", "0.0 bps", "#ff7f0e", "Qual (0 bps)"),
        ("Qualified Alphas", "3.0 bps", "#d62728", "Qual (3 bps)"),
    ]

    for i, (aset, cost, color, lbl) in enumerate(scenarios):
        sr_diff = [comp_df[(comp_df["Universe"] == u) & (comp_df["Alpha Set"] == aset) & (comp_df["Cost Scenario"] == cost)]["Sharpe Delta (MVO - EW)"].values[0] for u in UNIVERSES]
        cagr_diff = [comp_df[(comp_df["Universe"] == u) & (comp_df["Alpha Set"] == aset) & (comp_df["Cost Scenario"] == cost)]["Annualized Return Delta (MVO - EW)"].values[0] for u in UNIVERSES]
        mdd_diff = [comp_df[(comp_df["Universe"] == u) & (comp_df["Alpha Set"] == aset) & (comp_df["Cost Scenario"] == cost)]["MaxDD Delta (MVO - EW)"].values[0] for u in UNIVERSES]
        to_diff = [comp_df[(comp_df["Universe"] == u) & (comp_df["Alpha Set"] == aset) & (comp_df["Cost Scenario"] == cost)]["Turnover Delta (MVO - EW)"].values[0] for u in UNIVERSES]

        axes[0, 0].bar(x + i*width - 1.5*width, sr_diff, width, label=lbl, color=color, edgecolor="black", lw=0.5)
        axes[0, 1].bar(x + i*width - 1.5*width, cagr_diff, width, label=lbl, color=color, edgecolor="black", lw=0.5)
        axes[1, 0].bar(x + i*width - 1.5*width, mdd_diff, width, label=lbl, color=color, edgecolor="black", lw=0.5)
        axes[1, 1].bar(x + i*width - 1.5*width, to_diff, width, label=lbl, color=color, edgecolor="black", lw=0.5)

    for ax, title, ylabel in [
        (axes[0, 0], "Sharpe Delta (MVO - EW) [>0 = MVO Better]", "Sharpe Delta"),
        (axes[0, 1], "Annualized Return Delta (MVO - EW) [>0 = MVO Better]", "Annualized Return Delta"),
        (axes[1, 0], "MaxDD Delta (MVO - EW) [<0 = MVO Better (Lower DD)]", "MaxDD Delta"),
        (axes[1, 1], "Daily Turnover Delta (MVO - EW) [<0 = MVO Better (Lower TO)]", "Turnover Delta (x Capital)"),
    ]:
        ax.set_xticks(x)
        ax.set_xticklabels(UNIVERSES)
        ax.axhline(0.0, color="black", lw=1)
        ax.set_title(title, fontweight="bold")
        ax.set_ylabel(ylabel)
        ax.grid(True)
        ax.legend(loc="best", fontsize=8)

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart13_performance_difference.png", dpi=200)
    plt.close(fig)

    # Chart 14: Correlation Matrix & Scree Plot
    logger.info("Generating Chart 14...")
    store = MatrixStore()
    pool_file = ALPHA_POOL_DIR / "Universe20_pool" / "alpha_pool.json"
    qual_file = ALPHA_POOL_DIR / "Universe20_pool" / "qualified_alphas.csv"
    meta, candidates = load_alpha_pool(pool_file)
    qual_df = pd.read_csv(qual_file)
    qual_ids = list(qual_df["alpha_id"])
    cand_map = {c.alpha_id: c for c in candidates}
    qual_candidates = [cand_map[aid] for aid in qual_ids]

    leaves = {("close", "last")}
    for c in qual_candidates:
        for n in c.node.walk():
            if isinstance(n, FeatureNode):
                leaves.add((n.name, n.aggregation))

    matrix_universe = meta.get("universe") or "Universe20_2021-2026"
    test_matrices = {}
    for feat, agg in leaves:
        test_matrices[f"{feat}:{agg}"] = store.load_universe_matrix(
            feat, matrix_universe, freq="1h", method=agg, start="2026-04-01", end="2026-09-29"
        )
    raw_close = store.load_matrix("close", freq="1h", method="last", start="2026-04-01", end="2026-09-29").reindex(columns=test_matrices["close:last"].columns)
    bar_returns = bar_returns_from_close(raw_close)
    executor = Executor(test_matrices, validate=False)
    
    alpha_rets_dict = {}
    for c in qual_candidates:
        p = executor.evaluate(c.node) * c.sign
        pos = to_positions(p)
        pnl, _ = _pnl_from_weights(pos, bar_returns, BacktestConfig(cost_bps=0.0))
        alpha_rets_dict[c.alpha_id] = pnl.fillna(0.0)
    
    alpha_rets_df = pd.DataFrame(alpha_rets_dict)
    corr_mat = alpha_rets_df.corr()
    short_labels = [aid[:8] for aid in corr_mat.columns]
    
    fig, (ax_corr, ax_eig) = plt.subplots(1, 2, figsize=(16, 7), gridspec_kw={"width_ratios": [1.4, 1]})
    
    cax = ax_corr.imshow(corr_mat.values, cmap="coolwarm", vmin=-0.4, vmax=0.6)
    fig.colorbar(cax, ax=ax_corr, label="Pearson Return Correlation")
    ax_corr.set_xticks(range(len(short_labels)))
    ax_corr.set_xticklabels(short_labels, rotation=45, ha="right")
    ax_corr.set_yticks(range(len(short_labels)))
    ax_corr.set_yticklabels(short_labels)
    
    # Annotate numbers
    for i in range(len(short_labels)):
        for j in range(len(short_labels)):
            val = corr_mat.iloc[i, j]
            color = "white" if abs(val) > 0.4 else "black"
            ax_corr.text(j, i, f"{val:.2f}", ha="center", va="center", color=color, fontsize=7)

    ax_corr.set_title("Qualified Component Alphas Return Correlation Matrix (Universe20)", fontweight="bold")

    eigvals = np.linalg.eigvalsh(corr_mat.values)
    eigvals = np.sort(eigvals)[::-1]
    explained_var = eigvals / np.sum(eigvals)
    cum_var = np.cumsum(explained_var)

    ax_eig.bar(range(1, len(eigvals) + 1), explained_var * 100, color="#1f77b4", alpha=0.8, edgecolor="black", lw=0.5, label="Individual % Explained")
    ax_eig.plot(range(1, len(eigvals) + 1), cum_var * 100, "ro-", lw=1.8, label="Cumulative % Explained")
    ax_eig.axhline(80, color="gray", ls="--", lw=1, label="80% Variance Hurdle")
    ax_eig.set_title("Component Alpha Return Scree Plot (Principal Components)", fontweight="bold")
    ax_eig.set_xlabel("Principal Component Index")
    ax_eig.set_ylabel("Variance Explained (%)")
    ax_eig.set_xticks(range(1, len(eigvals) + 1))
    ax_eig.grid(True)
    ax_eig.legend(loc="center right")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "chart14_alpha_correlation_matrix.png", dpi=200)
    plt.close(fig)
    logger.info("Saved Chart 14")

    logger.info("All 14 charts and tables generated successfully!")

if __name__ == "__main__":
    main()
