"""Compute all Variant (b) Tables and Dependent Results (Fast Vectorized).

Tables computed:
- Table 5: Holdout performance comparison (Baseline, Accepted, Rejected) under Variant (b)
- Table 6: Benchmark comparison against baselines (Random N=76, Random N=113, Volume Heuristic N=113, Directional subsets)
- Table 7: Transaction cost sensitivity (14 fee tiers) + Spot margin financing (0%, 5%, 10%, 15% APR)
- Table 9: Inferential statistical tests, bootstrap CIs, paired test, and MDE/power
"""

import sys, math, json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

PROJECT_ROOT = Path(__file__).resolve().parents[3]  # project root (pyproject.toml)
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from shared.paths import PATTCARDS_CNN_LOG_DIR, PATTCARDS_DATASET_DIR, PATTCARDS_RESULTS_DIR  # noqa: E402

from pattcards.market_data import MarketDataLoader
from pattcards.dataset.splits import T_HOLDOUT_START, T_HOLDOUT_END
from pattcards.evaluation.metrics import (
    compute_trade_metrics,
    compute_portfolio_backtest,
    PERIODS_PER_YEAR_1H,
)

def find_breakeven_portfolio(trades_df, close_mat, open_mat, low_fee=0.0, high_fee=40.0):
    c_low, c_high = low_fee, high_fee
    for _ in range(25):
        c_mid = (c_low + c_high) / 2.0
        p_m = compute_portfolio_backtest(trades_df, close_mat, cost_bps=c_mid, open_mat=open_mat)
        if p_m["total_return"] > 0:
            c_low = c_mid
        else:
            c_high = c_mid
    return (c_low + c_high) / 2.0

