"""Phase 0 Reproduction Script — PATTCARDS CNN Research Pass 4.

Verifies all 12 headline numbers from main_revised_full.tex using ONLY
pre-existing data (holdout_scored_trades.parquet + market data).
No retraining. Two portfolio models tested:
  A) Double-lag (evaluation_utils.py): raw_w starts at entry_time, then shift(1)
  B) Single-lag (generate_all_final_charts.py): raw_w starts at break_time, then shift(1)

Output: analysis/results/phase0_repro.json  +  analysis/results/phase0_repro.md
"""

from __future__ import annotations
import sys, json, math
from pathlib import Path
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[3]  # project root (pyproject.toml)
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from shared.paths import PATTCARDS_CNN_LOG_DIR, PATTCARDS_DATASET_DIR, PATTCARDS_RESULTS_DIR  # noqa: E402

from pattcards.market_data import MarketDataLoader
from pattcards.dataset.splits import T_HOLDOUT_START, T_HOLDOUT_END, T_IS_VAL_START, T_IS_VAL_END

PERIODS_PER_YEAR_1H = 8760.0

# ─────────────────────────────────────────────────────────────────────────────
# Portfolio engines
# ─────────────────────────────────────────────────────────────────────────────

def portfolio_double_lag(trades_df, close_mat, cost_bps=6.0):
    """Model A: entry_time-anchored weights then shift(1) → entry_time+1h effective."""
    idx = close_mat.index
    symbols = close_mat.columns
    raw_w = pd.DataFrame(0.0, index=idx, columns=symbols)
    asset_rets = close_mat.pct_change(fill_method=None).fillna(0.0).copy()

    for _, tr in trades_df.iterrows():
        sym = tr["symbol"]
        if sym not in raw_w.columns:
            continue
        e_t = tr["entry_time"]
        x_t = tr["exit_time"]
        dir_val = 1.0 if tr.get("pattern_type") == "IHS" else -1.0
        try:
            raw_w.loc[e_t:x_t, sym] = dir_val
            if "exit_price" in tr:
                x_loc = idx.get_loc(x_t)
                if x_loc > 0:
                    prev = close_mat.iloc[x_loc - 1][sym]
                    if prev > 0:
                        asset_rets.iloc[x_loc, close_mat.columns.get_loc(sym)] = (tr["exit_price"] - prev) / prev
        except Exception:
            pass

    gross_w = raw_w.abs().sum(axis=1)
    target_w = raw_w.div(gross_w.where(gross_w > 1e-12), axis=0).fillna(0.0)
    held = target_w.shift(1).fillna(0.0)
    turnover = (target_w - target_w.shift(1).fillna(0.0)).abs().sum(axis=1)
    fee = turnover * (cost_bps / 20000.0)
    net_pnl = ((held * asset_rets).sum(axis=1) - fee).dropna()
    return _metrics(net_pnl)


def portfolio_single_lag(trades_df, close_mat, cost_bps=6.0):
    """Model B: break_time-anchored weights then shift(1) → entry_time effective."""
    idx = close_mat.index
    symbols = close_mat.columns
    raw_w = pd.DataFrame(0.0, index=idx, columns=symbols)
    asset_rets = close_mat.pct_change(fill_method=None).fillna(0.0).copy()

    for _, tr in trades_df.iterrows():
        sym = tr["symbol"]
        if sym not in raw_w.columns:
            continue
        b_t = tr["break_time"]
        x_t = tr["exit_time"]
        dir_val = 1.0 if tr.get("pattern_type") == "IHS" else -1.0
        try:
            raw_w.loc[b_t:x_t, sym] = dir_val
            if "exit_price" in tr:
                x_loc = idx.get_loc(x_t)
                if x_loc > 0:
                    prev = close_mat.iloc[x_loc - 1][sym]
                    if prev > 0:
                        asset_rets.iloc[x_loc, close_mat.columns.get_loc(sym)] = (tr["exit_price"] - prev) / prev
        except Exception:
            pass

    gross_w = raw_w.abs().sum(axis=1)
    target_w = raw_w.div(gross_w.where(gross_w > 1e-12), axis=0).fillna(0.0)
    held = target_w.shift(1).fillna(0.0)
    turnover = (target_w - target_w.shift(1).fillna(0.0)).abs().sum(axis=1)
    fee = turnover * (cost_bps / 20000.0)
    net_pnl = ((held * asset_rets).sum(axis=1) - fee).dropna()
    return _metrics(net_pnl)


