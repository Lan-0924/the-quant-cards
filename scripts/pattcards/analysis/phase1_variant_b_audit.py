"""Phase 1 Variant (b) Audit Script (Vectorized & Fast).

Computes and compares three execution models:
- Model A (Double-lag in evaluation_utils.py): raw_w starts at entry_time (t_break+1), then shift(1) -> effective entry at t_break+2
- Model B (Single-lag in generate_all_final_charts.py): raw_w starts at break_time (t_break), then shift(1) -> effective entry at close(t_break)
- Variant (b) (Open entry): entry at open(t_break+1), trade returns from open(t_break+1), portfolio weights active at t_break+1 with return from open(t_break+1)

Evaluates:
- Baseline (N=176)
- Accepted (N=76)
- Rejected (N=100)
- Volume Heuristic (vol_z > 0, N=113)
- Random Baseline (M=1,000 draws of N=76)
"""

from __future__ import annotations
import sys, math, json
from pathlib import Path
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[3]  # project root (pyproject.toml)
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from shared.paths import PATTCARDS_CNN_LOG_DIR, PATTCARDS_DATASET_DIR, PATTCARDS_RESULTS_DIR  # noqa: E402

from pattcards.market_data import MarketDataLoader
from pattcards.dataset.splits import T_HOLDOUT_START, T_HOLDOUT_END

PERIODS_PER_YEAR_1H = 8760.0

def trade_metrics(net_rets, gross_rets=None):
    n = len(net_rets)
    if n == 0:
        return dict(mean_net_bps=0.0, win_rate=0.0, profit_factor=0.0, gross_mean_bps=0.0)
    mean_bps = float(net_rets.mean() * 10000.0)
    gross_bps = float(gross_rets.mean() * 10000.0) if gross_rets is not None else 0.0
    wr = float((net_rets > 0).mean() * 100.0)
    pos = float(net_rets[net_rets > 0].sum())
    neg = float(abs(net_rets[net_rets < 0].sum()))
    pf = pos / neg if neg > 1e-12 else (float("inf") if pos > 0 else 0.0)
    return dict(mean_net_bps=mean_bps, win_rate=wr, profit_factor=pf, gross_mean_bps=gross_bps)

def portfolio_metrics(net_pnl):
    if len(net_pnl) < 2 or net_pnl.std() < 1e-12:
        return dict(total_return=float(net_pnl.sum()) * 100.0, sharpe=0.0, max_dd=0.0, volatility=0.0)
    vol = float(net_pnl.std() * math.sqrt(PERIODS_PER_YEAR_1H))
    mean_ret = float(net_pnl.mean())
    sharpe = float((mean_ret * math.sqrt(PERIODS_PER_YEAR_1H)) / (net_pnl.std() + 1e-12))
    eq = (1.0 + net_pnl).cumprod()
    peak = eq.cummax()
    dd = (peak - eq) / peak.where(peak > 1e-12)
    tot_ret = float(eq.iloc[-1] - 1.0) * 100.0
    max_dd = float(dd.max()) * 100.0
    return dict(total_return=tot_ret, sharpe=sharpe, max_dd=max_dd, volatility=vol * 100.0)

def sim_portfolio_core(held, asset_rets, target_w, cost_bps=6.0):
    turnover = (target_w - target_w.shift(1).fillna(0.0)).abs().sum(axis=1)
    fee = turnover * (cost_bps / 20000.0)
    pos_pnl = (held * asset_rets).sum(axis=1)
    net_pnl = (pos_pnl - fee).dropna()
    return portfolio_metrics(net_pnl)

def find_breakeven_fast(held, asset_rets, target_w, low_fee=0.0, high_fee=40.0):
    c_low, c_high = low_fee, high_fee
    turnover = (target_w - target_w.shift(1).fillna(0.0)).abs().sum(axis=1)
    pos_pnl = (held * asset_rets).sum(axis=1)
    for _ in range(25):
        c_mid = (c_low + c_high) / 2.0
        fee = turnover * (c_mid / 20000.0)
        net_pnl = (pos_pnl - fee).dropna()
        eq = (1.0 + net_pnl).cumprod()
        tot_ret = eq.iloc[-1] - 1.0
        if tot_ret > 0:
            c_low = c_mid
        else:
            c_high = c_mid
    return (c_low + c_high) / 2.0

