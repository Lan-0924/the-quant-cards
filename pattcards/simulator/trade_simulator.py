"""PattCards H&S baseline: run the detector over a universe and simulate the trades.

Evaluates the selected universes (default: Universe20, the final study; the original runner
also covered):
- Universe20 (150 liquid symbols)
- Universe50 (277 symbols)
- Universe80 (355 symbols)
- Universe100 (392 symbols)

Using the established canonical baseline:
- Timeframe: 1-hour (1H)
- Detector parameters: order=6, early_find=False (immutable find_hs_patterns)
- Execution: Causal entry at close[break_idx] = open[break_idx + 1]
- Exit rule: Phase 3 OHLC Intrabar Adverse Execution (SL prioritized on dual-breach, gap slippage)
- Partitions:
  - Warm-up: Historical data < 2022-01-01 (0 PnL attribution)
  - In-Sample (IS): 2022-01-01 00:00:00 UTC through 2026-03-31 23:59:59 UTC
  - Test Period: 2026-04-01 00:00:00 UTC through 2026-09-29 23:59:59 UTC
- Costs: 6 bps round-trip (3 bps per side)
- Resolves D-02 by evaluating reconciled portfolio returns where exit bar uses exact fill price.
"""

from __future__ import annotations

import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

import time
from pathlib import Path
from unittest.mock import MagicMock

# Non-invasive mock of mplfinance
if "mplfinance" not in sys.modules:
    sys.modules["mplfinance"] = MagicMock()


import numpy as np
import pandas as pd

from shared.paths import PATTCARDS_DETECTOR_DIR
from pattcards.detector.adapter import QuantCardHSAdapter
from shared.evaluation.metrics import (
    PERIODS_PER_YEAR_1H,
    annualized_volatility,
    cagr,
    equity_curve,
    max_drawdown,
    sharpe_ratio,
    turnover_series,
)

# Outputs: candidate patterns + simulated trades (inputs of the CNN dataset) and summary tables.
DATA_DIR = PATTCARDS_DETECTOR_DIR
RESULTS_DIR = PATTCARDS_DETECTOR_DIR / "results"

# Canonical boundary dates (UTC)
T_WARMUP_END = pd.Timestamp("2021-12-31 23:59:59.999", tz="UTC")
T_IS_START = pd.Timestamp("2022-01-01 00:00:00", tz="UTC")
T_IS_END = pd.Timestamp("2026-03-31 23:59:59.999", tz="UTC")
T_TEST_START = pd.Timestamp("2026-04-01 00:00:00", tz="UTC")
T_TEST_END = pd.Timestamp("2026-09-29 23:59:59.999", tz="UTC")


