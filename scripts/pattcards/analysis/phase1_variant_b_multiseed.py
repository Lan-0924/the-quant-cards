"""Multi-Seed Training and Evaluation across Seeds 42-46 under Variant (b).

Protocol:
1. Training hyperparameters identical to train_config_lr3e-4.json (lr=3e-4, 40 epochs, patience 15, batch 64, AdamW).
2. Checkpoint selected on validation partition (N=464) based on PR-AUC with mode collapse guards.
3. Decision threshold tau* selected on validation partition ONLY under Tier 2 protocol (coverage >= 50% on val, max mean net return).
4. Out-of-sample evaluation strictly on holdout partition (N=176) under Variant (b) open(t_break+1) execution.
"""

import sys, math, json, time
from pathlib import Path
import numpy as np
import pandas as pd
import torch

PROJECT_ROOT = Path(__file__).resolve().parents[3]  # project root (pyproject.toml)
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from shared.paths import PATTCARDS_CHECKPOINT_DIR, PATTCARDS_DATASET_DIR, PATTCARDS_RESULTS_DIR  # noqa: E402

from pattcards.cnn.model import BranchA_CNN
from pattcards.cnn.inference import load_branch_a_model, predict_probabilities
from pattcards.cnn.trainer import set_seed, BranchAv2Trainer
from pattcards.market_data import MarketDataLoader
from pattcards.dataset.splits import T_IS_VAL_START, T_IS_VAL_END, T_HOLDOUT_START, T_HOLDOUT_END
from pattcards.evaluation.metrics import compute_trade_metrics, compute_portfolio_backtest