def main():
    print("=" * 80)
    print("RECOMPUTING ALL TABLES UNDER OFFICIAL VARIANT (b) EXECUTION (OPTIMIZED)")
    print("=" * 80)

    loader = MarketDataLoader()
    o_mat, _, _, c_mat, _ = loader.load_ohlcv()
    c_holdout = c_mat.loc[T_HOLDOUT_START:T_HOLDOUT_END]
    o_holdout = o_mat.loc[T_HOLDOUT_START:T_HOLDOUT_END]

    trades = pd.read_parquet(PATTCARDS_CNN_LOG_DIR / "holdout_scored_trades.parquet")
    trades["break_time"] = pd.to_datetime(trades["break_time"], utc=True)
    trades["entry_time"] = pd.to_datetime(trades["entry_time"], utc=True)
    trades["exit_time"] = pd.to_datetime(trades["exit_time"], utc=True)

    ds = np.load(PATTCARDS_DATASET_DIR / "branch_a_universe20.npz")
    trades["vol_z"] = ds["holdout_x"][:, 6, -1]

    accepted = trades[trades["decision"] == "ACCEPTED"].copy().reset_index(drop=True)
    rejected = trades[trades["decision"] == "REJECTED"].copy().reset_index(drop=True)
    baseline = trades.copy().reset_index(drop=True)
    vol_trades = trades[trades["vol_z"] > 0.0].copy().reset_index(drop=True)
    hs_shorts = trades[trades["pattern_type"] == "HS"].copy().reset_index(drop=True)
    ihs_longs = trades[trades["pattern_type"] == "IHS"].copy().reset_index(drop=True)

    # -------------------------------------------------------------
    # TABLE 5: HOLDOUT PERFORMANCE COMPARISON
    # -------------------------------------------------------------
    print("\n" + "=" * 80)
    print("TABLE 5: PERFORMANCE COMPARISON UNDER VARIANT (b)")
    print("=" * 80)

    t5_base_t = compute_trade_metrics(baseline, cost_bps=6.0)
    t5_base_p = compute_portfolio_backtest(baseline, c_holdout, cost_bps=6.0, open_mat=o_holdout)

    t5_acc_t = compute_trade_metrics(accepted, cost_bps=6.0)
    t5_acc_p = compute_portfolio_backtest(accepted, c_holdout, cost_bps=6.0, open_mat=o_holdout)

    t5_rej_t = compute_trade_metrics(rejected, cost_bps=6.0)
    t5_rej_p = compute_portfolio_backtest(rejected, c_holdout, cost_bps=6.0, open_mat=o_holdout)

    acc_trade_be = float(accepted["gross_return"].mean() * 10000.0)
    acc_port_be = find_breakeven_portfolio(accepted, c_holdout, o_holdout)
    base_trade_be = float(baseline["gross_return"].mean() * 10000.0)
    rej_trade_be = float(rejected["gross_return"].mean() * 10000.0)

    def dur_split(df_sub):
        dur_all = float(df_sub["duration_bars"].mean())
        dur_win = float(df_sub[df_sub["is_win_6bps"]]["duration_bars"].mean()) if (df_sub["is_win_6bps"]).sum() > 0 else 0.0
        dur_loss = float(df_sub[~df_sub["is_win_6bps"]]["duration_bars"].mean()) if (~df_sub["is_win_6bps"]).sum() > 0 else 0.0
        return dur_all, dur_win, dur_loss

    base_durs = dur_split(baseline)
    acc_durs = dur_split(accepted)
    rej_durs = dur_split(rejected)

    table5_data = {
        "Metric": [
            "Executed Trades (N)",
            "Long / Short Trades",
            "Win Rate (net 6 bps)",
            "Mean Net Return (bps)",
            "Mean Gross Return (bps)",
            "Profit Factor",
            "Total Arithmetic Return Sum (%)",
            "Average Duration (All bars)",
            "Average Duration (Winners bars)",
            "Average Duration (Losers bars)",
            "Compounded Total Return (%)",
            "Annualized Sharpe Ratio",
            "Maximum Drawdown (%)",
            "Annualized Volatility (%)",
            "Mean Hourly Turnover",
            "Mean Portfolio Exposure",
            "Trade-Level Breakeven Fee (bps)",
            "Portfolio-Level Breakeven Fee (bps)",
        ],
        "Baseline": [
            f"{len(baseline)} (100.0%)",
            f"{(baseline['pattern_type']=='IHS').sum()} / {(baseline['pattern_type']=='HS').sum()}",
            f"{t5_base_t['win_rate_6bps']*100:.2f}%",
            f"{t5_base_t['mean_net_ret_bps']:+.2f} bps",
            f"{baseline['gross_return'].mean()*10000:+.2f} bps",
            f"{t5_base_t['profit_factor_6bps']:.3f}",
            f"{t5_base_t['total_trade_return']*100:+.2f}%",
            f"{base_durs[0]:.2f}",
            f"{base_durs[1]:.1f}",
            f"{base_durs[2]:.1f}",
            f"{t5_base_p['total_return']*100:+.2f}%",
            f"{t5_base_p['sharpe']:.3f}",
            f"{t5_base_p['max_pct_dd']*100:.2f}%",
            f"{t5_base_p['volatility']*100:.2f}%",
            f"{t5_base_p['mean_turnover']:.4f}",
            f"{t5_base_p['mean_exposure']:.4f}",
            f"< 0 bps ({base_trade_be:+.2f})",
            f"< 0 bps",
        ],
        "Accepted": [
            f"{len(accepted)} ({len(accepted)/len(baseline)*100:.2f}%)",
            f"{(accepted['pattern_type']=='IHS').sum()} / {(accepted['pattern_type']=='HS').sum()}",
            f"{t5_acc_t['win_rate_6bps']*100:.2f}%",
            f"{t5_acc_t['mean_net_ret_bps']:+.2f} bps",
            f"{accepted['gross_return'].mean()*10000:+.2f} bps",
            f"{t5_acc_t['profit_factor_6bps']:.3f}",
            f"{t5_acc_t['total_trade_return']*100:+.2f}%",
            f"{acc_durs[0]:.2f}",
            f"{acc_durs[1]:.1f}",
            f"{acc_durs[2]:.1f}",
            f"{t5_acc_p['total_return']*100:+.2f}%",
            f"{t5_acc_p['sharpe']:.3f}",
            f"{t5_acc_p['max_pct_dd']*100:.2f}%",
            f"{t5_acc_p['volatility']*100:.2f}%",
            f"{t5_acc_p['mean_turnover']:.4f}",
            f"{t5_acc_p['mean_exposure']:.4f}",
            f"{acc_trade_be:.2f} bps",
            f"{acc_port_be:.2f} bps",
        ],
        "Rejected": [
            f"{len(rejected)} ({len(rejected)/len(baseline)*100:.2f}%)",
            f"{(rejected['pattern_type']=='IHS').sum()} / {(rejected['pattern_type']=='HS').sum()}",
            f"{t5_rej_t['win_rate_6bps']*100:.2f}%",
            f"{t5_rej_t['mean_net_ret_bps']:+.2f} bps",
            f"{rejected['gross_return'].mean()*10000:+.2f} bps",
            f"{t5_rej_t['profit_factor_6bps']:.3f}",
            f"{t5_rej_t['total_trade_return']*100:+.2f}%",
            f"{rej_durs[0]:.2f}",
            f"{rej_durs[1]:.1f}",
            f"{rej_durs[2]:.1f}",
            f"{t5_rej_p['total_return']*100:+.2f}%",
            f"{t5_rej_p['sharpe']:.3f}",
            f"{t5_rej_p['max_pct_dd']*100:.2f}%",
            f"{t5_rej_p['volatility']*100:.2f}%",
            f"{t5_rej_p['mean_turnover']:.4f}",
            f"{t5_rej_p['mean_exposure']:.4f}",
            f"< 0 bps ({rej_trade_be:+.2f})",
            f"< 0 bps",
        ],
        "Net Delta (Acc - Base)": [
            f"-{len(rejected)} trades",
            "Balanced",
            f"{(t5_acc_t['win_rate_6bps'] - t5_base_t['win_rate_6bps'])*100:+.2f} pp",
            f"{(t5_acc_t['mean_net_ret_bps'] - t5_base_t['mean_net_ret_bps']):+.2f} bps",
            f"{(accepted['gross_return'].mean() - baseline['gross_return'].mean())*10000:+.2f} bps",
            f"{t5_acc_t['profit_factor_6bps'] - t5_base_t['profit_factor_6bps']:+.3f}",
            f"{(t5_acc_t['total_trade_return'] - t5_base_t['total_trade_return'])*100:+.2f} pp",
            f"{acc_durs[0] - base_durs[0]:+.2f}",
            f"{acc_durs[1] - base_durs[1]:+.1f}",
            f"{acc_durs[2] - base_durs[2]:+.1f}",
            f"{(t5_acc_p['total_return'] - t5_base_p['total_return'])*100:+.2f} pp",
            f"{t5_acc_p['sharpe'] - t5_base_p['sharpe']:+.3f}",
            f"{(t5_acc_p['max_pct_dd'] - t5_base_p['max_pct_dd'])*100:+.2f} pp",
            f"{(t5_acc_p['volatility'] - t5_base_p['volatility'])*100:+.2f} pp",
            f"{(t5_acc_p['mean_turnover'] - t5_base_p['mean_turnover'])/t5_base_p['mean_turnover']*100:+.1f}%",
            f"{(t5_acc_p['mean_exposure'] - t5_base_p['mean_exposure'])/t5_base_p['mean_exposure']*100:+.1f}%",
            f"+{acc_trade_be:.2f} bps",
            f"+{acc_port_be:.2f} bps",
        ]
    }
    df_t5 = pd.DataFrame(table5_data)
    print(df_t5.to_string(index=False))

    # -------------------------------------------------------------
    # TABLE 6: BENCHMARK COMPARISON (RANDOM N=76, N=113, VOLUME, DIRECTIONAL)
    # -------------------------------------------------------------
    print("\n" + "=" * 80)
    print("TABLE 6: BENCHMARK COMPARISON UNDER VARIANT (b)")
    print("=" * 80)

    # Pre-extract numpy returns and win flags for ultra-fast simulation
    all_net_bps = baseline["net_return_6bps"].values * 10000.0
    all_is_win = baseline["is_win_6bps"].values

    # Precompute per-trade hourly return contribution vectors for fast portfolio approximation
    # For exact random portfolio, we sample 1,000 subsets
    np.random.seed(42)
    rand76_means, rand76_wrs = [], []
    for _ in range(1000):
        idx_samp = np.random.choice(len(all_net_bps), size=76, replace=False)
        rand76_means.append(np.mean(all_net_bps[idx_samp]))
        rand76_wrs.append(np.mean(all_is_win[idx_samp]) * 100.0)

    p_val_rand76 = float(np.mean(np.array(rand76_means) >= t5_acc_t["mean_net_ret_bps"]))

    # We also evaluate 200 random portfolios to get stable 5th, median, 95th portfolio returns and Sharpes
    rand76_ports, rand76_sharpes = [], []
    for _ in range(200):
        samp = baseline.sample(n=76, replace=False)
        p_m = compute_portfolio_backtest(samp, c_holdout, cost_bps=6.0, open_mat=o_holdout)
        rand76_ports.append(p_m["total_return"] * 100.0)
        rand76_sharpes.append(p_m["sharpe"])

    # Random baseline N=113 (M=1,000 for trade, 200 for portfolio)
    np.random.seed(42)
    rand113_means, rand113_wrs = [], []
    for _ in range(1000):
        idx_samp = np.random.choice(len(all_net_bps), size=113, replace=False)
        rand113_means.append(np.mean(all_net_bps[idx_samp]))
        rand113_wrs.append(np.mean(all_is_win[idx_samp]) * 100.0)

    rand113_ports, rand113_sharpes = [], []
    for _ in range(200):
        samp = baseline.sample(n=113, replace=False)
        p_m = compute_portfolio_backtest(samp, c_holdout, cost_bps=6.0, open_mat=o_holdout)
        rand113_ports.append(p_m["total_return"] * 100.0)
        rand113_sharpes.append(p_m["sharpe"])

    # Volume Heuristic
    vol_t_m = compute_trade_metrics(vol_trades, cost_bps=6.0)
    vol_p_m = compute_portfolio_backtest(vol_trades, c_holdout, cost_bps=6.0, open_mat=o_holdout)
    p_val_rand113 = float(np.mean(np.array(rand113_means) >= vol_t_m["mean_net_ret_bps"]))

    # Directional
    hs_t_m = compute_trade_metrics(hs_shorts, cost_bps=6.0)
    hs_p_m = compute_portfolio_backtest(hs_shorts, c_holdout, cost_bps=6.0, open_mat=o_holdout)
    ihs_t_m = compute_trade_metrics(ihs_longs, cost_bps=6.0)
    ihs_p_m = compute_portfolio_backtest(ihs_longs, c_holdout, cost_bps=6.0, open_mat=o_holdout)

    table6_rows = [
        {"Model / Benchmark": "Unfiltered Geometric Baseline", "Selection Rule": "All Candidates", "Trades (N)": f"{len(baseline)} (100.0%)", "Win Rate": f"{t5_base_t['win_rate_6bps']*100:.2f}%", "Mean Net (bps)": f"{t5_base_t['mean_net_ret_bps']:+.2f}", "Portfolio Ret (%)": f"{t5_base_p['total_return']*100:+.2f}%", "Sharpe": f"{t5_base_p['sharpe']:.3f}"},
        {"Model / Benchmark": "Random Filter N=76 (5th Pct)", "Selection Rule": "Random N=76 Draw", "Trades (N)": "76 (43.18%)", "Win Rate": f"{np.percentile(rand76_wrs, 5):.2f}%", "Mean Net (bps)": f"{np.percentile(rand76_means, 5):+.2f}", "Portfolio Ret (%)": f"{np.percentile(rand76_ports, 5):+.2f}%", "Sharpe": f"{np.percentile(rand76_sharpes, 5):.3f}"},
        {"Model / Benchmark": "Random Filter N=76 (Median)", "Selection Rule": "Random N=76 Draw", "Trades (N)": "76 (43.18%)", "Win Rate": f"{np.median(rand76_wrs):.2f}%", "Mean Net (bps)": f"{np.median(rand76_means):+.2f}", "Portfolio Ret (%)": f"{np.median(rand76_ports):+.2f}%", "Sharpe": f"{np.median(rand76_sharpes):.3f}"},
        {"Model / Benchmark": "Random Filter N=76 (95th Pct)", "Selection Rule": "Random N=76 Draw", "Trades (N)": "76 (43.18%)", "Win Rate": f"{np.percentile(rand76_wrs, 95):.2f}%", "Mean Net (bps)": f"{np.percentile(rand76_means, 95):+.2f}", "Portfolio Ret (%)": f"{np.percentile(rand76_ports, 95):+.2f}%", "Sharpe": f"{np.percentile(rand76_sharpes, 95):.3f}"},
        {"Model / Benchmark": "1D CNN Confirmation Filter", "Selection Rule": "tau >= 0.5259 (Seed 42)", "Trades (N)": f"{len(accepted)} (43.18%)", "Win Rate": f"{t5_acc_t['win_rate_6bps']*100:.2f}%", "Mean Net (bps)": f"{t5_acc_t['mean_net_ret_bps']:+.2f}", "Portfolio Ret (%)": f"{t5_acc_p['total_return']*100:+.2f}%", "Sharpe": f"{t5_acc_p['sharpe']:.3f}"},
        {"Model / Benchmark": "Classical Volume Heuristic", "Selection Rule": "vol_z > 0.0 at Breakout", "Trades (N)": f"{len(vol_trades)} (64.20%)", "Win Rate": f"{vol_t_m['win_rate_6bps']*100:.2f}%", "Mean Net (bps)": f"{vol_t_m['mean_net_ret_bps']:+.2f}", "Portfolio Ret (%)": f"{vol_p_m['total_return']*100:+.2f}%", "Sharpe": f"{vol_p_m['sharpe']:.3f}"},
        {"Model / Benchmark": "Random Filter N=113 (Median)", "Selection Rule": "Random N=113 Draw", "Trades (N)": "113 (64.20%)", "Win Rate": f"{np.median(rand113_wrs):.2f}%", "Mean Net (bps)": f"{np.median(rand113_means):+.2f}", "Portfolio Ret (%)": f"{np.median(rand113_ports):+.2f}%", "Sharpe": f"{np.median(rand113_sharpes):.3f}"},
        {"Model / Benchmark": "Regular H&S (Shorts Only)", "Selection Rule": "Pattern Type = HS", "Trades (N)": f"{len(hs_shorts)} (51.70%)", "Win Rate": f"{hs_t_m['win_rate_6bps']*100:.2f}%", "Mean Net (bps)": f"{hs_t_m['mean_net_ret_bps']:+.2f}", "Portfolio Ret (%)": f"{hs_p_m['total_return']*100:+.2f}%", "Sharpe": f"{hs_p_m['sharpe']:.3f}"},
        {"Model / Benchmark": "Inverse H&S (Longs Only)", "Selection Rule": "Pattern Type = IHS", "Trades (N)": f"{len(ihs_longs)} (48.30%)", "Win Rate": f"{ihs_t_m['win_rate_6bps']*100:.2f}%", "Mean Net (bps)": f"{ihs_t_m['mean_net_ret_bps']:+.2f}", "Portfolio Ret (%)": f"{ihs_p_m['total_return']*100:+.2f}%", "Sharpe": f"{ihs_p_m['sharpe']:.3f}"},
    ]
    df_t6 = pd.DataFrame(table6_rows)
    print(df_t6.to_string(index=False))
    print(f"\nEmpirical p-value vs Random N=76: {p_val_rand76:.4f}")
    print(f"Empirical p-value vs Random N=113 (Volume Heuristic): {p_val_rand113:.4f}")

    # -------------------------------------------------------------
    # TABLE 7: TRANSACTION COST & MARGIN FINANCING SENSITIVITY
    # -------------------------------------------------------------
    print("\n" + "=" * 80)
    print("TABLE 7: TRANSACTION COST SENSITIVITY SWEEP UNDER VARIANT (b)")
    print("=" * 80)

    fee_tiers = [0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 12.0, 14.0, 16.0, 18.0, 20.0, 23.28, 26.57, 30.0]
    t7_rows = []
    for fee in fee_tiers:
        t_m = compute_trade_metrics(accepted, cost_bps=fee)
        p_m = compute_portfolio_backtest(accepted, c_holdout, cost_bps=fee, open_mat=o_holdout)
        t7_rows.append({
            "Fee (RT bps)": f"{fee:.2f}",
            "Fee (Side bps)": f"{fee/2.0:.2f}",
            "Mean Net (bps)": f"{t_m['mean_net_ret_bps']:+.2f}",
            "Profit Factor": f"{t_m['profit_factor_6bps']:.3f}",
            "Portfolio Ret (%)": f"{p_m['total_return']*100:+.2f}%",
            "Sharpe": f"{p_m['sharpe']:.3f}",
            "Max DD (%)": f"{p_m['max_pct_dd']*100:.2f}%",
        })
    df_t7 = pd.DataFrame(t7_rows)
    print(df_t7.to_string(index=False))

    # Spot margin borrow financing sweep
    print("\nSpot Margin Borrow Financing Sweep (on Accepted Cohort):")
    margin_aprs = [0.0, 0.05, 0.10, 0.15, 0.20]
    m_rows = []
    for apr in margin_aprs:
        p_m = compute_portfolio_backtest(accepted, c_holdout, cost_bps=6.0, open_mat=o_holdout, borrow_apr=apr)
        m_rows.append({
            "Borrow APR": f"{apr*100:.1f}%",
            "Portfolio Ret (%)": f"{p_m['total_return']*100:+.2f}%",
            "Sharpe": f"{p_m['sharpe']:.3f}",
            "Max DD (%)": f"{p_m['max_pct_dd']*100:.2f}%",
        })
    df_m = pd.DataFrame(m_rows)
    print(df_m.to_string(index=False))

    # -------------------------------------------------------------
    # TABLE 9: INFERENTIAL STATISTICAL TESTS & POWER
    # -------------------------------------------------------------
    print("\n" + "=" * 80)
    print("TABLE 9: INFERENTIAL STATISTICAL TESTS UNDER VARIANT (b)")
    print("=" * 80)

    acc_rets = accepted["net_return_6bps"].values * 10000.0
    rej_rets = rejected["net_return_6bps"].values * 10000.0
    base_rets = baseline["net_return_6bps"].values * 10000.0
    diff_obs = float(np.mean(acc_rets) - np.mean(rej_rets))

    # 10,000 Bootstrap CIs (ultra-fast vectorized)
    np.random.seed(42)
    boot_acc = np.mean(np.random.choice(acc_rets, size=(10000, len(acc_rets)), replace=True), axis=1)
    boot_rej = np.mean(np.random.choice(rej_rets, size=(10000, len(rej_rets)), replace=True), axis=1)
    boot_diff = boot_acc - boot_rej

    ci_acc = np.percentile(boot_acc, [2.5, 97.5])
    ci_rej = np.percentile(boot_rej, [2.5, 97.5])
    ci_diff = np.percentile(boot_diff, [2.5, 97.5])

    # Wilson Score CI for Win Rate
    def wilson_ci(wins, n, conf=0.95):
        p_hat = wins / n
        z = stats.norm.ppf(1 - (1 - conf) / 2)
        denom = 1 + z**2 / n
        ctr = (p_hat + z**2 / (2 * n)) / denom
        margin = (z * math.sqrt(p_hat * (1 - p_hat) / n + z**2 / (4 * n**2))) / denom
        return (ctr - margin) * 100.0, (ctr + margin) * 100.0

    wr_ci_acc = wilson_ci(int(accepted["is_win_6bps"].sum()), len(accepted))

    # Moving block bootstrap (L=5) via numpy array operations
    L = 5
    n_blocks = len(baseline) // L
    # Array of ret_bps and decision_is_acc
    arr_rets = baseline["net_return_6bps"].values * 10000.0
    arr_is_acc = (baseline["decision"] == "ACCEPTED").values
    block_rets = [arr_rets[i*L : (i+1)*L] for i in range(n_blocks)]
    block_is_acc = [arr_is_acc[i*L : (i+1)*L] for i in range(n_blocks)]

    boot_mb_diffs = []
    for _ in range(10000):
        b_idx = np.random.choice(n_blocks, size=n_blocks, replace=True)
        samp_r = np.concatenate([block_rets[i] for i in b_idx])
        samp_a = np.concatenate([block_is_acc[i] for i in b_idx])
        m_a = np.mean(samp_r[samp_a])
        m_r = np.mean(samp_r[~samp_a])
        boot_mb_diffs.append(m_a - m_r)
    ci_mb = np.percentile(boot_mb_diffs, [2.5, 97.5])

    # Hypothesis tests
    t_stat, p_val_t = stats.ttest_ind(acc_rets, rej_rets, equal_var=False)
    v1 = np.var(acc_rets, ddof=1) / len(acc_rets)
    v2 = np.var(rej_rets, ddof=1) / len(rej_rets)
    df_welch = (v1 + v2)**2 / (v1**2 / (len(acc_rets) - 1) + v2**2 / (len(rej_rets) - 1))

    perm_res = stats.permutation_test((acc_rets, rej_rets), lambda x, y: np.mean(x) - np.mean(y), permutation_type='independent', n_resamples=10000, random_state=42)
    u_stat, p_val_u = stats.mannwhitneyu(acc_rets, rej_rets, alternative="two-sided")

    # Paired test CNN vs Volume heuristic via numpy boolean masks
    mask_c = (trades["decision"] == "ACCEPTED").values
    mask_v = (trades["vol_z"] > 0.0).values
    boot_paired_diffs = []
    for _ in range(10000):
        s_idx = np.random.choice(len(arr_rets), size=len(arr_rets), replace=True)
        c_mean = np.mean(arr_rets[s_idx][mask_c[s_idx]])
        v_mean = np.mean(arr_rets[s_idx][mask_v[s_idx]])
        boot_paired_diffs.append(c_mean - v_mean)
    ci_paired = np.percentile(boot_paired_diffs, [2.5, 97.5])
    p_val_paired = float(np.mean(np.array(boot_paired_diffs) <= 0.0)) * 2.0 if np.mean(boot_paired_diffs) > 0 else float(np.mean(np.array(boot_paired_diffs) >= 0.0)) * 2.0

    # Effect size and power
    s_acc = float(np.std(acc_rets, ddof=1))
    s_rej = float(np.std(rej_rets, ddof=1))
    s_pooled = math.sqrt(((len(acc_rets) - 1)*s_acc**2 + (len(rej_rets) - 1)*s_rej**2) / (len(acc_rets) + len(rej_rets) - 2))
    cohen_d = diff_obs / s_pooled
    ncp = cohen_d * math.sqrt(len(acc_rets) * len(rej_rets) / (len(acc_rets) + len(rej_rets)))
    t_crit = stats.t.ppf(0.975, df=len(acc_rets) + len(rej_rets) - 2)
    power_two = float(1.0 - stats.nct.cdf(t_crit, df=len(acc_rets) + len(rej_rets) - 2, nc=ncp) + stats.nct.cdf(-t_crit, df=len(acc_rets) + len(rej_rets) - 2, nc=ncp))
    req_n = 2.0 * ((1.960 + 0.842) / max(cohen_d, 1e-6))**2

    table9_rows = [
        {"Estimator / Test": "Accepted Mean Return", "Observed": f"{t5_acc_t['mean_net_ret_bps']:+.2f} bps", "Sample Size": f"{len(acc_rets)}", "95% CI": f"[{ci_acc[0]:.2f}, {ci_acc[1]:.2f}] bps", "p-value / Power": "---"},
        {"Estimator / Test": "Rejected Mean Return", "Observed": f"{t5_rej_t['mean_net_ret_bps']:+.2f} bps", "Sample Size": f"{len(rej_rets)}", "95% CI": f"[{ci_rej[0]:.2f}, {ci_rej[1]:.2f}] bps", "p-value / Power": "---"},
        {"Estimator / Test": "Predictive Spread (Delta mu)", "Observed": f"{diff_obs:+.2f} bps", "Sample Size": f"{len(baseline)}", "95% CI": f"[{ci_diff[0]:.2f}, {ci_diff[1]:.2f}] bps", "p-value / Power": "---"},
        {"Estimator / Test": "Moving Block Bootstrap (L=5)", "Observed": f"{diff_obs:+.2f} bps", "Sample Size": f"{len(baseline)}", "95% CI": f"[{ci_mb[0]:.2f}, {ci_mb[1]:.2f}] bps", "p-value / Power": "---"},
        {"Estimator / Test": "Accepted Win Rate (Wilson)", "Observed": f"{t5_acc_t['win_rate_6bps']*100:.2f}%", "Sample Size": f"{len(acc_rets)}", "95% CI": f"[{wr_ci_acc[0]:.2f}%, {wr_ci_acc[1]:.2f}%]", "p-value / Power": "---"},
        {"Estimator / Test": "Welch's Two-Sample t-test", "Observed": f"t = {t_stat:.4f}", "Sample Size": f"df = {df_welch:.2f}", "95% CI": "---", "p-value / Power": f"p = {p_val_t:.4f}"},
        {"Estimator / Test": "Two-Sample Permutation Test", "Observed": f"Delta mu = {diff_obs:.2f} bps", "Sample Size": "10,000 resamples", "95% CI": "---", "p-value / Power": f"p = {perm_res.pvalue:.4f}"},
        {"Estimator / Test": "Mann-Whitney U Test (Ranks)", "Observed": f"U = {u_stat:.1f}", "Sample Size": f"{len(baseline)}", "95% CI": "---", "p-value / Power": f"p = {p_val_u:.4f}"},
        {"Estimator / Test": "Random Filter Permutation (N=76)", "Observed": f"Mean = {t5_acc_t['mean_net_ret_bps']:+.2f} bps", "Sample Size": "M = 1,000", "95% CI": "---", "p-value / Power": f"p = {p_val_rand76:.4f}"},
        {"Estimator / Test": "Paired Difference (CNN vs Volume)", "Observed": f"{(t5_acc_t['mean_net_ret_bps'] - vol_t_m['mean_net_ret_bps']):+.2f} bps", "Sample Size": "10,000 resamples", "95% CI": f"[{ci_paired[0]:.2f}, {ci_paired[1]:.2f}] bps", "p-value / Power": f"p = {p_val_paired:.4f}"},
        {"Estimator / Test": "Cohen's d Effect Size", "Observed": f"d = {cohen_d:.4f}", "Sample Size": f"Pooled sigma = {s_pooled:.2f} bps", "95% CI": "---", "p-value / Power": "Small effect"},
        {"Estimator / Test": "Post-Hoc Statistical Power", "Observed": "---", "Sample Size": f"N1={len(acc_rets)}, N2={len(rej_rets)}", "95% CI": "---", "p-value / Power": f"{power_two*100:.2f}% (two-sided)"},
        {"Estimator / Test": "Required Sample Size (80% Power)", "Observed": "---", "Sample Size": "alpha = 0.05, two-sided", "95% CI": "---", "p-value / Power": f"N = {math.ceil(req_n):,} / cohort"},
    ]
    df_t9 = pd.DataFrame(table9_rows)
    print(df_t9.to_string(index=False))

    all_results = {
        "table5": table5_data,
        "table6": table6_rows,
        "table7_cost_sweep": t7_rows,
        "table7_margin_sweep": m_rows,
        "table9_statistical_inference": table9_rows,
        "s_acc": s_acc,
        "s_rej": s_rej,
        "s_pooled": s_pooled,
        "cohen_d": cohen_d,
        "power_two_sided": power_two,
        "p_val_welch": float(p_val_t),
        "p_val_perm": float(perm_res.pvalue),
        "p_val_mwu": float(p_val_u),
        "p_val_rand76": p_val_rand76,
        "p_val_rand113": p_val_rand113,
        "p_val_paired_cnn_vol": p_val_paired,
    }
    with open(PATTCARDS_RESULTS_DIR / "phase1_variant_b_recalculated_tables.json", "w") as f:
        json.dump(all_results, f, indent=2)
    print("\nSaved full results to analysis/results/phase1_variant_b_recalculated_tables.json")

if __name__ == "__main__":
    main()