def build_model_a_matrices(trades_df, close_mat):
    idx = close_mat.index
    symbols = trades_df["symbol"].unique()
    raw_w = pd.DataFrame(0.0, index=idx, columns=symbols)
    asset_rets = close_mat[symbols].pct_change(fill_method=None).fillna(0.0).copy()

    for _, tr in trades_df.iterrows():
        sym = tr["symbol"]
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
                        asset_rets.iloc[x_loc, asset_rets.columns.get_loc(sym)] = (tr["exit_price"] - prev) / prev
        except Exception:
            pass

    gross_w = raw_w.abs().sum(axis=1)
    target_w = raw_w.div(gross_w.where(gross_w > 1e-12), axis=0).fillna(0.0)
    held = target_w.shift(1).fillna(0.0)
    return held, asset_rets, target_w

def build_model_b_matrices(trades_df, close_mat):
    idx = close_mat.index
    symbols = trades_df["symbol"].unique()
    raw_w = pd.DataFrame(0.0, index=idx, columns=symbols)
    asset_rets = close_mat[symbols].pct_change(fill_method=None).fillna(0.0).copy()

    for _, tr in trades_df.iterrows():
        sym = tr["symbol"]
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
                        asset_rets.iloc[x_loc, asset_rets.columns.get_loc(sym)] = (tr["exit_price"] - prev) / prev
        except Exception:
            pass

    gross_w = raw_w.abs().sum(axis=1)
    target_w = raw_w.div(gross_w.where(gross_w > 1e-12), axis=0).fillna(0.0)
    held = target_w.shift(1).fillna(0.0)
    return held, asset_rets, target_w

def build_variant_b_matrices(trades_df, close_mat, open_mat):
    idx = close_mat.index
    symbols = trades_df["symbol"].unique()
    raw_w = pd.DataFrame(0.0, index=idx, columns=symbols)
    asset_rets = close_mat[symbols].pct_change(fill_method=None).fillna(0.0).copy()

    for _, tr in trades_df.iterrows():
        sym = tr["symbol"]
        e_t = tr["entry_time"]  # = break_time + 1h
        x_t = tr["exit_time"]
        dir_val = 1.0 if tr.get("pattern_type") == "IHS" else -1.0
        
        try:
            raw_w.loc[e_t:x_t, sym] = dir_val
            e_loc = idx.get_loc(e_t)
            x_loc = idx.get_loc(x_t)
            o_entry = open_mat.iloc[e_loc][sym]
            exit_p = tr["exit_price"]
            sym_col = asset_rets.columns.get_loc(sym)

            if e_loc == x_loc:
                if o_entry > 0:
                    asset_rets.iloc[e_loc, sym_col] = (exit_p - o_entry) / o_entry
            else:
                if o_entry > 0:
                    c_entry = close_mat.iloc[e_loc][sym]
                    asset_rets.iloc[e_loc, sym_col] = (c_entry - o_entry) / o_entry
                if x_loc > 0:
                    prev = close_mat.iloc[x_loc - 1][sym]
                    if prev > 0:
                        asset_rets.iloc[x_loc, sym_col] = (exit_p - prev) / prev
        except Exception:
            pass

    gross_w = raw_w.abs().sum(axis=1)
    target_w = raw_w.div(gross_w.where(gross_w > 1e-12), axis=0).fillna(0.0)
    # Weights active starting directly at e_t
    held = target_w.copy()
    return held, asset_rets, target_w

