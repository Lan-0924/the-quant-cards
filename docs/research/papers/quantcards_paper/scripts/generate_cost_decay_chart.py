from pathlib import Path
"""Generate transaction-cost sensitivity chart (0 bps, 3 bps, 6 bps)."""
import matplotlib.pyplot as plt
import numpy as np

plt.style.use('seaborn-v0_8-whitegrid' if 'seaborn-v0_8-whitegrid' in plt.style.available else 'default')
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.2), dpi=300)

costs = [0.0, 3.0, 6.0]

# Universe 50 data from authoritative reports
# Full Alpha Pool (121 Alphas)
pool_u50_sharpe = [4.674, 3.327, 1.980]
pool_u50_cagr = [6.416, 3.953, 1.988]
pool_u50_mdd = [0.2656, 0.2787, 0.3174]

# Qualified Subset (15 Alphas)
qual_u50_sharpe = [8.345, 3.412, -1.520]
qual_u50_cagr = [4.780, 1.474, -0.444]
qual_u50_mdd = [0.1389, 0.1762, 0.3324]

# Universe 80 data
pool_u80_sharpe = [2.428, 1.124, -0.180]
qual_u80_sharpe = [7.373, 1.651, -4.071]

# Universe 100 data
pool_u100_sharpe = [2.841, 1.420, -0.002]
qual_u100_sharpe = [8.653, 1.236, -6.180]

# Panel A: Sharpe Ratio Sensitivity under Transaction Costs (Universe 50)
ax1.plot(costs, pool_u50_sharpe, 'o-', linewidth=2.2, markersize=7, color='#1E88E5', 
         label='Universe 50: Full Pool (121 Alphas, Turnover=0.75)')
ax1.plot(costs, qual_u50_sharpe, 's--', linewidth=2.2, markersize=7, color='#D81B60', 
         label='Universe 50: Qualified Pool (15 Alphas, Turnover=1.26)')
ax1.plot(costs, pool_u100_sharpe, '^-', linewidth=1.5, markersize=6, color='#43A047', alpha=0.8,
         label='Universe 100: Full Pool (137 Alphas, Turnover=0.80)')
ax1.plot(costs, qual_u100_sharpe, 'v--', linewidth=1.5, markersize=6, color='#FB8C00', alpha=0.8,
         label='Universe 100: Qualified Pool (15 Alphas, Turnover=1.37)')

ax1.axhline(0, color='black', linestyle=':', linewidth=1.0, alpha=0.7)
ax1.set_xlabel('Round-Trip Transaction Cost (basis points)', fontsize=10, fontweight='bold')
ax1.set_ylabel('Test Period Annualized Sharpe Ratio', fontsize=10, fontweight='bold')
ax1.set_title('(a) Sharpe Ratio Sensitivity to Execution Costs', fontsize=11, fontweight='bold', pad=10)
ax1.set_xticks(costs)
ax1.set_xticklabels(['0.0 bps\n(Baseline)', '3.0 bps\n(Reference)', '6.0 bps\n(Stress)'], fontsize=9)
ax1.legend(frameon=True, fontsize=8.5, loc='upper right')

# Panel B: Drawdown vs Transaction Costs in Universe 50
width = 0.35
x = np.arange(len(costs))
rects1 = ax2.bar(x - width/2, [m for m in pool_u50_mdd], width, 
                 label='Full Pool (121 Alphas)', color='#42A5F5', edgecolor='#1565C0')
rects2 = ax2.bar(x + width/2, [m for m in qual_u50_mdd], width, 
                 label='Qualified Pool (15 Alphas)', color='#EC407A', edgecolor='#AD1457')

ax2.set_xlabel('Transaction Cost Scenario', fontsize=10, fontweight='bold')
ax2.set_ylabel('MaxDD$_{abs}$ (initial-capital units)', fontsize=10, fontweight='bold')
ax2.set_title('(b) Maximum Absolute Drawdown (Universe 50)', fontsize=11, fontweight='bold', pad=10)
ax2.set_xticks(x)
ax2.set_xticklabels(['0.0 bps', '3.0 bps', '6.0 bps'], fontsize=9.5)
ax2.legend(frameon=True, fontsize=9, loc='upper left')

for rects in [rects1, rects2]:
    for rect in rects:
        h = rect.get_height()
        ax2.annotate(f'{h:.3f}',
                    xy=(rect.get_x() + rect.get_width() / 2, h),
                    xytext=(0, 2), textcoords="offset points",
                    ha='center', va='bottom', fontsize=8, fontweight='bold')

plt.tight_layout()
save_path = Path(__file__).resolve().parent.parent / 'figures' / 'cost_sensitivity_decay.png'
plt.savefig(save_path, dpi=300)
plt.close()
print("Cost sensitivity decay chart generated successfully.")
