"""Complete 10-Chart Package Generator for H&S Final Research Synthesis.

Generates:
- Chart 1: Baseline vs Branch A v2 Performance Comparison (Multi-panel, single-lag)
- Chart 2: Holdout Compounded Portfolio Equity Curves (Single-lag, with Volume Heuristic)
- Chart 3: Underwater Portfolio Drawdown Profiles (Single-lag)
- Chart 4: Accepted vs Rejected Trade Return Distributions (Histogram & Boxplot)
- Chart 5: Accepted vs Rejected Cumulative Trade PnL (Index Sequence & Calendar Step)
- Chart 6: Transaction Cost Sensitivity (Trade-level 11.86 bps & Portfolio-level 15.14 bps Breakeven)
- Chart 7: Validation vs Holdout Performance Consistency
- Chart 8: CNN Score Distributions (Winners vs Losers, Locked Threshold Tau*=0.5259)
- Chart 9: CNN Discrimination Curves (ROC & Precision-Recall with Baselines)
- Chart 10: Statistical Uncertainty & Bootstrap Spread Distribution

Outputs:
- PNG (300 DPI) and Vector SVG in analysis/charts/ and paper/figures/
"""

from __future__ import annotations

import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

import shutil
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import matplotlib.ticker as ticker
from sklearn.metrics import roc_curve, precision_recall_curve, roc_auc_score, average_precision_score

PROJECT_ROOT = Path(__file__).resolve().parents[3]  # project root (pyproject.toml)
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from shared.paths import PATTCARDS_CHARTS_DIR, PATTCARDS_CHECKPOINT_DIR, PATTCARDS_CNN_LOG_DIR, PATTCARDS_DATASET_DIR, PATTCARDS_PAPER_FIG_DIR  # noqa: E402

from pattcards.market_data import MarketDataLoader
from pattcards.dataset.splits import T_HOLDOUT_START, T_HOLDOUT_END
from pattcards.cnn.inference import load_branch_a_model, predict_probabilities

CHARTS_DIR = PATTCARDS_CHARTS_DIR
CHARTS_DIR.mkdir(parents=True, exist_ok=True)
REPORTS_FIG_DIR = PATTCARDS_PAPER_FIG_DIR
REPORTS_FIG_DIR.mkdir(parents=True, exist_ok=True)

# Styling configuration
plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial", "Helvetica"]
plt.rcParams["axes.edgecolor"] = "#cccccc"
plt.rcParams["axes.linewidth"] = 0.8
plt.rcParams["grid.color"] = "#eeeeee"
plt.rcParams["grid.linestyle"] = "--"
plt.rcParams["grid.alpha"] = 0.7

COLOR_ACC = "#2ca02c"   # Emerald Green (Accepted)
COLOR_BASE = "#1f77b4"  # Steel Blue (Baseline)
COLOR_REJ = "#d62728"   # Crimson Red (Rejected)
COLOR_VOL = "#ff7f0e"   # Orange (Volume Heuristic)
COLOR_VAL = "#9467bd"   # Purple (Validation)
COLOR_GOLD = "#d4af37"  # Gold


def save_chart(fig, filename_base):
    png_path = CHARTS_DIR / f"{filename_base}.png"
    svg_path = CHARTS_DIR / f"{filename_base}.svg"
    fig.savefig(png_path, dpi=300, bbox_inches="tight")
    fig.savefig(svg_path, format="svg", bbox_inches="tight")
    # Also sync to reports figures directory
    shutil.copy(png_path, REPORTS_FIG_DIR / f"{filename_base}.png")
    print(f"Saved: {png_path.name} & copied to paper/figures/")
    plt.close(fig)


