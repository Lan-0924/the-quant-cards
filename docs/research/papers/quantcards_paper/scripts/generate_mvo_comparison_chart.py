from pathlib import Path
"""Generate MVO vs Equal-Weight vs Turnover-Aware MVO comparison chart."""
import matplotlib.pyplot as plt
import numpy as np

plt.style.use('seaborn-v0_8-whitegrid' if 'seaborn-v0_8-whitegrid' in plt.style.available else 'default')
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.2), dpi=300)

universes = ['U20', 'U50', 'U80', 'U100']
x = np.arange(len(universes))
width = 0.25

# Panel A: Frictionless (0.0 bps) Allocation Performance (Full Pool)
# Equal Weight
ew_0bps = [1.063, 4.674, 2.428, 2.841]
# Standard MVO
mvo_0bps = [1.451, 5.658, 5.399, 7.420]
# Turnover-Aware MVO
tamvo_0bps = [0.183, 2.843, 1.775, 2.263]

rects1 = ax1.bar(x - width, ew_0bps, width, label='Equal Weight (Baseline)', color='#42A5F5', edgecolor='#1565C0')
rects2 = ax1.bar(x, mvo_0bps, width, label='Standard MVO (Walk-Forward)', color='#7E57C2', edgecolor='#4527A0')
rects3 = ax1.bar(x + width, tamvo_0bps, width, label='Turnover-Aware MVO', color='#26A69A', edgecolor='#004D40')

ax1.set_ylabel('Test Period Sharpe Ratio', fontsize=10, fontweight='bold')
ax1.set_title('(a) Frictionless (0.0 bps) Portfolio Allocation (Full Pool)', fontsize=11, fontweight='bold', pad=10)
ax1.set_xticks(x)
ax1.set_xticklabels(['Universe 20', 'Universe 50', 'Universe 80', 'Universe 100'], fontsize=9.5)
ax1.legend(frameon=True, fontsize=8.5, loc='upper left')

for rects in [rects1, rects2, rects3]:
    for rect in rects:
        h = rect.get_height()
        ax1.annotate(f'{h:.2f}',
                    xy=(rect.get_x() + rect.get_width() / 2, h),
                    xytext=(0, 2), textcoords="offset points",
                    ha='center', va='bottom', fontsize=7.5)

# Panel B: Institutional Net Performance (6.0 bps) (Full Pool)
ew_6bps = [-1.123, 1.980, -0.180, -0.002]
mvo_6bps = [-2.643, -1.308, -3.566, -2.525]
tamvo_6bps = [-2.123, 0.767, 0.254, 1.144]

rects4 = ax2.bar(x - width, ew_6bps, width, label='Equal Weight', color='#90CAF9', edgecolor='#1565C0')
rects5 = ax2.bar(x, mvo_6bps, width, label='Standard MVO', color='#B39DDB', edgecolor='#4527A0')
rects6 = ax2.bar(x + width, tamvo_6bps, width, label='Turnover-Aware MVO', color='#80CBC4', edgecolor='#004D40')

ax2.axhline(0, color='black', linestyle=':', linewidth=1.0, alpha=0.7)
ax2.set_ylabel('Net Test Period Sharpe Ratio', fontsize=10, fontweight='bold')
ax2.set_title('(b) Net Performance under 6.0 bps Institutional Costs (Full Pool)', fontsize=11, fontweight='bold', pad=10)
ax2.set_xticks(x)
ax2.set_xticklabels(['Universe 20', 'Universe 50', 'Universe 80', 'Universe 100'], fontsize=9.5)
ax2.legend(frameon=True, fontsize=8.5, loc='lower left')

for rects in [rects4, rects5, rects6]:
    for rect in rects:
        h = rect.get_height()
        va = 'bottom' if h >= 0 else 'top'
        y_offset = 2 if h >= 0 else -8
        ax2.annotate(f'{h:.2f}',
                    xy=(rect.get_x() + rect.get_width() / 2, h),
                    xytext=(0, y_offset), textcoords="offset points",
                    ha='center', va=va, fontsize=7.5)

plt.tight_layout()
save_path = Path(__file__).resolve().parent.parent / 'figures' / 'mvo_allocation_comparison.png'
plt.savefig(save_path, dpi=300)
plt.close()
print("MVO allocation comparison chart generated successfully.")