def main():
    print("=" * 80)
    print("PHASE 1 EXECUTION TIMING & 3-VARIANT SENSITIVITY AUDIT (FAST VECTORIZED)")
    print("=" * 80)

    loader = MarketDataLoader()
    o_mat, h_mat, l_mat, c_mat, v_mat = loader.load_ohlcv()
    c_holdout = c_mat.loc[T_HOLDOUT_START:T_HOLDOUT_END]
    o_holdout = o_mat.loc[T_HOLDOUT_START:T_HOLDOUT_END]

    trades = pd.read_parquet(PATTCARDS_CNN_LOG_DIR / "holdout_scored_trades.parquet")
    trades["break_time"] = pd.to_datetime(trades["break_time"], utc=True)
    trades["entry_time"] = pd.to_datetime(trades["entry_time"], utc=True)
    trades["exit_time"] = pd.to_datetime(trades["exit_time"], utc=True)

    # Load Volume Heuristic (vol_z > 0)
    ds = np.load(PATTCARDS_DATASET_DIR / "branch_a_universe20.npz")
    trades["vol_z"] = ds["holdout_x"][:, 6, -1]

    # Compute Variant (b) trade-level returns: entry_price = open[entry_time]
    open_entries = []
    for _, tr in trades.iterrows():
        sym = tr["symbol"]
        et = tr["entry_time"]
        o_val = o_mat.loc[et, sym]
        open_entries.append(o_val)
    trades["entry_price_open"] = open_entries

    dir_arr = np.where(trades["pattern_type"] == "IHS", 1.0, -1.0)
    trades["gross_ret_var_b"] = dir_arr * (trades["exit_price"] - trades["entry_price_open"]) / trades["entry_price_open"]
    trades["net_ret_var_b"] = trades["gross_ret_var_b"] - 0.0006

    trades["gross_ret_mod_b"] = trades["gross_return"]
    trades["net_ret_mod_b"] = trades["net_return_6bps"]

    accepted = trades[trades["decision"] == "ACCEPTED"].copy().reset_index(drop=True)
    rejected = trades[trades["decision"] == "REJECTED"].copy().reset_index(drop=True)
    baseline = trades.copy().reset_index(drop=True)
    volume = trades[trades["vol_z"] > 0.0].copy().reset_index(drop=True)

    print("\n1. PER-TRADE RETURN DECOMPOSITION (5 SAMPLE TRADES)")
    print("-" * 110)
    print(f"{'Symbol':10s} | {'Type':4s} | {'Break Close':11s} | {'Open(t+1)':10s} | {'Exit Price':10s} | {'Gap Ret (bps)':13s} | {'Model B Net':12s} | {'Variant (b) Net':14s}")
    print("-" * 110)

    sample_trades = accepted.head(5)
    decomp_samples = []
    for _, tr in sample_trades.iterrows():
        sym = tr["symbol"]
        ptype = tr["pattern_type"]
        bc = tr["entry_price"]
        eo = tr["entry_price_open"]
        xp = tr["exit_price"]
        dir_val = 1.0 if ptype == "IHS" else -1.0
        gap_ret_bps = dir_val * (eo - bc) / bc * 10000.0
        ret_b_bps = tr["net_ret_mod_b"] * 10000.0
        ret_varb_bps = tr["net_ret_var_b"] * 10000.0
        
        print(f"{sym:10s} | {ptype:4s} | {bc:11.5f} | {eo:10.5f} | {xp:10.5f} | {gap_ret_bps:+13.2f} | {ret_b_bps:+12.2f} | {ret_varb_bps:+14.2f}")
        decomp_samples.append({
            "symbol": sym,
            "type": ptype,
            "break_close": bc,
            "open_t1": eo,
            "exit_price": xp,
            "gap_ret_bps": gap_ret_bps,
            "model_b_net_bps": ret_b_bps,
            "variant_b_net_bps": ret_varb_bps,
            "exit_reason": tr["exit_reason"],
            "duration": tr["duration_bars"],
        })

    cohorts = [
        ("Accepted (N=76)", accepted),
        ("Rejected (N=100)", rejected),
        ("Baseline (N=176)", baseline),
        ("Volume Heuristic (N=113)", volume),
    ]

    results_table = []
    print("\n2. EVALUATION ACROSS ALL 3 EXECUTION MODELS")
    print("-" * 80)

    for name, c_df in cohorts:
        tm_mb = trade_metrics(c_df["net_ret_mod_b"], c_df["gross_ret_mod_b"])
        tm_vb = trade_metrics(c_df["net_ret_var_b"], c_df["gross_ret_var_b"])

        # Model A
        held_a, rets_a, tw_a = build_model_a_matrices(c_df, c_holdout)
        pm_a = sim_portfolio_core(held_a, rets_a, tw_a, cost_bps=6.0)
        be_a_port = find_breakeven_fast(held_a, rets_a, tw_a)
        be_a_trade = tm_mb["gross_mean_bps"]

        # Model B
        held_b, rets_b, tw_b = build_model_b_matrices(c_df, c_holdout)
        pm_b = sim_portfolio_core(held_b, rets_b, tw_b, cost_bps=6.0)
        be_b_port = find_breakeven_fast(held_b, rets_b, tw_b)
        be_b_trade = tm_mb["gross_mean_bps"]

        # Variant (b)
        held_vb, rets_vb, tw_vb = build_variant_b_matrices(c_df, c_holdout, o_holdout)
        pm_vb = sim_portfolio_core(held_vb, rets_vb, tw_vb, cost_bps=6.0)
        be_vb_port = find_breakeven_fast(held_vb, rets_vb, tw_vb)
        be_vb_trade = tm_vb["gross_mean_bps"]

        res_item = {
            "cohort": name,
            "model_a": {
                "trade_mean_net_bps": tm_mb["mean_net_bps"],
                "trade_wr": tm_mb["win_rate"],
                "profit_factor": tm_mb["profit_factor"],
                "port_total_return": pm_a["total_return"],
                "port_sharpe": pm_a["sharpe"],
                "port_max_dd": pm_a["max_dd"],
                "be_trade_bps": be_a_trade,
                "be_port_bps": be_a_port,
            },
            "model_b": {
                "trade_mean_net_bps": tm_mb["mean_net_bps"],
                "trade_wr": tm_mb["win_rate"],
                "profit_factor": tm_mb["profit_factor"],
                "port_total_return": pm_b["total_return"],
                "port_sharpe": pm_b["sharpe"],
                "port_max_dd": pm_b["max_dd"],
                "be_trade_bps": be_b_trade,
                "be_port_bps": be_b_port,
            },
            "variant_b": {
                "trade_mean_net_bps": tm_vb["mean_net_bps"],
                "trade_wr": tm_vb["win_rate"],
                "profit_factor": tm_vb["profit_factor"],
                "port_total_return": pm_vb["total_return"],
                "port_sharpe": pm_vb["sharpe"],
                "port_max_dd": pm_vb["max_dd"],
                "be_trade_bps": be_vb_trade,
                "be_port_bps": be_vb_port,
            },
        }
        results_table.append(res_item)
        print(f"[{name}]")
        print(f"  Model A:     TradeNet={tm_mb['mean_net_bps']:+6.2f} bps | PortTot={pm_a['total_return']:+6.2f}% | Sharpe={pm_a['sharpe']:+5.3f} | PortBE={be_a_port:5.2f} bps")
        print(f"  Model B:     TradeNet={tm_mb['mean_net_bps']:+6.2f} bps | PortTot={pm_b['total_return']:+6.2f}% | Sharpe={pm_b['sharpe']:+5.3f} | PortBE={be_b_port:5.2f} bps")
        print(f"  Variant (b): TradeNet={tm_vb['mean_net_bps']:+6.2f} bps | PortTot={pm_vb['total_return']:+6.2f}% | Sharpe={pm_vb['sharpe']:+5.3f} | PortBE={be_vb_port:5.2f} bps")

    # Random baseline
    np.random.seed(42)
    M = 1000
    n_acc = len(accepted)
    rand_means_mb = []
    rand_means_vb = []
    for _ in range(M):
        idx_s = np.random.choice(len(baseline), size=n_acc, replace=False)
        sub = baseline.iloc[idx_s]
        rand_means_mb.append(sub["net_ret_mod_b"].mean() * 10000.0)
        rand_means_vb.append(sub["net_ret_var_b"].mean() * 10000.0)

    p_val_cnn_mb = float(np.mean(np.array(rand_means_mb) >= accepted["net_ret_mod_b"].mean() * 10000.0))
    p_val_cnn_vb = float(np.mean(np.array(rand_means_vb) >= accepted["net_ret_var_b"].mean() * 10000.0))

    rand_summary = {
        "model_b": {
            "median_bps": float(np.median(rand_means_mb)),
            "p5_bps": float(np.percentile(rand_means_mb, 5)),
            "p95_bps": float(np.percentile(rand_means_mb, 95)),
            "p_val": p_val_cnn_mb,
        },
        "variant_b": {
            "median_bps": float(np.median(rand_means_vb)),
            "p5_bps": float(np.percentile(rand_means_vb, 5)),
            "p95_bps": float(np.percentile(rand_means_vb, 95)),
            "p_val": p_val_cnn_vb,
        }
    }
    print(f"\nRandom Baseline (N=76, M=1,000):")
    print(f"  Model B:     Median={rand_summary['model_b']['median_bps']:+6.2f} bps [5th: {rand_summary['model_b']['p5_bps']:+6.2f}, 95th: {rand_summary['model_b']['p95_bps']:+6.2f}] | p vs CNN = {p_val_cnn_mb:.4f}")
    print(f"  Variant (b): Median={rand_summary['variant_b']['median_bps']:+6.2f} bps [5th: {rand_summary['variant_b']['p5_bps']:+6.2f}, 95th: {rand_summary['variant_b']['p95_bps']:+6.2f}] | p vs CNN = {p_val_cnn_vb:.4f}")

    full_audit = {
        "decomposition_samples": decomp_samples,
        "results_table": results_table,
        "random_baseline": rand_summary,
    }

    with open(PATTCARDS_RESULTS_DIR / "phase1_variant_b_audit.json", "w") as f:
        json.dump(full_audit, f, indent=2, default=str)

    print("\nSaved: analysis/results/phase1_variant_b_audit.json")
    return full_audit

if __name__ == "__main__":
    main()