def compute_hourly_portfolio(trades_df: pd.DataFrame, close_mat: pd.DataFrame, cost_bps: float = 6.0, open_mat: pd.DataFrame = None):
    """Computes hourly portfolio marks under Variant (b) open execution (t+1 open)."""
    idx = close_mat.index
    symbols = [s for s in trades_df["symbol"].unique() if s in close_mat.columns]
    if not symbols:
        return pd.DataFrame({"net_pnl": pd.Series(0.0, index=idx), "equity": pd.Series(1.0, index=idx), "drawdown": pd.Series(0.0, index=idx), "held": pd.Series(0.0, index=idx)})

    raw_w = pd.DataFrame(0.0, index=idx, columns=symbols)
    asset_rets = close_mat[symbols].pct_change(fill_method=None).fillna(0.0).copy()

    for _, tr in trades_df.iterrows():
        sym = tr["symbol"]
        if sym not in raw_w.columns:
            continue
        e_t = tr["entry_time"]
        x_t = tr["exit_time"]
        dir_val = 1.0 if tr.get("pattern_type") == "IHS" else -1.0
        try:
            raw_w.loc[e_t:x_t, sym] = dir_val
            e_loc = idx.get_loc(e_t)
            x_loc = idx.get_loc(x_t)
            sym_col = asset_rets.columns.get_loc(sym)

            if open_mat is not None and sym in open_mat.columns:
                o_entry = open_mat.iloc[e_loc][sym]
            elif e_loc > 0:
                o_entry = close_mat.iloc[e_loc - 1][sym]
            else:
                o_entry = close_mat.iloc[e_loc][sym]

            exit_p = tr["exit_price"] if "exit_price" in tr else close_mat.iloc[x_loc][sym]

            if e_loc == x_loc:
                if o_entry > 0:
                    asset_rets.iloc[e_loc, sym_col] = (exit_p - o_entry) / o_entry
            else:
                if o_entry > 0:
                    c_entry = close_mat.iloc[e_loc][sym]
                    asset_rets.iloc[e_loc, sym_col] = (c_entry - o_entry) / o_entry
                if x_loc > 0:
                    prev_close = close_mat.iloc[x_loc - 1][sym]
                    if prev_close > 0:
                        asset_rets.iloc[x_loc, sym_col] = (exit_p - prev_close) / prev_close
        except Exception:
            pass

    gross_w = raw_w.abs().sum(axis=1)
    target_w = raw_w.div(gross_w.where(gross_w > 1e-12), axis=0).fillna(0.0)
    held = target_w.copy()

    turnover = (target_w - target_w.shift(1).fillna(0.0)).abs().sum(axis=1)
    fee = turnover * (cost_bps / 20000.0)
    pos_pnl = (held * asset_rets).sum(axis=1)
    net_pnl = (pos_pnl - fee).dropna()

    eq = (1.0 + net_pnl).cumprod()
    peak = eq.cummax()
    dd = (peak - eq) / peak.where(peak > 1e-12)

    return pd.DataFrame({"net_pnl": net_pnl, "equity": eq, "drawdown": dd, "held": held.abs().sum(axis=1)})