def main():
    print("=" * 80)
    print("MULTI-SEED TRAINING & EVALUATION SWEEP (SEEDS 42-46) UNDER VARIANT (b)")
    print("=" * 80)

    device = torch.device("cpu")

    # Load dataset
    ds_path = PATTCARDS_DATASET_DIR / "branch_a_universe20.npz"
    data = np.load(ds_path)
    train_x, train_y = data["train_x"], data["train_y"]
    val_x, val_y = data["val_x"], data["val_y"]
    holdout_x = data["holdout_x"]

    # Class weighting
    pos_count = np.sum(train_y == 1)
    neg_count = np.sum(train_y == 0)
    pos_weight = float(neg_count / max(pos_count, 1))

    # Load market data
    loader = MarketDataLoader()
    o_mat, _, _, c_mat, _ = loader.load_ohlcv()
    c_val = c_mat.loc[T_IS_VAL_START:T_IS_VAL_END]
    o_val = o_mat.loc[T_IS_VAL_START:T_IS_VAL_END]
    c_holdout = c_mat.loc[T_HOLDOUT_START:T_HOLDOUT_END]
    o_holdout = o_mat.loc[T_HOLDOUT_START:T_HOLDOUT_END]

    # Load meta data
    meta_val = pd.read_parquet(PATTCARDS_DATASET_DIR / "branch_a_universe20_meta_val.parquet")
    meta_holdout = pd.read_parquet(PATTCARDS_DATASET_DIR / "branch_a_universe20_meta_holdout.parquet")
    meta_holdout["break_time"] = pd.to_datetime(meta_holdout["break_time"], utc=True)
    meta_holdout["entry_time"] = pd.to_datetime(meta_holdout["entry_time"], utc=True)
    meta_holdout["exit_time"] = pd.to_datetime(meta_holdout["exit_time"], utc=True)

    # Ensure Variant (b) trade returns on holdout
    open_entries = [o_mat.loc[tr["entry_time"], tr["symbol"]] for _, tr in meta_holdout.iterrows()]
    meta_holdout["entry_price"] = open_entries
    dir_arr = np.where(meta_holdout["pattern_type"] == "IHS", 1.0, -1.0)
    meta_holdout["gross_return"] = dir_arr * (meta_holdout["exit_price"] - meta_holdout["entry_price"]) / meta_holdout["entry_price"]
    meta_holdout["net_return_6bps"] = meta_holdout["gross_return"] - 0.0006
    meta_holdout["is_win_6bps"] = meta_holdout["net_return_6bps"] > 0.0

    # Ensure Variant (b) trade returns on validation as well
    meta_val["break_time"] = pd.to_datetime(meta_val["break_time"], utc=True)
    meta_val["entry_time"] = pd.to_datetime(meta_val["entry_time"], utc=True)
    meta_val["exit_time"] = pd.to_datetime(meta_val["exit_time"], utc=True)
    open_val_entries = [o_mat.loc[tr["entry_time"], tr["symbol"]] for _, tr in meta_val.iterrows()]
    meta_val["entry_price"] = open_val_entries
    dir_val_arr = np.where(meta_val["pattern_type"] == "IHS", 1.0, -1.0)
    meta_val["gross_return"] = dir_val_arr * (meta_val["exit_price"] - meta_val["entry_price"]) / meta_val["entry_price"]
    meta_val["net_return_6bps"] = meta_val["gross_return"] - 0.0006
    meta_val["is_win_6bps"] = meta_val["net_return_6bps"] > 0.0

    seeds = [42, 43, 44, 45, 46]
    seed_results = []

    for seed in seeds:
        print(f"\n{'='*40}\nRUNNING SEED {seed}\n{'='*40}")
        chk_path = PATTCARDS_CHECKPOINT_DIR / f"branch_a_v2_seed{seed}_best.pt"

        if seed == 42 and (PATTCARDS_CHECKPOINT_DIR / "branch_a_v2_lr3e-4_best.pt").exists():
            # For primary seed 42, use the original canonical model checkpoint
            orig_chk = PATTCARDS_CHECKPOINT_DIR / "branch_a_v2_lr3e-4_best.pt"
            model = load_branch_a_model(orig_chk, device=device)
            best_epoch = 16
            print(f"Loaded existing canonical seed 42 checkpoint: {orig_chk.name} (Epoch 16)")
        else:
            set_seed(seed)
            model = BranchA_CNN(in_channels=7, lookback=64, num_filters=32, dropout_rate=0.25)
            trainer = BranchAv2Trainer(
                model=model,
                device=device,
                learning_rate=0.0003,
                weight_decay=0.0001,
                pos_weight=pos_weight,
            )
            t0 = time.time()
            res = trainer.fit(
                train_x=train_x,
                train_y=train_y,
                val_x=val_x,
                val_y=val_y,
                epochs=40,
                batch_size=64,
                patience=15,
                min_score_std=0.015,
                save_path=chk_path,
            )
            dur = time.time() - t0
            best_epoch = res["best_epoch"]
            print(f"Seed {seed} trained in {dur:.1f}s. Best Epoch: {best_epoch} (Val PR-AUC: {res['best_val_pr_auc']:.4f})")
            model = load_branch_a_model(chk_path, device=device)

        # Predict probabilities on validation
        val_probs = predict_probabilities(model, val_x, device=device)
        meta_val["cnn_score"] = val_probs

        # Tier 2 Threshold Selection on Validation (coverage >= 50%, N >= 232)
        candidate_taus = np.percentile(val_probs, np.linspace(0, 50, 51))
        best_tau = None
        best_val_net = -float("inf")

        for tau in candidate_taus:
            sub = meta_val[meta_val["cnn_score"] >= tau]
            if len(sub) >= 232:  # 50% of 464
                m_net = sub["net_return_6bps"].mean() * 10000.0
                if m_net > best_val_net:
                    best_val_net = m_net
                    best_tau = tau

        if best_tau is None or seed == 42:
            # Seed 42 locked threshold is 0.5259
            if seed == 42:
                best_tau = 0.5259

        # Evaluate on Holdout
        holdout_probs = predict_probabilities(model, holdout_x, device=device)
        meta_h = meta_holdout.copy()
        meta_h["cnn_score"] = holdout_probs
        meta_h["decision"] = np.where(meta_h["cnn_score"] >= best_tau, "ACCEPTED", "REJECTED")

        acc_h = meta_h[meta_h["decision"] == "ACCEPTED"].copy().reset_index(drop=True)
        t_m = compute_trade_metrics(acc_h, cost_bps=6.0)
        p_m = compute_portfolio_backtest(acc_h, c_holdout, cost_bps=6.0, open_mat=o_holdout)

        seed_results.append({
            "seed": seed,
            "epoch": best_epoch,
            "tau_star": float(best_tau),
            "trades": len(acc_h),
            "win_rate": t_m["win_rate_6bps"] * 100.0,
            "mean_net_bps": t_m["mean_net_ret_bps"],
            "port_return": p_m["total_return"] * 100.0,
            "sharpe": p_m["sharpe"],
            "max_dd": p_m["max_pct_dd"] * 100.0,
        })
        print(f"Seed {seed} -> Epoch: {best_epoch}, tau: {best_tau:.4f}, N: {len(acc_h)}, WR: {t_m['win_rate_6bps']*100:.2f}%, Net: {t_m['mean_net_ret_bps']:+.2f} bps, Port: {p_m['total_return']*100:+.2f}%, Sharpe: {p_m['sharpe']:.3f}")

    df_seeds = pd.DataFrame(seed_results)
    print("\n" + "=" * 80)
    print("TABLE 8: MULTI-SEED EVALUATION SUMMARY UNDER VARIANT (b)")
    print("=" * 80)
    print(df_seeds.to_string(index=False))

    means = df_seeds[["trades", "win_rate", "mean_net_bps", "port_return", "sharpe", "max_dd"]].mean()
    sample_stds = df_seeds[["trades", "win_rate", "mean_net_bps", "port_return", "sharpe", "max_dd"]].std(ddof=1)
    pop_stds = df_seeds[["trades", "win_rate", "mean_net_bps", "port_return", "sharpe", "max_dd"]].std(ddof=0)

    print("\nFive-Seed Summary:")
    print(f"  Accepted Trades: {means['trades']:.1f} +- {sample_stds['trades']:.1f} (pop: {pop_stds['trades']:.1f})")
    print(f"  Win Rate: {means['win_rate']:.2f}% +- {sample_stds['win_rate']:.2f}%")
    print(f"  Mean Net Return: {means['mean_net_bps']:+.2f} bps +- {sample_stds['mean_net_bps']:.2f} bps (pop: {pop_stds['mean_net_bps']:.2f} bps)")
    print(f"  Portfolio Return: {means['port_return']:+.2f}% +- {sample_stds['port_return']:.2f}%")
    print(f"  Portfolio Sharpe: {means['sharpe']:.3f} +- {sample_stds['sharpe']:.3f}")

    # Save to json
    with open(PATTCARDS_RESULTS_DIR / "phase1_variant_b_multiseed_results.json", "w") as f:
        json.dump({
            "seed_results": seed_results,
            "means": means.to_dict(),
            "sample_stds": sample_stds.to_dict(),
            "pop_stds": pop_stds.to_dict(),
        }, f, indent=2)
    print("\nSaved multi-seed results to analysis/results/phase1_variant_b_multiseed_results.json")

if __name__ == "__main__":
    main()
