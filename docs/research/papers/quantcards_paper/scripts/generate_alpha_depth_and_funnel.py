"""Generate alpha mining candidate funnel and expression depth distribution."""
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np

plt.style.use('seaborn-v0_8-whitegrid' if 'seaborn-v0_8-whitegrid' in plt.style.available else 'default')
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.2), dpi=300)

universes = ['Universe20', 'Universe50', 'Universe80', 'Universe100']
x = np.arange(len(universes))
width = 0.2

# Data from Section 3.4 & Section E.1 of pool_aggregate_execution_report.md
raw_candidates = [461, 492, 503, 536]
unique_candidates = [407, 440, 439, 471]
retained_alphas = [87, 121, 134, 137]
qualified_alphas = [15, 15, 15, 15]

# Panel A: Qualification Funnel
rects1 = ax1.bar(x - 1.5*width, raw_candidates, width, label='Raw Candidate Entries', color='#90A4AE', edgecolor='#455A64')
rects2 = ax1.bar(x - 0.5*width, unique_candidates, width, label='Unique Candidate Entries', color='#42A5F5', edgecolor='#1565C0')
rects3 = ax1.bar(x + 0.5*width, retained_alphas, width, label='Retained Alpha Memberships', color='#66BB6A', edgecolor='#2E7D32')
rects4 = ax1.bar(x + 1.5*width, qualified_alphas, width, label='Qualified Instances (15)', color='#FFA726', edgecolor='#E65100')

ax1.set_ylabel('Count (entries or memberships)', fontsize=10, fontweight='bold')
ax1.set_title('(a) Multi-Stage Alpha Candidate Selection Funnel', fontsize=11, fontweight='bold', pad=10)
ax1.set_xticks(x)
ax1.set_xticklabels(universes, fontsize=10, fontweight='bold')
ax1.legend(frameon=True, fontsize=8.5, loc='upper left')

# Add values on top of bars
for rects in [rects1, rects2, rects3, rects4]:
    for rect in rects:
        h = rect.get_height()
        ax1.annotate(f'{int(h)}',
                    xy=(rect.get_x() + rect.get_width() / 2, h),
                    xytext=(0, 2), textcoords="offset points",
                    ha='center', va='bottom', fontsize=7.5)

# Panel B: Expression Depth Breakdown (Section E.2)
depth1 = [4, 6, 6, 8]
depth2 = [46, 61, 75, 82]
depth3 = [37, 54, 53, 47]

b1 = ax2.bar(universes, depth1, label='Depth 1 (Single Operator)', color='#26A69A', edgecolor='#004D40')
b2 = ax2.bar(universes, depth2, bottom=depth1, label='Depth 2 (Two-Level Tree)', color='#AB47BC', edgecolor='#4A148C')
bottom12 = np.array(depth1) + np.array(depth2)
b3 = ax2.bar(universes, depth3, bottom=bottom12, label='Depth 3+ (Deep Composition)', color='#FF7043', edgecolor='#BF360C')

ax2.set_ylabel('Retained Alpha Memberships', fontsize=10, fontweight='bold')
ax2.set_title('(b) Structural Complexity by Expression Depth', fontsize=11, fontweight='bold', pad=10)
ax2.legend(frameon=True, fontsize=8.5, loc='upper left')

# Annotate total counts on stacked bars
for i, total in enumerate(retained_alphas):
    ax2.annotate(f'{total} Total\n({depth2[i]} D2 / {depth3[i]} D3)',
                xy=(i, total),
                xytext=(0, 3), textcoords="offset points",
                ha='center', va='bottom', fontsize=8, fontweight='bold')

plt.tight_layout()
plt.savefig(Path(__file__).resolve().parent.parent / 'figures' / 'alpha_funnel_and_depth.png', dpi=300)
plt.close()
print("Alpha funnel & depth chart generated successfully.")