def main():
    print("=" * 80)
    print("GENERATING REVALIDATED 10-CHART PACKAGE")
    print("=" * 80)

    # 1. Load Market Data & Holdout Scored Trades
    loader = MarketDataLoader()
    o_mat, _, _, c_mat, _ = loader.load_ohlcv()
    c_holdout = c_mat.loc[T_HOLDOUT_START:T_HOLDOUT_END]
    o_holdout = o_mat.loc[T_HOLDOUT_START:T_HOLDOUT_END]

    trades_path = PATTCARDS_CNN_LOG_DIR / "holdout_scored_trades.parquet"
    trades = pd.read_parquet(trades_path)
    trades["break_time"] = pd.to_datetime(trades["break_time"], utc=True)
    trades["entry_time"] = pd.to_datetime(trades["entry_time"], utc=True)
    trades["exit_time"] = pd.to_datetime(trades["exit_time"], utc=True)

    # Load Holdout Features for Volume Heuristic
    ds = np.load(PATTCARDS_DATASET_DIR / "branch_a_universe20.npz")
    holdout_x = ds["holdout_x"]
    trades["vol_z"] = holdout_x[:, 6, -1]

    accepted = trades[trades["decision"] == "ACCEPTED"].copy().reset_index(drop=True)
    rejected = trades[trades["decision"] == "REJECTED"].copy().reset_index(drop=True)
    vol_filtered = trades[trades["vol_z"] > 0.0].copy().reset_index(drop=True)

    # Load Validation Data
    val_x = ds["val_x"]
    meta_val = pd.read_parquet(PATTCARDS_DATASET_DIR / "branch_a_universe20_meta_val.parquet")
    meta_val["entry_time"] = pd.to_datetime(meta_val["entry_time"], utc=True)
    meta_val["exit_time"] = pd.to_datetime(meta_val["exit_time"], utc=True)
    open_val_entries = [o_mat.loc[tr["entry_time"], tr["symbol"]] for _, tr in meta_val.iterrows()]
    meta_val["entry_price"] = open_val_entries
    dir_val_arr = np.where(meta_val["pattern_type"] == "IHS", 1.0, -1.0)
    meta_val["gross_return"] = dir_val_arr * (meta_val["exit_price"] - meta_val["entry_price"]) / meta_val["entry_price"]
    meta_val["net_return_6bps"] = meta_val["gross_return"] - 0.0006
    meta_val["is_win_6bps"] = meta_val["net_return_6bps"] > 0.0

    chk_path = PATTCARDS_CHECKPOINT_DIR / "branch_a_v2_lr3e-4_best.pt"
    model = load_branch_a_model(chk_path)
    val_probs = predict_probabilities(model, val_x)
    meta_val["cnn_score"] = val_probs
    val_accepted = meta_val[meta_val["cnn_score"] >= 0.5259].copy().reset_index(drop=True)

    # Compute Single-Lag Portfolio Series under Variant (b)
    df_base = compute_hourly_portfolio(trades, c_holdout, 6.0, open_mat=o_holdout)
    df_acc = compute_hourly_portfolio(accepted, c_holdout, 6.0, open_mat=o_holdout)
    df_rej = compute_hourly_portfolio(rejected, c_holdout, 6.0, open_mat=o_holdout)
    df_vol = compute_hourly_portfolio(vol_filtered, c_holdout, 6.0, open_mat=o_holdout)

    # =========================================================================
    # CHART 1: BASELINE VS BRANCH A v2 PERFORMANCE (MULTI-PANEL)
    # =========================================================================
    print("Generating Chart 1: Baseline vs Branch A v2 Performance Comparison...")
    fig, axes = plt.subplots(2, 3, figsize=(15, 8.5))
    
    metrics_data = [
        ("Win Rate (net 6 bps)", [42.05, 43.42], ["Baseline", "Branch A v2"], "%", axes[0, 0], [COLOR_BASE, COLOR_ACC], (35, 55)),
        ("Mean Net Trade Return", [-8.33, 20.57], ["Baseline", "Branch A v2"], "bps", axes[0, 1], [COLOR_BASE, COLOR_ACC], (-15, 28)),
        ("Profit Factor (6 bps)", [0.915, 1.220], ["Baseline", "Branch A v2"], "x", axes[0, 2], [COLOR_BASE, COLOR_ACC], (0.8, 1.35)),
        ("Portfolio Sharpe Ratio", [-0.466, 0.853], ["Baseline", "Branch A v2"], "", axes[1, 0], [COLOR_BASE, COLOR_ACC], (-0.7, 1.1)),
        ("Maximum Drawdown", [34.31, 23.24], ["Baseline", "Branch A v2"], "%", axes[1, 1], [COLOR_BASE, COLOR_ACC], (15, 40)),
        ("Portfolio Total Return", [-15.44, 13.41], ["Baseline", "Branch A v2"], "%", axes[1, 2], [COLOR_BASE, COLOR_ACC], (-20, 18)),
    ]

    for title, vals, labels, unit, ax, colors, ylim in metrics_data:
        bars = ax.bar(labels, vals, color=colors, width=0.55, edgecolor="black", linewidth=0.8)
        ax.set_title(title, fontsize=11, fontweight="bold", pad=8)
        ax.set_ylim(ylim)
        ax.grid(True, linestyle="--", alpha=0.5, axis="y")
        ax.axhline(0, color="black", linewidth=0.8, linestyle=":")
        for bar, val in zip(bars, vals):
            y_pos = bar.get_height()
            offset = 0.5 if y_pos >= 0 else -1.5
            sign = "+" if y_pos > 0 else ""
            fmt = f"{sign}{val:.2f}{unit}" if unit else f"{sign}{val:.3f}"
            ax.annotate(fmt, (bar.get_x() + bar.get_width() / 2, y_pos + offset),
                        ha="center", va="bottom" if y_pos >= 0 else "top", fontsize=9.5, fontweight="bold")

    fig.suptitle("Final Holdout Performance: Baseline Geometric Detector vs. Branch A v2 CNN Filter\n"
                 "(Single-Lag Execution at $t+1$H Open | Quarantined Holdout: 2026-04-01 to 2026-09-29 | Cost: 6.0 bps)",
                 fontsize=13, fontweight="bold", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    save_chart(fig, "chart1_baseline_vs_branch_a_v2")

    # =========================================================================
    # CHART 2: HOLDOUT PORTFOLIO EQUITY CURVES
    # =========================================================================
    print("Generating Chart 2: Holdout Portfolio Equity Curves...")
    fig, ax = plt.subplots(figsize=(13, 6.5))
    ax.plot(df_acc.index, df_acc["equity"], label="Branch A v2 Filtered (Accepted, N=76) [+13.41%, Sharpe 0.85]", color=COLOR_ACC, lw=2.4)
    ax.plot(df_vol.index, df_vol["equity"], label="Volume Heuristic Filter (vol_z > 0, N=113) [+2.79%, Sharpe 0.33]", color=COLOR_VOL, lw=2.0, ls="-.")
    ax.plot(df_base.index, df_base["equity"], label="Baseline H&S Detector (All Candidates, N=176) [-15.44%, Sharpe -0.47]", color=COLOR_BASE, lw=1.8)
    ax.plot(df_rej.index, df_rej["equity"], label="Branch A v2 Discarded (Rejected, N=100) [-24.21%, Sharpe -1.55]", color=COLOR_REJ, lw=1.6, ls="--")
    ax.axhline(1.0, color="#666666", ls=":", lw=1.2, label="Capital Parity ($1.00)")

    ax.fill_between(df_acc.index, 1.0, df_acc["equity"], where=(df_acc["equity"] >= 1.0), color=COLOR_ACC, alpha=0.08)
    ax.fill_between(df_base.index, 1.0, df_base["equity"], where=(df_base["equity"] < 1.0), color=COLOR_BASE, alpha=0.06)

    ax.set_title("Compounded Portfolio Equity Curves ($V_t / V_0$) on Final Holdout\n(Single-Lag Execution at $t+1$H Open | 6.0 bps Round-Trip Fee)", fontsize=13, fontweight="bold", pad=12)
    ax.set_ylabel("Portfolio Equity ($1.00 Base)", fontsize=11, fontweight="semibold")
    ax.yaxis.set_major_formatter(ticker.FormatStrFormatter("%.2f"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.legend(loc="upper left", frameon=True, facecolor="#ffffff", framealpha=0.95, fontsize=9.5)
    ax.grid(True, linestyle="--", alpha=0.5)

    ax.annotate("CNN Filtered: $1.134 (+13.41%)", xy=(df_acc.index[-1], df_acc["equity"].iloc[-1]),
                xytext=(df_acc.index[-1] - pd.Timedelta(days=40), df_acc["equity"].iloc[-1] + 0.03),
                arrowprops=dict(arrowstyle="->", color=COLOR_ACC, lw=1.5),
                fontsize=9.0, fontweight="bold", color=COLOR_ACC, bbox=dict(boxstyle="round,pad=0.3", fc="#ffffff", ec=COLOR_ACC))

    ax.annotate("Volume Filter: $1.028 (+2.79%)", xy=(df_vol.index[-1], df_vol["equity"].iloc[-1]),
                xytext=(df_vol.index[-1] - pd.Timedelta(days=40), df_vol["equity"].iloc[-1] + 0.05),
                arrowprops=dict(arrowstyle="->", color=COLOR_VOL, lw=1.5),
                fontsize=9.0, fontweight="bold", color=COLOR_VOL, bbox=dict(boxstyle="round,pad=0.3", fc="#ffffff", ec=COLOR_VOL))

    ax.annotate("Baseline: $0.846 (-15.44%)", xy=(df_base.index[-1], df_base["equity"].iloc[-1]),
                xytext=(df_base.index[-1] - pd.Timedelta(days=40), df_base["equity"].iloc[-1] - 0.05),
                arrowprops=dict(arrowstyle="->", color=COLOR_BASE, lw=1.5),
                fontsize=9.0, fontweight="bold", color=COLOR_BASE, bbox=dict(boxstyle="round,pad=0.3", fc="#ffffff", ec=COLOR_BASE))

    plt.tight_layout()
    save_chart(fig, "chart2_holdout_portfolio_equity")

    # =========================================================================
    # CHART 3: UNDERWATER DRAWDOWN CURVES
    # =========================================================================
    print("Generating Chart 3: Underwater Drawdown Curves...")
    fig, ax = plt.subplots(figsize=(13, 5.5))
    ax.plot(df_vol.index, -df_vol["drawdown"] * 100, label="Volume Heuristic (Max DD: 21.80%)", color=COLOR_VOL, lw=1.8, ls="-.")
    ax.plot(df_acc.index, -df_acc["drawdown"] * 100, label="Branch A v2 Accepted (Max DD: 23.24%)", color=COLOR_ACC, lw=2.0)
    ax.plot(df_rej.index, -df_rej["drawdown"] * 100, label="Branch A v2 Rejected (Max DD: 25.24%)", color=COLOR_REJ, lw=1.4, ls="--")
    ax.plot(df_base.index, -df_base["drawdown"] * 100, label="Baseline H&S Detector (Max DD: 34.31%)", color=COLOR_BASE, lw=1.6)
    ax.fill_between(df_acc.index, 0, -df_acc["drawdown"] * 100, color=COLOR_ACC, alpha=0.08)

    ax.axhline(0, color="black", lw=0.8)
    ax.set_title("Underwater Portfolio Drawdown Profile (%) Over Time (Single-Lag Execution)", fontsize=13, fontweight="bold", pad=12)
    ax.set_ylabel("Drawdown from Peak (%)", fontsize=11, fontweight="semibold")
    ax.set_ylim(-40, 2)
    ax.yaxis.set_major_formatter(ticker.PercentFormatter(xmax=100, decimals=0, symbol="%"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.legend(loc="lower left", frameon=True, facecolor="#ffffff", framealpha=0.95, fontsize=9.5)
    ax.grid(True, linestyle="--", alpha=0.5)

    plt.tight_layout()
    save_chart(fig, "chart3_underwater_drawdown")

    # =========================================================================
    # CHART 4: ACCEPTED VS REJECTED TRADE RETURN DISTRIBUTIONS
    # =========================================================================
    print("Generating Chart 4: Accepted vs Rejected Return Distributions...")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6.0), gridspec_kw={"width_ratios": [1.4, 1.0]})

    bins = np.linspace(-600, 600, 25)
    ax1.hist(accepted["net_return_6bps"] * 10000.0, bins=bins, alpha=0.6, color=COLOR_ACC, edgecolor="white", density=True, label="Accepted Trades (N=76, Mean +20.57 bps)")
    ax1.hist(rejected["net_return_6bps"] * 10000.0, bins=bins, alpha=0.5, color=COLOR_REJ, edgecolor="white", density=True, label="Rejected Trades (N=100, Mean -30.30 bps)")
    ax1.axvline(accepted["net_return_6bps"].mean() * 10000.0, color=COLOR_ACC, lw=2.2, label="Accepted Mean: +20.57 bps")
    ax1.axvline(rejected["net_return_6bps"].mean() * 10000.0, color=COLOR_REJ, lw=2.2, ls="--", label="Rejected Mean: -30.30 bps")
    ax1.axvline(0, color="black", lw=1.0, ls=":")

    ax1.set_title("Trade Net Return Probability Density", fontsize=12, fontweight="bold", pad=10)
    ax1.set_xlabel("Net Return per Trade (bps net 6.0 bps cost)", fontsize=11, fontweight="semibold")
    ax1.set_ylabel("Probability Density", fontsize=11, fontweight="semibold")
    ax1.legend(loc="upper right", frameon=True, facecolor="#ffffff", framealpha=0.95, fontsize=8.5)
    ax1.grid(True, linestyle="--", alpha=0.5)

    # Boxplot / Distribution
    data_boxes = [accepted["net_return_6bps"] * 10000.0, rejected["net_return_6bps"] * 10000.0, trades["net_return_6bps"] * 10000.0]
    box = ax2.boxplot(data_boxes, tick_labels=["Accepted\n(N=76)", "Rejected\n(N=100)", "Baseline\n(N=176)"],
                      patch_artist=True, showmeans=True, meanline=True)
    box_colors = [COLOR_ACC, COLOR_REJ, COLOR_BASE]
    for patch, col in zip(box["boxes"], box_colors):
        patch.set_facecolor(col)
        patch.set_alpha(0.6)
    for mean_line in box["means"]:
        mean_line.set_color("black")
        mean_line.set_linewidth(1.8)
    ax2.axhline(0, color="black", lw=1.0, ls=":")

    ax2.set_title("Trade Return Dispersion & Outliers", fontsize=12, fontweight="bold", pad=10)
    ax2.set_ylabel("Net Return (bps)", fontsize=11, fontweight="semibold")
    ax2.set_ylim(-800, 800)
    ax2.grid(True, linestyle="--", alpha=0.5)

    plt.tight_layout()
    save_chart(fig, "chart4_trade_return_distribution")

    # =========================================================================
    # CHART 5: CUMULATIVE TRADE PnL (INDEX SEQUENCE & CALENDAR STEP)
    # =========================================================================
    print("Generating Chart 5: Cumulative Trade PnL...")
    trades_s = trades.sort_values("entry_time").reset_index(drop=True)
    acc_s = accepted.sort_values("entry_time").reset_index(drop=True)
    rej_s = rejected.sort_values("entry_time").reset_index(drop=True)

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13, 8.5), gridspec_kw={"height_ratios": [1.8, 1.2]})

    # Top: Trade-Index Sequence
    ax1.plot(acc_s.index + 1, acc_s["net_return_6bps"].cumsum() * 10000.0, color=COLOR_ACC, lw=2.2, label="Accepted Cohort (N=76) [Total: +1,563.3 bps, Mean: +20.57 bps]")
    ax1.plot(trades_s.index + 1, trades_s["net_return_6bps"].cumsum() * 10000.0, color=COLOR_BASE, lw=1.8, label="Baseline Detector (N=176) [Total: -1,466.8 bps, Mean: -8.33 bps]")
    ax1.plot(rej_s.index + 1, rej_s["net_return_6bps"].cumsum() * 10000.0, color=COLOR_REJ, lw=1.8, ls="--", label="Rejected Cohort (N=100) [Total: -3,030.1 bps, Mean: -30.30 bps]")
    ax1.axhline(0, color="black", ls=":", lw=1.0)

    ax1.set_title("Trade-by-Trade Sequential Cumulative Net Return (bps net of 6.0 bps cost)\n(NOTE: Sequential trade index, not continuous funded portfolio equity)",
                  fontsize=12, fontweight="bold", pad=10)
    ax1.set_xlabel("Sequential Trade Index (per cohort)", fontsize=11, fontweight="semibold")
    ax1.set_ylabel("Cumulative Trade Return (bps)", fontsize=11, fontweight="semibold")
    ax1.legend(loc="upper left", frameon=True, facecolor="#ffffff", framealpha=0.95, fontsize=9.5)
    ax1.grid(True, linestyle="--", alpha=0.5)

    # Bottom: Calendar Step
    acc_time = acc_s.set_index("entry_time")["net_return_6bps"].cumsum() * 10000.0
    rej_time = rej_s.set_index("entry_time")["net_return_6bps"].cumsum() * 10000.0
    base_time = trades_s.set_index("entry_time")["net_return_6bps"].cumsum() * 10000.0

    ax2.step(acc_time.index, acc_time.values, where="post", color=COLOR_ACC, lw=1.8, label="Accepted (Calendar Bps)")
    ax2.step(base_time.index, base_time.values, where="post", color=COLOR_BASE, lw=1.5, label="Baseline (Calendar Bps)")
    ax2.step(rej_time.index, rej_time.values, where="post", color=COLOR_REJ, lw=1.5, ls="--", label="Rejected (Calendar Bps)")
    ax2.axhline(0, color="black", ls=":", lw=1.0)

    ax2.set_title("Calendar-Time Realization of Trade Net Returns (Post-Entry Timestamps)", fontsize=11, fontweight="semibold", pad=8)
    ax2.set_ylabel("Cumulative (bps)", fontsize=10, fontweight="semibold")
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax2.legend(loc="lower left", frameon=True, facecolor="#ffffff", framealpha=0.9, fontsize=9)
    ax2.grid(True, linestyle="--", alpha=0.5)

    plt.tight_layout()
    save_chart(fig, "chart5_cumulative_trade_pnl")

    # =========================================================================
    # CHART 6: TRANSACTION COST SENSITIVITY
    # =========================================================================
    print("Generating Chart 6: Transaction Cost Sensitivity...")
    cost_pts = [0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 12.0, 14.0, 16.0, 18.0, 20.0, 23.28, 26.57, 30.0]
    trade_means = [(26.5702 - c) for c in cost_pts]
    port_returns = [compute_hourly_portfolio(accepted, c_holdout, c, open_mat=o_holdout)["equity"].iloc[-1] - 1.0 for c in cost_pts]
    port_returns = [r * 100.0 for r in port_returns]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6.0))

    # Panel A: Trade Mean vs Cost
    ax1.plot(cost_pts, trade_means, color="#1f77b4", lw=2.4, marker="o", markersize=4, label=r"Trade Net Return: $\mathbb{E}[R] = 26.57 - \text{Cost}$")
    ax1.axhline(0, color="black", lw=1.0)
    ax1.axvline(26.57, color=COLOR_REJ, lw=1.8, ls="--", label="Trade Breakeven: 26.57 bps")
    ax1.axvline(6.0, color=COLOR_ACC, lw=1.8, ls=":", label="Reference Cost: 6.0 bps (+20.57 bps)")
    ax1.fill_between(cost_pts, 0, trade_means, where=np.array(cost_pts) <= 26.57, color=COLOR_ACC, alpha=0.15, label="Positive Trade Expectancy")
    ax1.fill_between(cost_pts, 0, trade_means, where=np.array(cost_pts) > 26.57, color=COLOR_REJ, alpha=0.15, label="Negative Trade Expectancy")

    ax1.set_title("Trade-Level Net Expectancy vs Round-Trip Fee", fontsize=12, fontweight="bold", pad=10)
    ax1.set_xlabel("Round-Trip Transaction Cost (bps)", fontsize=11, fontweight="semibold")
    ax1.set_ylabel("Expected Net Trade Return (bps)", fontsize=11, fontweight="semibold")
    ax1.set_xlim(0, 30)
    ax1.legend(loc="upper right", frameon=True, facecolor="#ffffff", framealpha=0.9, fontsize=8.5)
    ax1.grid(True, linestyle="--", alpha=0.5)

    # Panel B: Portfolio Total Return vs Cost
    ax2.plot(cost_pts, port_returns, color=COLOR_ACC, lw=2.4, marker="s", markersize=4, label="Compounded Portfolio Return (%)")
    ax2.axhline(0, color="black", lw=1.0)
    ax2.axvline(23.28, color=COLOR_REJ, lw=1.8, ls="--", label="Portfolio Breakeven: ~23.28 bps")
    ax2.axvline(6.0, color=COLOR_ACC, lw=1.8, ls=":", label="Reference: 6.0 bps (+13.41%)")
    ax2.scatter([12.0], [8.56], color="darkorange", s=60, zorder=5, label="12.0 bps: +8.56% (Positive)")

    ax2.set_title("Portfolio Total Compounded Return vs Round-Trip Fee (Single-Lag)", fontsize=12, fontweight="bold", pad=10)
    ax2.set_xlabel("Round-Trip Transaction Cost (bps)", fontsize=11, fontweight="semibold")
    ax2.set_ylabel("Portfolio Total Net Return (%)", fontsize=11, fontweight="semibold")
    ax2.set_xlim(0, 30)
    ax2.yaxis.set_major_formatter(ticker.PercentFormatter(xmax=100, decimals=0, symbol="%"))
    ax2.legend(loc="upper right", frameon=True, facecolor="#ffffff", framealpha=0.9, fontsize=8.5)
    ax2.grid(True, linestyle="--", alpha=0.5)

    plt.tight_layout()
    save_chart(fig, "chart6_cost_sensitivity")

    # =========================================================================
    # CHART 7: VALIDATION VERSUS HOLDOUT CONSISTENCY
    # =========================================================================
    print("Generating Chart 7: Validation vs Holdout Performance...")
    fig, axes = plt.subplots(1, 4, figsize=(16, 4.8))

    val_base_wr = (meta_val["is_win_6bps"]).mean() * 100.0
    val_acc_wr = (val_accepted["is_win_6bps"]).mean() * 100.0
    ho_base_wr = 42.05
    ho_acc_wr = 43.42

    val_base_ret = meta_val["net_return_6bps"].mean() * 10000.0
    val_acc_ret = val_accepted["net_return_6bps"].mean() * 10000.0
    ho_base_ret = -8.33
    ho_acc_ret = 20.57

    # Panel 1: Win Rate Shift
    axes[0].bar(["Val Base", "Val Acc", "HO Base", "HO Acc"], [val_base_wr, val_acc_wr, ho_base_wr, ho_acc_wr],
                color=[COLOR_VAL, COLOR_VAL, COLOR_BASE, COLOR_ACC], width=0.6, edgecolor="black", linewidth=0.8)
    axes[0].set_title("Win Rate (%)", fontsize=11, fontweight="bold")
    axes[0].set_ylim(35, 60)
    axes[0].axhline(50, color="gray", ls=":", lw=1.0)
    axes[0].grid(True, linestyle="--", alpha=0.5, axis="y")

    # Panel 2: Mean Return Shift
    axes[1].bar(["Val Base", "Val Acc", "HO Base", "HO Acc"], [val_base_ret, val_acc_ret, ho_base_ret, ho_acc_ret],
                color=[COLOR_VAL, COLOR_VAL, COLOR_BASE, COLOR_ACC], width=0.6, edgecolor="black", linewidth=0.8)
    axes[1].set_title("Mean Net Return (bps)", fontsize=11, fontweight="bold")
    axes[1].axhline(0, color="black", lw=1.0)
    axes[1].set_ylim(-15, 25)
    axes[1].grid(True, linestyle="--", alpha=0.5, axis="y")

    # Panel 3: Coverage Rate (%)
    val_cov = (len(val_accepted) / len(meta_val)) * 100.0
    ho_cov = (len(accepted) / len(trades)) * 100.0
    axes[2].bar(["Validation", "Holdout"], [val_cov, ho_cov], color=[COLOR_VAL, COLOR_ACC], width=0.5, edgecolor="black", linewidth=0.8)
    axes[2].set_title("Filter Trade Coverage (%)", fontsize=11, fontweight="bold")
    axes[2].set_ylim(30, 60)
    axes[2].axhline(50, color="gray", ls=":", lw=1.0, label="Min Coverage Bound (50%)")
    axes[2].legend(loc="lower right", fontsize=8)
    axes[2].grid(True, linestyle="--", alpha=0.5, axis="y")

    # Panel 4: Rejection Rate (%)
    val_rej = 100.0 - val_cov
    ho_rej = 100.0 - ho_cov
    axes[3].bar(["Validation", "Holdout"], [val_rej, ho_rej], color=[COLOR_VAL, COLOR_REJ], width=0.5, edgecolor="black", linewidth=0.8)
    axes[3].set_title("Candidate Rejection (%)", fontsize=11, fontweight="bold")
    axes[3].set_ylim(40, 70)
    axes[3].grid(True, linestyle="--", alpha=0.5, axis="y")

    fig.suptitle("Validation Partition (2025-2026Q1, N=464) vs Quarantined Holdout (2026Q2-Q3, N=176) Consistency",
                 fontsize=13, fontweight="bold", y=1.02)
    plt.tight_layout()
    save_chart(fig, "chart7_validation_vs_holdout")

    # =========================================================================
    # CHART 8: CNN SCORE DISTRIBUTIONS
    # =========================================================================
    print("Generating Chart 8: CNN Score Distributions...")
    fig, ax = plt.subplots(figsize=(10, 5.5))
    winners = trades[trades["is_win_6bps"] == 1]["cnn_score"]
    losers = trades[trades["is_win_6bps"] == 0]["cnn_score"]

    bins = np.linspace(0.40, 0.65, 25)
    ax.hist(winners, bins=bins, alpha=0.6, color=COLOR_ACC, edgecolor="white", density=True, label=f"Realized Winners (N={len(winners)}, Mean={winners.mean():.4f})")
    ax.hist(losers, bins=bins, alpha=0.5, color=COLOR_REJ, edgecolor="white", density=True, label=f"Realized Losers (N={len(losers)}, Mean={losers.mean():.4f})")

    ax.axvline(0.525927, color="black", lw=2.2, ls="--", label=r"Locked Decision Threshold ($\tau^* = 0.5259$)")
    ax.axvline(winners.mean(), color=COLOR_ACC, lw=1.8, ls=":")
    ax.axvline(losers.mean(), color=COLOR_REJ, lw=1.8, ls=":")

    ax.set_title("Holdout CNN Probability Score Distribution by Realized Outcome", fontsize=12, fontweight="bold", pad=12)
    ax.set_xlabel(r"CNN Predicted Success Probability $\hat{p} = \sigma(z)$", fontsize=11, fontweight="semibold")
    ax.set_ylabel("Probability Density", fontsize=11, fontweight="semibold")
    ax.legend(loc="upper right", frameon=True, facecolor="#ffffff", framealpha=0.95, fontsize=9.5)
    ax.grid(True, linestyle="--", alpha=0.5)

    plt.tight_layout()
    save_chart(fig, "chart8_cnn_score_distribution")

    # =========================================================================
    # CHART 9: CNN DISCRIMINATION CURVES (ROC & PR)
    # =========================================================================
    print("Generating Chart 9: CNN Discrimination Curves...")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.8))

    y_true = trades["is_win_6bps"].values
    y_scores = trades["cnn_score"].values

    fpr, tpr, _ = roc_curve(y_true, y_scores)
    roc_auc = roc_auc_score(y_true, y_scores)

    precision, recall, _ = precision_recall_curve(y_true, y_scores)
    pr_auc = average_precision_score(y_true, y_scores)
    base_prev = y_true.mean()

    # ROC Curve
    ax1.plot(fpr, tpr, color=COLOR_ACC, lw=2.4, label=f"Branch A v2 Model (AUC = {roc_auc:.4f})")
    ax1.plot([0, 1], [0, 1], color="gray", lw=1.5, ls="--", label="Random Classifier (AUC = 0.5000)")
    ax1.set_title("Receiver Operating Characteristic (ROC)", fontsize=12, fontweight="bold", pad=10)
    ax1.set_xlabel("False Positive Rate", fontsize=11, fontweight="semibold")
    ax1.set_ylabel("True Positive Rate", fontsize=11, fontweight="semibold")
    ax1.legend(loc="lower right", frameon=True, facecolor="#ffffff", framealpha=0.9, fontsize=9.5)
    ax1.grid(True, linestyle="--", alpha=0.5)

    # PR Curve
    ax2.plot(recall, precision, color=COLOR_ACC, lw=2.4, label=f"Branch A v2 Model (PR-AUC = {pr_auc:.4f})")
    ax2.axhline(base_prev, color="gray", lw=1.5, ls="--", label=f"Base Rate Prevalence ({base_prev:.4f})")
    ax2.set_title("Precision-Recall (PR) Curve", fontsize=12, fontweight="bold", pad=10)
    ax2.set_xlabel("Recall", fontsize=11, fontweight="semibold")
    ax2.set_ylabel("Precision", fontsize=11, fontweight="semibold")
    ax2.legend(loc="upper right", frameon=True, facecolor="#ffffff", framealpha=0.9, fontsize=9.5)
    ax2.grid(True, linestyle="--", alpha=0.5)

    plt.tight_layout()
    save_chart(fig, "chart9_cnn_discrimination_metrics")

    # =========================================================================
    # CHART 10: STATISTICAL UNCERTAINTY VISUALIZATION
    # =========================================================================
    print("Generating Chart 10: Statistical Uncertainty Visualization...")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.8))

    rng = np.random.default_rng(42)
    acc_boot_means = [rng.choice(accepted["net_return_6bps"] * 10000.0, size=len(accepted), replace=True).mean() for _ in range(10000)]
    rej_boot_means = [rng.choice(rejected["net_return_6bps"] * 10000.0, size=len(rejected), replace=True).mean() for _ in range(10000)]
    spread_boot = np.array(acc_boot_means) - np.array(rej_boot_means)

    # Panel A: Cohort Mean Distributions
    ax1.hist(acc_boot_means, bins=35, alpha=0.6, color=COLOR_ACC, density=True, label="Accepted Mean (95% CI: [-43.8, +87.2] bps)")
    ax1.hist(rej_boot_means, bins=35, alpha=0.5, color=COLOR_REJ, density=True, label="Rejected Mean (95% CI: [-82.0, +19.2] bps)")
    ax1.axvline(0, color="black", lw=1.2, ls=":")
    ax1.axvline(20.57, color=COLOR_ACC, lw=2.0)
    ax1.axvline(-30.30, color=COLOR_REJ, lw=2.0, ls="--")

    ax1.set_title("Bootstrap Distributions of Cohort Mean Returns (10,000 Resamples)", fontsize=12, fontweight="bold", pad=10)
    ax1.set_xlabel("Mean Net Return (bps)", fontsize=11, fontweight="semibold")
    ax1.set_ylabel("Density", fontsize=11, fontweight="semibold")
    ax1.legend(loc="upper right", frameon=True, facecolor="#ffffff", framealpha=0.9, fontsize=8.5)
    ax1.grid(True, linestyle="--", alpha=0.5)

    # Panel B: Spread Distribution
    ax2.hist(spread_boot, bins=40, alpha=0.65, color="#1f77b4", density=True, label="Observed Spread: +50.87 bps\n95% Bootstrap CI: [-30.55, +133.49] bps")
    ax2.axvline(0, color="black", lw=1.5, ls="--", label="Null Hypothesis (Zero Spread)")
    ax2.axvline(50.87, color="#d62728", lw=2.2, label="Point Estimate (+50.87 bps)")
    ax2.axvspan(-30.55, 133.49, color="#1f77b4", alpha=0.1, label="95% Bootstrap Confidence Region")

    ax2.set_title("Accepted-Minus-Rejected Predictive Spread Uncertainty", fontsize=12, fontweight="bold", pad=10)
    ax2.set_xlabel("Predictive Return Spread (bps)", fontsize=11, fontweight="semibold")
    ax2.set_ylabel("Density", fontsize=11, fontweight="semibold")
    ax2.legend(loc="upper right", frameon=True, facecolor="#ffffff", framealpha=0.9, fontsize=8.5)
    ax2.grid(True, linestyle="--", alpha=0.5)

    plt.tight_layout()
    save_chart(fig, "chart10_statistical_uncertainty")

    print("\nALL 10 CHARTS SUCCESSFULLY REGENERATED & SYNCED TO paper/figures/.")


if __name__ == "__main__":
    main()
