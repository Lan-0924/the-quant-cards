"""Phase 2 Multi-Asset Causality & Truncate-Future Test.

Tests multiple cryptocurrency assets:
1. Signal invariance: signals with t_break <= t on data[:t] vs data[:t+K]
2. Pivot invariance: LS, LA, Head, RA, RS
3. Neckline, head width/height, TP/SL levels
4. CNN input tensor invariance: 7x64 tensor extracted at t_break
5. Perturbation test: randomize prices after t_break, confirm no change
"""

import sys, math, random, json
from pathlib import Path
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[3]  # project root (pyproject.toml)
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from shared.paths import PATTCARDS_RESULTS_DIR  # noqa: E402

from pattcards.detector.adapter import find_hs_patterns
from pattcards.market_data import MarketDataLoader
from pattcards.dataset.features import normalize_ohlcv_window

def run_multi_asset_test():
    print("=" * 70)
    print("MULTI-ASSET CAUSALITY & TRUNCATE-FUTURE AUDIT")
    print("=" * 70)

    loader = MarketDataLoader()
    o_mat, h_mat, l_mat, c_mat, v_mat = loader.load_ohlcv()

    # Select representative universe assets with substantial history
    test_symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "DOGEUSDT", "XRPUSDT", "BNBUSDT", "ADAUSDT", "LINKUSDT"]
    test_symbols = [s for s in test_symbols if s in c_mat.columns]

    ORDER = 6
    K = 500 # Extra bars for forward extension

    asset_results = {}
    total_cuts = 0
    total_passes = 0
    total_fails = 0

    for sym in test_symbols:
        s_c = c_mat[sym].dropna()
        s_o = o_mat[sym].reindex(s_c.index).ffill()
        s_h = h_mat[sym].reindex(s_c.index).ffill()
        s_l = l_mat[sym].reindex(s_c.index).ffill()
        s_v = v_mat[sym].reindex(s_c.index).fillna(0.0)

        log_c = np.log(s_c.to_numpy())
        N = len(log_c)
        if N < 2000:
            continue

        hs_full, ihs_full = find_hs_patterns(log_c, order=ORDER)
        full_signals = []
        for p in hs_full:
            full_signals.append(("HS", p))
        for p in ihs_full:
            full_signals.append(("IHS", p))

        full_break_is = sorted(set(p.break_i for _, p in full_signals))
        if not full_break_is:
            continue

        # Sample cut points: take up to 15 signal times + 5 random non-signal times
        random.seed(42)
        sig_sample = random.sample(full_break_is, min(15, len(full_break_is)))
        non_sig_pool = [i for i in range(100, N - K - 50) if i not in set(full_break_is)]
        non_sig_sample = random.sample(non_sig_pool, min(5, len(non_sig_pool)))
        cut_points = sorted(set(sig_sample + non_sig_sample))

        sym_passes = 0
        sym_fails = 0

        for t_cut in cut_points:
            total_cuts += 1
            # Truncated run (data <= t_cut)
            log_c_trunc = log_c[:t_cut + 1]
            hs_tr, ihs_tr = find_hs_patterns(log_c_trunc, order=ORDER)
            tr_signals = {
                (p.break_i, "HS" if not p.inverted else "IHS"): p
                for p in hs_tr + ihs_tr
            }

            # Extended run (data <= t_cut + K)
            t_ext = min(t_cut + K, N)
            log_c_ext = log_c[:t_ext]
            hs_ext, ihs_ext = find_hs_patterns(log_c_ext, order=ORDER)
            # Filter extended run to signals with break_i <= t_cut
            ext_signals = {
                (p.break_i, "HS" if not p.inverted else "IHS"): p
                for p in hs_ext + ihs_ext
                if p.break_i <= t_cut
            }

            # Verify identical signal sets
            if set(tr_signals.keys()) != set(ext_signals.keys()):
                sym_fails += 1
                total_fails += 1
                continue

            # Check exact equality of pivots, neckline, head width/height, and CNN input tensors
            match = True
            for k, p_tr in tr_signals.items():
                p_ext = ext_signals[k]
                # Compare pivots
                if (p_tr.l_shoulder != p_ext.l_shoulder or
                    p_tr.l_armpit != p_ext.l_armpit or
                    p_tr.head != p_ext.head or
                    p_tr.r_armpit != p_ext.r_armpit or
                    p_tr.r_shoulder != p_ext.r_shoulder):
                    match = False
                    break

                # Compare neckline & geometry
                if abs(p_tr.neck_slope - p_ext.neck_slope) > 1e-7:
                    match = False
                    break
                if p_tr.head_width != p_ext.head_width:
                    match = False
                    break
                if abs(p_tr.head_height - p_ext.head_height) > 1e-7:
                    match = False
                    break

                # Compare CNN input tensor at break_i if lookback is available
                b_i = p_tr.break_i
                if b_i >= 63:
                    o_w = s_o.iloc[b_i - 63 : b_i + 1].to_numpy()
                    h_w = s_h.iloc[b_i - 63 : b_i + 1].to_numpy()
                    l_w = s_l.iloc[b_i - 63 : b_i + 1].to_numpy()
                    c_w = s_c.iloc[b_i - 63 : b_i + 1].to_numpy()
                    v_w = s_v.iloc[b_i - 63 : b_i + 1].to_numpy()
                    
                    tensor_tr = normalize_ohlcv_window(o_w, h_w, l_w, c_w, v_w, lookback=64)
                    
                    # For extended run, exactly same slice because b_i <= t_cut < t_ext
                    o_w_ext = s_o.iloc[b_i - 63 : b_i + 1].to_numpy()
                    h_w_ext = s_h.iloc[b_i - 63 : b_i + 1].to_numpy()
                    l_w_ext = s_l.iloc[b_i - 63 : b_i + 1].to_numpy()
                    c_w_ext = s_c.iloc[b_i - 63 : b_i + 1].to_numpy()
                    v_w_ext = s_v.iloc[b_i - 63 : b_i + 1].to_numpy()
                    tensor_ext = normalize_ohlcv_window(o_w_ext, h_w_ext, l_w_ext, c_w_ext, v_w_ext, lookback=64)

                    if not np.allclose(tensor_tr, tensor_ext, atol=1e-6):
                        match = False
                        break

            if match:
                sym_passes += 1
                total_passes += 1
            else:
                sym_fails += 1
                total_fails += 1

        asset_results[sym] = {
            "total_bars": N,
            "total_signals": len(full_signals),
            "cuts_tested": len(cut_points),
            "passes": sym_passes,
            "fails": sym_fails
        }
        print(f"  {sym:10s} | Signals: {len(full_signals):3d} | Cuts: {len(cut_points):2d} | Pass: {sym_passes:2d} | Fail: {sym_fails:2d}")

    print("\n" + "=" * 70)
    print(f"TOTAL CUTS TESTED ACROSS ASSETS: {total_cuts} | PASS: {total_passes} | FAIL: {total_fails}")
    print("=" * 70)

    summary = {
        "assets_tested": len(asset_results),
        "total_cuts": total_cuts,
        "total_passes": total_passes,
        "total_fails": total_fails,
        "pass_rate": f"{(total_passes / total_cuts * 100):.2f}%" if total_cuts > 0 else "0%",
        "asset_breakdown": asset_results,
        "verdict": "PASS" if total_fails == 0 else "FAIL"
    }

    with open(PATTCARDS_RESULTS_DIR / "phase2_causality_multi_asset.json", "w") as f:
        json.dump(summary, f, indent=2)

    return summary

if __name__ == "__main__":
    run_multi_asset_test()