def evaluate_ohlc_adverse_trades(
    patterns_df: pd.DataFrame,
    o_mat: pd.DataFrame,
    h_mat: pd.DataFrame,
    l_mat: pd.DataFrame,
    c_mat: pd.DataFrame,
    cost_bps: float = 6.0,
) -> pd.DataFrame:
    """Evaluates patterns using canonical Phase 3 OHLC adverse execution."""
    if patterns_df.empty:
        return pd.DataFrame()

    outcomes = []
    round_trip_cost = cost_bps / 10000.0

    symbols_needed = patterns_df["symbol"].unique()
    sym_cache = {}
    for sym in symbols_needed:
        if sym in c_mat.columns:
            o_s = o_mat[sym].dropna()
            h_s = h_mat[sym].dropna()
            l_s = l_mat[sym].dropna()
            c_s = c_mat[sym].dropna()
            common_idx = c_s.index.intersection(o_s.index).intersection(h_s.index).intersection(l_s.index)
            if len(common_idx) > 0:
                sym_cache[sym] = {
                    "open": o_s.loc[common_idx].to_numpy(),
                    "high": h_s.loc[common_idx].to_numpy(),
                    "low": l_s.loc[common_idx].to_numpy(),
                    "close": c_s.loc[common_idx].to_numpy(),
                    "index": common_idx,
                    "idx_map": {ts: i for i, ts in enumerate(common_idx)},
                }

    for _, pat in patterns_df.iterrows():
        sym = pat["symbol"]
        if sym not in sym_cache:
            continue

        c_data = sym_cache[sym]
        idx_map = c_data["idx_map"]
        break_time = pat["break_time"]
        if break_time not in idx_map:
            continue

        break_idx = idx_map[break_time]
        entry_idx = break_idx + 1
        if entry_idx >= len(c_data["index"]):
            continue

        entry_time = c_data["index"][entry_idx]
        entry_price = c_data["close"][break_idx]  # Causal entry price
        direction = 1.0 if pat["pattern_type"] == "IHS" else -1.0
        head_width = int(pat["head_width"])
        stop_p = float(pat["stop_price"])
        target_p = float(pat["target_price"])

        exit_idx = entry_idx
        exit_reason = "timeout"
        exit_price = c_data["close"][entry_idx]
        is_dual_breach = False

        n_steps = min(head_width, len(c_data["index"]) - entry_idx)

        for step in range(n_steps):
            curr_i = entry_idx + step
            b_o = c_data["open"][curr_i]
            b_h = c_data["high"][curr_i]
            b_l = c_data["low"][curr_i]
            b_c = c_data["close"][curr_i]

            if direction > 0:  # Long (IHS)
                tp_hit = b_h >= target_p
                sl_hit = b_l <= stop_p

                if tp_hit and sl_hit:
                    # Adverse resolution: Stop Loss hit first
                    is_dual_breach = True
                    exit_idx = curr_i
                    exit_reason = "stop_loss"
                    exit_price = min(b_o, stop_p)  # gap slippage
                    break
                elif sl_hit:
                    exit_idx = curr_i
                    exit_reason = "stop_loss"
                    exit_price = min(b_o, stop_p)
                    break
                elif tp_hit:
                    exit_idx = curr_i
                    exit_reason = "take_profit"
                    exit_price = max(b_o, target_p)
                    break

            else:  # Short (HS)
                tp_hit = b_l <= target_p
                sl_hit = b_h >= stop_p

                if tp_hit and sl_hit:
                    # Adverse resolution: Stop Loss hit first
                    is_dual_breach = True
                    exit_idx = curr_i
                    exit_reason = "stop_loss"
                    exit_price = max(b_o, stop_p)  # gap slippage
                    break
                elif sl_hit:
                    exit_idx = curr_i
                    exit_reason = "stop_loss"
                    exit_price = max(b_o, stop_p)
                    break
                elif tp_hit:
                    exit_idx = curr_i
                    exit_reason = "take_profit"
                    exit_price = min(b_o, target_p)
                    break
        else:
            # Timeout
            exit_idx = min(entry_idx + head_width - 1, len(c_data["index"]) - 1)
            exit_reason = "timeout"
            exit_price = c_data["close"][exit_idx]

        exit_time = c_data["index"][exit_idx]
        duration = exit_idx - entry_idx + 1

        if direction > 0:
            arith_ret = (exit_price - entry_price) / entry_price
        else:
            arith_ret = (entry_price - exit_price) / entry_price

        net_ret_0 = arith_ret
        net_ret_6 = arith_ret - round_trip_cost

        outcomes.append({
            "symbol": sym,
            "pattern_type": pat["pattern_type"],
            "break_time": break_time,
            "entry_time": entry_time,
            "exit_time": exit_time,
            "duration_bars": duration,
            "exit_reason": exit_reason,
            "entry_price": entry_price,
            "exit_price": exit_price,
            "stop_price": stop_p,
            "target_price": target_p,
            "is_dual_breach": is_dual_breach,
            "gross_return": arith_ret,
            "cost_0bps": 0.0,
            "net_return_0bps": net_ret_0,
            "cost_6bps": round_trip_cost,
            "net_return_6bps": net_ret_6,
            "is_win_0bps": net_ret_0 > 0,
            "is_win_6bps": net_ret_6 > 0,
        })

    return pd.DataFrame(outcomes)