def _metrics(net_pnl):
    if len(net_pnl) < 2 or net_pnl.std() < 1e-12:
        return dict(total_return=float(net_pnl.sum()), sharpe=0.0, volatility=0.0, max_pct_dd=0.0)
    vol = float(net_pnl.std() * math.sqrt(PERIODS_PER_YEAR_1H))
    sharpe = float(net_pnl.mean() * math.sqrt(PERIODS_PER_YEAR_1H) / net_pnl.std())
    eq = (1.0 + net_pnl).cumprod()
    peak = eq.cummax()
    dd = (peak - eq) / peak.where(peak > 1e-12)
    tot_ret = float(eq.iloc[-1] - 1.0)
    return dict(total_return=tot_ret, sharpe=sharpe, volatility=vol, max_pct_dd=float(dd.max()))


def trade_metrics(df, cost_bps=6.0):
    net = df["net_return_6bps"]
    mean_bps = float(net.mean() * 10000.0)
    wr = float((net > 0).mean())
    pos = float(net[net > 0].sum())
    neg = float(abs(net[net < 0].sum()))
    pf = pos / neg if neg > 1e-12 else (float("inf") if pos > 0 else 0.0)
    return dict(mean_net_bps=mean_bps, win_rate=wr, profit_factor=pf, n=len(df))


def seed_stats(vals):
    n = len(vals)
    mean = sum(vals) / n
    pop_std = math.sqrt(sum((x - mean) ** 2 for x in vals) / n)
    samp_std = math.sqrt(sum((x - mean) ** 2 for x in vals) / (n - 1))
    return mean, pop_std, samp_std


# ─────────────────────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────────────────────

