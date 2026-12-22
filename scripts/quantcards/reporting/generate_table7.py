import sys
from pathlib import Path

import pandas as pd

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from shared.paths import QUANTCARDS_REPORTS_DIR  # noqa: E402
from shared.evaluation.metrics import normalize_metric_columns  # noqa: E402

t_dir = QUANTCARDS_REPORTS_DIR / "alpha_combination" / "tables_pnl_corr"
t2 = normalize_metric_columns(pd.read_csv(t_dir / "table_2_is_performance.csv"))
t3 = normalize_metric_columns(pd.read_csv(t_dir / "table_3_oos_performance.csv"))

rows = []
# Performance Deterioration
for i in range(len(t2)):
    r_is = t2.iloc[i]
    r_oos = t3.iloc[i]
    rows.append({
        "Category": "Performance Shift",
        "Entity": f"{r_is['Alpha Set']} — {r_is['Strategy']}",
        "IS Baseline": f"Sharpe {r_is['Sharpe']:.2f}, Ann. Return {r_is['Annualized Return']:.1%}, MaxDD {r_is['MaxDD']:.3f}",
        "Test Period Realization": f"Sharpe {r_oos['Sharpe']:.2f}, Ann. Return {r_oos['Annualized Return']:.1%}, MaxDD {r_oos['MaxDD']:.3f}",
        "Absolute Shift": f"dSharpe: {r_oos['Sharpe'] - r_is['Sharpe']:+.3f}",
        "Diagnostic Takeaway": f"Turnover changed from {r_is['Daily Turnover']:.1f}x to {r_oos['Daily Turnover']:.1f}x",
    })

# Correlation Shifts
p_comp = pd.read_csv(t_dir / "all_pairwise_correlations_is_oos.csv")
top_shifts = p_comp.sort_values(by="Abs Change", ascending=False).head(10)
for _, r in top_shifts.iterrows():
    rows.append({
        "Category": "Correlation Shift",
        "Entity": f"Pair {r['Alpha ID A'][:6]} & {r['Alpha ID B'][:6]}",
        "IS Baseline": f"IS Corr: {r['IS Correlation']:.3f}",
        "Test Period Realization": f"Test Period Corr: {r['OOS Correlation']:.3f}",
        "Absolute Shift": f"dCorr: {r['Correlation Shift (OOS - IS)']:+.3f}",
        "Diagnostic Takeaway": f"Abs change: {r['Abs Change']:.3f} | Both Qual: {r['Both in Qualified']}",
    })

df = pd.DataFrame(rows)
df.to_csv(t_dir / "table_7_performance_correlation_differences.csv", index=False)
print("Table 7 saved successfully!")