def backtest_portfolio_reconciled(
    trades_df: pd.DataFrame,
    close_mat: pd.DataFrame,
    cost_bps: float = 6.0,
    reconcile_d02: bool = True,
) -> dict:
    """Portfolio backtest with D-02 intrabar fill reconciliation.
    
    If reconcile_d02=True: on the exit bar of a trade, the bar return uses the exact
    fill price (exit_price), ensuring exact telescoping identity with trade returns.
    """
    if trades_df.empty:
        return {}

    idx = close_mat.index
    symbols = close_mat.columns

    # 1. Build position weight matrix W
    raw_w = pd.DataFrame(0.0, index=idx, columns=symbols)
    # Effective asset return matrix (defaults to close.pct_change())
    asset_rets = close_mat.pct_change(fill_method=None).fillna(0.0).copy()

    for _, tr in trades_df.iterrows():
        sym = tr["symbol"]
        if sym not in raw_w.columns:
            continue
        e_t = tr["entry_time"]
        x_t = tr["exit_time"]
        direction = 1.0 if tr["pattern_type"] == "IHS" else -1.0
        
        try:
            raw_w.loc[e_t:x_t, sym] = direction
            if reconcile_d02:
                # Find the previous bar before exit_time to compute realized return on exit bar
                x_loc = idx.get_loc(x_t)
                if x_loc > 0:
                    prev_close = close_mat.iloc[x_loc - 1][sym]
                    if prev_close > 0:
                        # Intrabar realized return on exit bar
                        asset_rets.iloc[x_loc, close_mat.columns.get_loc(sym)] = (tr["exit_price"] - prev_close) / prev_close
        except Exception:
            pass

    # 2. Canonical QuantCard scaling: rescaled unit gross
    gross_w = raw_w.abs().sum(axis=1)
    target_w = raw_w.div(gross_w.where(gross_w > 1e-12), axis=0).fillna(0.0)
    held = target_w.shift(1).fillna(0.0)

    # 3. PnL and turnover
    turnover = turnover_series(held)
    fee = turnover * (cost_bps / 20000.0)
    pos_pnl = (held * asset_rets).sum(axis=1)
    net_pnl = pos_pnl - fee

    # Metrics
    clean_pnl = net_pnl.dropna()
    total_ret = float(clean_pnl.sum())
    cagr_val = cagr(clean_pnl, PERIODS_PER_YEAR_1H)
    sharpe_val = sharpe_ratio(clean_pnl, PERIODS_PER_YEAR_1H)
    vol_val = annualized_volatility(clean_pnl, PERIODS_PER_YEAR_1H)
    mdd_dollar = max_drawdown(clean_pnl)

    # Funded compounded equity
    eq_curve = [1.0]
    for r in clean_pnl:
        next_eq = eq_curve[-1] * (1.0 + r)
        eq_curve.append(max(0.0, next_eq))
    eq_series = pd.Series(eq_curve[1:], index=idx)
    peak = eq_series.cummax()
    pct_dd = float(((peak - eq_series).div(peak.where(peak > 1e-12))).max())
    funded_tot_ret = float(eq_series.iloc[-1] - 1.0)

    return {
        "periods": len(clean_pnl),
        "active_bars": int((held.abs().sum(axis=1) > 1e-12).sum()),
        "total_return": total_ret,
        "funded_total_return": funded_tot_ret,
        "cagr": cagr_val,
        "sharpe": sharpe_val,
        "volatility": vol_val,
        "max_dollar_dd": mdd_dollar,
        "max_pct_dd": pct_dd,
        "mean_turnover": float(turnover.mean()),
        "mean_exposure": float(held.abs().sum(axis=1).mean()),
    }