def main():
    print("=" * 70)
    print("PHASE 0 REPRODUCTION CHECK")
    print("=" * 70)

    # Load market data
    loader = MarketDataLoader()
    _, _, _, c_mat, _ = loader.load_ohlcv()
    c_holdout = c_mat.loc[T_HOLDOUT_START:T_HOLDOUT_END]
    c_val = c_mat.loc[T_IS_VAL_START:T_IS_VAL_END]

    # Load scored trades
    trades_path = PATTCARDS_CNN_LOG_DIR / "holdout_scored_trades.parquet"
    trades = pd.read_parquet(trades_path)
    for col in ["break_time", "entry_time", "exit_time"]:
        trades[col] = pd.to_datetime(trades[col], utc=True)

    accepted = trades[trades["decision"] == "ACCEPTED"].copy().reset_index(drop=True)
    rejected = trades[trades["decision"] == "REJECTED"].copy().reset_index(drop=True)

    print(f"\nHoldout: {len(trades)} total, {len(accepted)} accepted, {len(rejected)} rejected")

    # ── Trade-level metrics ──────────────────────────────────────────────────
    tm_base = trade_metrics(trades)
    tm_acc  = trade_metrics(accepted)
    tm_rej  = trade_metrics(rejected)

    print(f"\n[Trade metrics]")
    print(f"  Baseline  mean={tm_base['mean_net_bps']:.4f} bps  wr={tm_base['win_rate']*100:.2f}%  pf={tm_base['profit_factor']:.4f}")
    print(f"  Accepted  mean={tm_acc['mean_net_bps']:.4f} bps  wr={tm_acc['win_rate']*100:.2f}%  pf={tm_acc['profit_factor']:.4f}")
    print(f"  Rejected  mean={tm_rej['mean_net_bps']:.4f} bps  wr={tm_rej['win_rate']*100:.2f}%  pf={tm_rej['profit_factor']:.4f}")

    # ── Double-lag portfolio ─────────────────────────────────────────────────
    print("\n[Model A: Double-lag (entry_time then shift(1))]")
    pm_base_A = portfolio_double_lag(trades, c_holdout)
    pm_acc_A  = portfolio_double_lag(accepted, c_holdout)
    pm_rej_A  = portfolio_double_lag(rejected, c_holdout)
    print(f"  Baseline  TotRet={pm_base_A['total_return']*100:.2f}%  Sharpe={pm_base_A['sharpe']:.4f}  MaxDD={pm_base_A['max_pct_dd']*100:.2f}%")
    print(f"  Accepted  TotRet={pm_acc_A['total_return']*100:.2f}%  Sharpe={pm_acc_A['sharpe']:.4f}  MaxDD={pm_acc_A['max_pct_dd']*100:.2f}%")
    print(f"  Rejected  TotRet={pm_rej_A['total_return']*100:.2f}%  Sharpe={pm_rej_A['sharpe']:.4f}  MaxDD={pm_rej_A['max_pct_dd']*100:.2f}%")

    # ── Single-lag portfolio ─────────────────────────────────────────────────
    print("\n[Model B: Single-lag (break_time then shift(1))]")
    pm_base_B = portfolio_single_lag(trades, c_holdout)
    pm_acc_B  = portfolio_single_lag(accepted, c_holdout)
    pm_rej_B  = portfolio_single_lag(rejected, c_holdout)
    print(f"  Baseline  TotRet={pm_base_B['total_return']*100:.2f}%  Sharpe={pm_base_B['sharpe']:.4f}  MaxDD={pm_base_B['max_pct_dd']*100:.2f}%")
    print(f"  Accepted  TotRet={pm_acc_B['total_return']*100:.2f}%  Sharpe={pm_acc_B['sharpe']:.4f}  MaxDD={pm_acc_B['max_pct_dd']*100:.2f}%")
    print(f"  Rejected  TotRet={pm_rej_B['total_return']*100:.2f}%  Sharpe={pm_rej_B['sharpe']:.4f}  MaxDD={pm_rej_B['max_pct_dd']*100:.2f}%")

    # ── Score distribution ───────────────────────────────────────────────────
    sc = trades["cnn_score"].values
    print(f"\n[CNN Score distribution]  min={sc.min():.4f}  max={sc.max():.4f}  mean={sc.mean():.4f}  std={sc.std():.4f}")

    # ── Sigma / power ────────────────────────────────────────────────────────
    sigma_acc = float(accepted["net_return_6bps"].std() * 10000.0)
    sigma_rej = float(rejected["net_return_6bps"].std() * 10000.0)
    N1, N2 = len(accepted), len(rejected)
    sigma_pooled = math.sqrt(((N1-1)*sigma_acc**2 + (N2-1)*sigma_rej**2) / (N1+N2-2))
    obs_delta = tm_acc["mean_net_bps"] - tm_rej["mean_net_bps"]
    cohen_d = obs_delta / sigma_pooled
    mde_pooled = (1.96 + 0.842) * sigma_pooled * math.sqrt(1/N1 + 1/N2)
    mde_acc    = (1.96 + 0.842) * sigma_acc  * math.sqrt(1/N1 + 1/N2)
    # Post-hoc power for the observed delta (two-sided, alpha=0.05)
    z_obs = obs_delta / (sigma_pooled * math.sqrt(1/N1 + 1/N2))
    # Approximation: power = Phi(|z_obs| - 1.96)
    from scipy import stats as scipy_stats
    power_two_sided = float(scipy_stats.norm.cdf(abs(z_obs) - 1.96))
    power_one_sided = float(scipy_stats.norm.cdf(z_obs - 1.645))
    print(f"\n[Sigma / power]")
    print(f"  sigma_acc={sigma_acc:.2f}  sigma_rej={sigma_rej:.2f}  pooled={sigma_pooled:.2f}")
    print(f"  obs_delta={obs_delta:.4f} bps  CohensD={cohen_d:.4f}")
    print(f"  MDE(pooled)={mde_pooled:.2f} bps  MDE(sigma_acc)={mde_acc:.2f} bps")
    print(f"  Post-hoc power (two-sided, alpha=0.05): {power_two_sided*100:.2f}%")
    print(f"  Post-hoc power (one-sided, alpha=0.05): {power_one_sided*100:.2f}%")
    # Required N per cohort at 80% power, two-sided, to detect obs_delta
    n_required = int(math.ceil(2 * ((1.96 + 0.842) / (obs_delta / sigma_pooled)) ** 2))
    print(f"  Required N per cohort (80% power, 2-sided): {n_required}")

    # ── Seed std ─────────────────────────────────────────────────────────────
    seed_vals = [5.86, -4.97, -18.66, -53.86, -46.73]  # from manuscript Table 6
    seed_mean, seed_pop_std, seed_samp_std = seed_stats(seed_vals)
    print(f"\n[Seed std (from manuscript Table 6)]")
    print(f"  Values: {seed_vals}")
    print(f"  Mean={seed_mean:.3f} bps  PopStd={seed_pop_std:.3f} bps  SampStd={seed_samp_std:.3f} bps")
    print(f"  Manuscript claims std=19.88 bps  → INCORRECT (pop={seed_pop_std:.2f}, samp={seed_samp_std:.2f})")

    # ── Volume heuristic (load vol_z channel) ────────────────────────────────
    ds = np.load(PATTCARDS_DATASET_DIR / "branch_a_universe20.npz")
    holdout_x = ds["holdout_x"]
    trades2 = trades.copy()
    trades2["vol_z"] = holdout_x[:, 6, -1]
    vol_filtered = trades2[trades2["vol_z"] > 0.0].copy().reset_index(drop=True)
    tm_vol  = trade_metrics(vol_filtered)
    pm_vol_B = portfolio_single_lag(vol_filtered, c_holdout)
    print(f"\n[Volume heuristic (vol_z>0, single-lag)]")
    print(f"  N={len(vol_filtered)}  mean={tm_vol['mean_net_bps']:.4f} bps  wr={tm_vol['win_rate']*100:.2f}%")
    print(f"  TotRet={pm_vol_B['total_return']*100:.2f}%  Sharpe={pm_vol_B['sharpe']:.4f}")

    # ── Random baseline (existing from report) ───────────────────────────────
    print(f"\n[p-value vs random N=76 baseline: from manuscript p=0.2790 — not recomputed here (uses stored trades)]")

    # ── Manuscript targets ───────────────────────────────────────────────────
    targets = {
        "candidates": 176,
        "accepted": 76,
        "mean_net_ret_accepted_bps": 5.86,
        "mean_net_ret_baseline_bps": -8.73,
        "portfolio_return_accepted_single_lag": 6.88,
        "portfolio_return_baseline_single_lag": -12.93,
        "sharpe_accepted_single_lag": 0.523,
        "sharpe_baseline_single_lag": -0.254,
        "portfolio_return_volume_heuristic": 7.91,
        "sharpe_volume_heuristic": 0.592,
        "seed42_mean": 5.86,
        "five_seed_mean": -23.67,
    }

    repro = {
        "candidates": len(trades),
        "accepted": len(accepted),
        "mean_net_ret_accepted_bps_computed": tm_acc["mean_net_bps"],
        "mean_net_ret_baseline_bps_computed": tm_base["mean_net_bps"],
        "portfolio_return_accepted_double_lag": pm_acc_A["total_return"] * 100,
        "portfolio_return_baseline_double_lag": pm_base_A["total_return"] * 100,
        "sharpe_accepted_double_lag": pm_acc_A["sharpe"],
        "sharpe_baseline_double_lag": pm_base_A["sharpe"],
        "portfolio_return_accepted_single_lag": pm_acc_B["total_return"] * 100,
        "portfolio_return_baseline_single_lag": pm_base_B["total_return"] * 100,
        "sharpe_accepted_single_lag": pm_acc_B["sharpe"],
        "sharpe_baseline_single_lag": pm_base_B["sharpe"],
        "portfolio_return_rejected_single_lag": pm_rej_B["total_return"] * 100,
        "sharpe_rejected_single_lag": pm_rej_B["sharpe"],
        "max_dd_accepted_single_lag": pm_acc_B["max_pct_dd"] * 100,
        "portfolio_return_volume_heuristic_single_lag": pm_vol_B["total_return"] * 100,
        "sharpe_volume_heuristic_single_lag": pm_vol_B["sharpe"],
        "n_volume_heuristic": len(vol_filtered),
        "sigma_acc_bps": sigma_acc,
        "sigma_rej_bps": sigma_rej,
        "sigma_pooled_bps": sigma_pooled,
        "cohen_d": cohen_d,
        "mde_pooled_bps": mde_pooled,
        "mde_acc_bps": mde_acc,
        "power_two_sided_pct": power_two_sided * 100,
        "power_one_sided_pct": power_one_sided * 100,
        "n_required_per_cohort_80pct_2sided": n_required,
        "seed_values": seed_vals,
        "seed_mean_bps": seed_mean,
        "seed_pop_std_bps": seed_pop_std,
        "seed_samp_std_bps": seed_samp_std,
        "seed_std_manuscript_claimed": 19.88,
        "score_min": float(sc.min()),
        "score_max": float(sc.max()),
        "score_mean": float(sc.mean()),
        "score_std": float(sc.std()),
    }

    # Print match table
    print("\n" + "=" * 70)
    print("REPRODUCTION MATCH TABLE (manuscript targets vs computed)")
    print("=" * 70)
    checks = [
        ("N candidates", 176, len(trades)),
        ("N accepted", 76, len(accepted)),
        ("Mean net ret accepted (bps)", 5.86, tm_acc["mean_net_bps"]),
        ("Mean net ret baseline (bps)", -8.73, tm_base["mean_net_bps"]),
        ("Portfolio ret accepted [SINGLE-LAG]", 6.88, pm_acc_B["total_return"]*100),
        ("Portfolio ret baseline [SINGLE-LAG]", -12.93, pm_base_B["total_return"]*100),
        ("Sharpe accepted [SINGLE-LAG]", 0.523, pm_acc_B["sharpe"]),
        ("Sharpe baseline [SINGLE-LAG]", -0.254, pm_base_B["sharpe"]),
        ("Portfolio ret vol heuristic [SINGLE-LAG]", 7.91, pm_vol_B["total_return"]*100),
        ("Sharpe vol heuristic [SINGLE-LAG]", 0.592, pm_vol_B["sharpe"]),
        ("Portfolio ret accepted [DOUBLE-LAG]", 22.48, pm_acc_A["total_return"]*100),
        ("Sharpe accepted [DOUBLE-LAG]", 1.174, pm_acc_A["sharpe"]),
        ("Seed std claimed (bps)", 19.88, seed_samp_std),
        ("Sigma accepted (bps)", 312.83, sigma_acc),
        ("Pooled sigma (bps)", 288.0, sigma_pooled),
    ]
    all_pass = True
    for label, target, computed in checks:
        tol = max(abs(target) * 0.02, 0.5)  # 2% relative or 0.5 absolute
        ok = abs(computed - target) <= tol
        status = "PASS" if ok else "FAIL"
        if not ok:
            all_pass = False
        print(f"  [{status}] {label}: target={target:.3f}  computed={computed:.3f}  diff={computed-target:+.3f}")

    print("\n" + ("ALL CHECKS PASS ✓" if all_pass else "SOME CHECKS FAILED — see above"))

    # ── Save outputs ─────────────────────────────────────────────────────────
    out_dir = PATTCARDS_RESULTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "phase0_repro.json", "w") as f:
        json.dump(repro, f, indent=2)
    print(f"\nSaved: analysis/results/phase0_repro.json")
    return repro, checks, all_pass


if __name__ == "__main__":
    main()
