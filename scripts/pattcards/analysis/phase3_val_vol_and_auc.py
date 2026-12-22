import sys
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score, average_precision_score

PROJECT_ROOT = Path(__file__).resolve().parents[3]  # project root (pyproject.toml)
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from shared.paths import PATTCARDS_CNN_LOG_DIR, PATTCARDS_DATASET_DIR  # noqa: E402

from pattcards.market_data import MarketDataLoader
from pattcards.dataset.splits import T_IS_VAL_START, T_IS_VAL_END, T_HOLDOUT_START, T_HOLDOUT_END
from pattcards.evaluation.metrics import compute_trade_metrics, compute_portfolio_backtest

# Load data
loader = MarketDataLoader()
o_mat, _, _, c_mat, _ = loader.load_ohlcv()
c_val = c_mat.loc[T_IS_VAL_START:T_IS_VAL_END]
o_val = o_mat.loc[T_IS_VAL_START:T_IS_VAL_END]

ds = np.load(PATTCARDS_DATASET_DIR / "branch_a_universe20.npz")
val_x = ds["val_x"]

meta_val = pd.read_parquet(PATTCARDS_DATASET_DIR / "branch_a_universe20_meta_val.parquet")
meta_val["entry_time"] = pd.to_datetime(meta_val["entry_time"], utc=True)
meta_val["exit_time"] = pd.to_datetime(meta_val["exit_time"], utc=True)
open_val_entries = [o_mat.loc[tr["entry_time"], tr["symbol"]] for _, tr in meta_val.iterrows()]
meta_val["entry_price"] = open_val_entries
dir_val = np.where(meta_val["pattern_type"] == "IHS", 1.0, -1.0)
meta_val["gross_return"] = dir_val * (meta_val["exit_price"] - meta_val["entry_price"]) / meta_val["entry_price"]
meta_val["net_return_6bps"] = meta_val["gross_return"] - 0.0006
meta_val["is_win_6bps"] = meta_val["net_return_6bps"] > 0.0
meta_val["vol_z"] = val_x[:, 6, -1]

# Volume heuristic on validation
vol_val = meta_val[meta_val["vol_z"] > 0.0].copy().reset_index(drop=True)
t_m_val = compute_trade_metrics(vol_val, cost_bps=6.0)
p_m_val = compute_portfolio_backtest(vol_val, c_val, cost_bps=6.0, open_mat=o_val)
base_val_t = compute_trade_metrics(meta_val, cost_bps=6.0)
base_val_p = compute_portfolio_backtest(meta_val, c_val, cost_bps=6.0, open_mat=o_val)

print("=== VOLUME HEURISTIC ON VALIDATION (N=464) ===")
print(f"Validation Baseline: N={len(meta_val)}, WR={base_val_t['win_rate_6bps']*100:.2f}%, Net={base_val_t['mean_net_ret_bps']:+.2f} bps, Port={base_val_p['total_return']*100:+.2f}%, Sharpe={base_val_p['sharpe']:.3f}")
print(f"Validation Volume (vol_z > 0): N={len(vol_val)} ({len(vol_val)/len(meta_val)*100:.1f}%), WR={t_m_val['win_rate_6bps']*100:.2f}%, Net={t_m_val['mean_net_ret_bps']:+.2f} bps, Port={p_m_val['total_return']*100:+.2f}%, Sharpe={p_m_val['sharpe']:.3f}")

# Bootstrap CIs for ROC-AUC and PR-AUC on holdout
trades = pd.read_parquet(PATTCARDS_CNN_LOG_DIR / "holdout_scored_trades.parquet")
y_true = trades["is_win_6bps"].values.astype(int)
y_scores = trades["cnn_score"].values

roc_obs = roc_auc_score(y_true, y_scores)
pr_obs = average_precision_score(y_true, y_scores)

np.random.seed(42)
boot_roc, boot_pr = [], []
for _ in range(10000):
    idx = np.random.choice(len(y_true), size=len(y_true), replace=True)
    if len(np.unique(y_true[idx])) < 2:
        continue
    boot_roc.append(roc_auc_score(y_true[idx], y_scores[idx]))
    boot_pr.append(average_precision_score(y_true[idx], y_scores[idx]))

ci_roc = np.percentile(boot_roc, [2.5, 97.5])
ci_pr = np.percentile(boot_pr, [2.5, 97.5])

print("\n=== HOLDOUT ROC-AUC & PR-AUC BOOTSTRAP CIs (10,000 resamples) ===")
print(f"ROC-AUC: {roc_obs:.4f}, 95% CI: [{ci_roc[0]:.4f}, {ci_roc[1]:.4f}]")
print(f"PR-AUC:  {pr_obs:.4f}, 95% CI: [{ci_pr[0]:.4f}, {ci_pr[1]:.4f}] (Prevalence: {y_true.mean():.4f})")