#: Universe used by the final PattCards study (Branch A v2). The original runner also
#: evaluated Universe50/80/100; pass them explicitly to reproduce that comparison.
DEFAULT_UNIVERSES: tuple[str, ...] = ("Universe20",)


def run_all_universes_pipeline(universes: tuple[str, ...] = DEFAULT_UNIVERSES):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    print("=" * 80)
    print("H&S BASELINE BACKTEST (detector + OHLC trade simulator)")
    print(f"Universes: {', '.join(universes)}")
    print("=" * 80)

    adapter = QuantCardHSAdapter()
    print("Loading wide OHLC matrices (50,352 hours x 530 symbols)...")
    t0 = time.time()
    o_mat = adapter.load_matrix("open", "1h", "last")
    h_mat = adapter.load_matrix("high", "1h", "last")
    l_mat = adapter.load_matrix("low", "1h", "last")
    c_mat = adapter.load_matrix("close", "1h", "last")
    print(f"Loaded OHLC matrices in {time.time() - t0:.2f}s")

    all_comparison_rows = []
    all_reconciliation_rows = []

    for u_name in universes:
        print(f"\n{'='*60}\nPROCESSING UNIVERSE: {u_name}\n{'='*60}")
        u_id = f"{u_name}_2021-2026"
        m_path = adapter.matrix_dir / f"membership__{u_id}.parquet"
        if not m_path.exists():
            raise FileNotFoundError(f"Membership file missing for {u_name}: {m_path}")
        
        m_df = pd.read_parquet(m_path)
        symbols = m_df.columns.tolist()
        n_eligible_symbols = len(symbols)
        print(f"  Eligible symbols across 2021-2026: {n_eligible_symbols}")

        # 1. Pattern Detection (or load verified cache if identical)
        pat_cache_path = DATA_DIR / f"{u_name.lower()}_patterns.parquet"
        t_det0 = time.time()
        print(f"  Running immutable H&S detector (order=6, early_find=False)...")
        patterns_df = adapter.detect_universe(symbols, order=6, early_find=False, universe_id=u_id)
        patterns_df.to_parquet(pat_cache_path)
        
        in_univ_patterns = patterns_df[patterns_df["in_universe"] == True].copy().reset_index(drop=True)
        t_det = time.time() - t0
        print(f"  Detected {len(patterns_df)} total patterns, {len(in_univ_patterns)} In-Universe Actionable ({time.time() - t_det0:.2f}s)")

        # 2. Evaluate Trades with Phase 3 OHLC Adverse Execution
        print(f"  Executing trades via Phase 3 OHLC Adverse Engine (SL prioritized, gap slippage)...")
        trades_df = evaluate_ohlc_adverse_trades(in_univ_patterns, o_mat, h_mat, l_mat, c_mat, cost_bps=6.0)
        trades_cache_path = DATA_DIR / f"{u_name.lower()}_trades.parquet"
        trades_df.to_parquet(trades_cache_path)
        print(f"  Evaluated {len(trades_df)} total trades.")

        # 3. Partition Analysis
        partitions = [
            ("Warmup (2021)", trades_df["entry_time"] <= T_WARMUP_END, trades_df["entry_time"].min(), T_WARMUP_END),
            ("In-Sample (IS: 2022-2026Q1)", (trades_df["entry_time"] >= T_IS_START) & (trades_df["entry_time"] <= T_IS_END), T_IS_START, T_IS_END),
            ("Test Period (2026Q2-Q3)", (trades_df["entry_time"] >= T_TEST_START) & (trades_df["entry_time"] <= T_TEST_END), T_TEST_START, T_TEST_END),
            ("Full Pooled (2021-2026)", pd.Series(True, index=trades_df.index), trades_df["entry_time"].min(), trades_df["exit_time"].max()),
        ]

        # Check boundary crossings
        cross_warmup = trades_df[(trades_df["entry_time"] <= T_WARMUP_END) & (trades_df["exit_time"] >= T_IS_START)]
        cross_test = trades_df[(trades_df["entry_time"] <= T_IS_END) & (trades_df["exit_time"] >= T_TEST_START)]
        print(f"  Boundary Crossings: Warmup->IS: {len(cross_warmup)}, IS->Test: {len(cross_test)}")

        for part_label, mask, p_start, p_end in partitions:
            sub_trades = trades_df[mask].copy().reset_index(drop=True)
            n_trades = len(sub_trades)
            if n_trades == 0:
                continue

            n_long = int((sub_trades["pattern_type"] == "IHS").sum())
            n_short = int((sub_trades["pattern_type"] == "HS").sum())

            # Trade-level metrics
            wr_0 = float(sub_trades["is_win_0bps"].mean())
            wr_6 = float(sub_trades["is_win_6bps"].mean())
            mean_ret_0 = float(sub_trades["net_return_0bps"].mean())
            mean_ret_6 = float(sub_trades["net_return_6bps"].mean())
            tot_ret_0 = float(sub_trades["net_return_0bps"].sum())
            tot_ret_6 = float(sub_trades["net_return_6bps"].sum())

            pos_pnl_6 = sub_trades.loc[sub_trades["net_return_6bps"] > 0, "net_return_6bps"].sum()
            neg_pnl_6 = abs(sub_trades.loc[sub_trades["net_return_6bps"] < 0, "net_return_6bps"].sum())
            pf_6 = float(pos_pnl_6 / neg_pnl_6) if neg_pnl_6 > 1e-12 else np.nan

            exit_reasons = sub_trades["exit_reason"].value_counts().to_dict()
            tp_pct = exit_reasons.get("take_profit", 0) / n_trades * 100.0
            sl_pct = exit_reasons.get("stop_loss", 0) / n_trades * 100.0
            to_pct = exit_reasons.get("timeout", 0) / n_trades * 100.0
            dual_count = int(sub_trades["is_dual_breach"].sum())

            # Portfolio Backtests:
            # Slice close matrix to the partition
            slice_c = c_mat.loc[p_start:p_end]
            
            # A. Reconciled Portfolio (resolving D-02)
            bt_rec_6 = backtest_portfolio_reconciled(sub_trades, slice_c, cost_bps=6.0, reconcile_d02=True)
            bt_rec_0 = backtest_portfolio_reconciled(sub_trades, slice_c, cost_bps=0.0, reconcile_d02=True)
            
            # B. Unadjusted Close-to-Close Portfolio (Legacy Phase 3)
            bt_unadj_6 = backtest_portfolio_reconciled(sub_trades, slice_c, cost_bps=6.0, reconcile_d02=False)

            comp_row = {
                "Universe": u_name,
                "Partition": part_label,
                "Eligible_Symbols": n_eligible_symbols,
                "Detected_Patterns": len(patterns_df),
                "In_Univ_Patterns": len(in_univ_patterns),
                "Trades": n_trades,
                "Long_Trades": n_long,
                "Short_Trades": n_short,
                "Win_Rate_0bps": wr_0,
                "Win_Rate_6bps": wr_6,
                "Profit_Factor_6bps": pf_6,
                "Mean_Net_Ret_0bps_bps": mean_ret_0 * 10000.0,
                "Mean_Net_Ret_6bps_bps": mean_ret_6 * 10000.0,
                "Total_Trade_Ret_6bps": tot_ret_6,
                "Avg_Duration_Bars": float(sub_trades["duration_bars"].mean()),
                "TP_Pct": tp_pct,
                "SL_Pct": sl_pct,
                "Timeout_Pct": to_pct,
                "Dual_Breaches": dual_count,
                # Portfolio metrics (Reconciled D-02)
                "Port_Sharpe_0bps": bt_rec_0.get("sharpe", np.nan),
                "Port_Sharpe_6bps": bt_rec_6.get("sharpe", np.nan),
                "Port_Total_Ret_6bps": bt_rec_6.get("total_return", np.nan),
                "Port_Funded_Ret_6bps": bt_rec_6.get("funded_total_return", np.nan),
                "Port_Vol_6bps": bt_rec_6.get("volatility", np.nan),
                "Port_Max_Dollar_DD": bt_rec_6.get("max_dollar_dd", np.nan),
                "Port_Max_Pct_DD": bt_rec_6.get("max_pct_dd", np.nan),
                "Port_Mean_Turnover": bt_rec_6.get("mean_turnover", np.nan),
                "Port_Mean_Exposure": bt_rec_6.get("mean_exposure", np.nan),
                # Legacy unadjusted comparison
                "Legacy_Unadj_Sharpe_6bps": bt_unadj_6.get("sharpe", np.nan),
            }
            all_comparison_rows.append(comp_row)

            # Audit reconciliation row
            recon_row = {
                "Universe": u_name,
                "Partition": part_label,
                "Trades": n_trades,
                "Trade_Net_Ret_Sum": tot_ret_6,
                "Port_Reconciled_Ret": bt_rec_6.get("total_return", np.nan),
                "Port_Legacy_Unadj_Ret": bt_unadj_6.get("total_return", np.nan),
                "D02_Impact_On_Return": bt_rec_6.get("total_return", 0.0) - bt_unadj_6.get("total_return", 0.0),
                "D02_Impact_On_Sharpe": bt_rec_6.get("sharpe", 0.0) - bt_unadj_6.get("sharpe", 0.0),
            }
            all_reconciliation_rows.append(recon_row)

    comp_df = pd.DataFrame(all_comparison_rows)
    comp_df.to_csv(RESULTS_DIR / "all_universes_comparison_table.csv", index=False)

    recon_df = pd.DataFrame(all_reconciliation_rows)
    recon_df.to_csv(RESULTS_DIR / "all_universes_reconciliation_audit.csv", index=False)

    print("\n" + "=" * 80)
    print("ALL-UNIVERSE BASELINE BACKTEST SUMMARY TABLE (NET OF 6 BPS):")
    print("=" * 80)

    # Filter to IS and Test Period for headline display
    disp = comp_df[comp_df["Partition"].isin(["In-Sample (IS: 2022-2026Q1)", "Test Period (2026Q2-Q3)"])].copy()
    display_cols = [
        "Universe", "Partition", "Trades", "Long_Trades", "Short_Trades", "Win_Rate_6bps",
        "Profit_Factor_6bps", "Mean_Net_Ret_6bps_bps", "Port_Sharpe_6bps", "Port_Max_Pct_DD",
        "Port_Total_Ret_6bps", "Port_Mean_Exposure"
    ]
    disp_table = disp[display_cols].copy()
    disp_table["Win_Rate_6bps"] = (disp_table["Win_Rate_6bps"] * 100.0).round(2).astype(str) + "%"
    disp_table["Profit_Factor_6bps"] = disp_table["Profit_Factor_6bps"].round(3)
    disp_table["Mean_Net_Ret_6bps_bps"] = disp_table["Mean_Net_Ret_6bps_bps"].round(2).astype(str) + " bps"
    disp_table["Port_Sharpe_6bps"] = disp_table["Port_Sharpe_6bps"].round(3)
    disp_table["Port_Max_Pct_DD"] = (disp_table["Port_Max_Pct_DD"] * 100.0).round(2).astype(str) + "%"
    disp_table["Port_Total_Ret_6bps"] = (disp_table["Port_Total_Ret_6bps"] * 100.0).round(2).astype(str) + "%"
    disp_table["Port_Mean_Exposure"] = disp_table["Port_Mean_Exposure"].round(2)

    print(disp_table.to_string(index=False))

    print("\n" + "=" * 80)
    print("D-02 RECONCILIATION AUDIT (RECONCILED INTRABAR VS UNADJUSTED CLOSE):")
    print("=" * 80)
    print(recon_df.to_string(index=False))


if __name__ == "__main__":
    run_all_universes_pipeline()
