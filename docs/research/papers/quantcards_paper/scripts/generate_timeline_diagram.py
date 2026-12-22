from pathlib import Path
"""Generate experimental timeline diagram for the research paper."""
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import pandas as pd
import numpy as np

plt.style.use('seaborn-v0_8-whitegrid' if 'seaborn-v0_8-whitegrid' in plt.style.available else 'default')
fig, ax = plt.subplots(figsize=(10, 3.2), dpi=300)

# Dates
dates_data = [
    pd.to_datetime('2021-01-01'),
    pd.to_datetime('2022-01-01'),
    pd.to_datetime('2026-03-31 23:00:00'),
    pd.to_datetime('2026-04-01 00:00:00'),
    pd.to_datetime('2026-09-29 00:00:00'),
]

# Draw bars
# 1. Warm-up / historical context: 2021-01-01 to 2022-01-01 (1 yr)
ax.barh(y=0, width=(dates_data[1] - dates_data[0]).days, left=mdates.date2num(dates_data[0]),
        height=0.45, color='#B0BEC5', edgecolor='#37474F', linewidth=1.2, label='Listing Age & Warmup (2021)')

# 2. In-Sample Training: 2022-01-01 to 2026-03-31 (37,201 hours)
ax.barh(y=0, width=(dates_data[2] - dates_data[1]).days, left=mdates.date2num(dates_data[1]),
        height=0.45, color='#1E88E5', edgecolor='#0D47A1', linewidth=1.2, label='In-Sample Training (2022-01 to 2026-03, 37,201 bars)')

# 3. Test Period Holdout: 2026-04-01 to 2026-09-29 (4,345 hours)
ax.barh(y=0, width=(dates_data[4] - dates_data[3]).days, left=mdates.date2num(dates_data[3]),
        height=0.45, color='#43A047', edgecolor='#1B5E20', linewidth=1.2, label='Test Period Holdout (2026-04 to 2026-09, 4,345 bars)')

# Annotations
ax.text(mdates.date2num(pd.to_datetime('2021-07-01')), 0, 'Warmup & Listing\nAge Screen (â‰¥180d)', 
        ha='center', va='center', fontsize=9, fontweight='bold', color='#263238')
ax.text(mdates.date2num(pd.to_datetime('2024-02-01')), 0, 'In-Sample Mining & Fitting\n37,201 Hourly Bars (~4.25 Years)', 
        ha='center', va='center', fontsize=10, fontweight='bold', color='white')
ax.text(mdates.date2num(pd.to_datetime('2026-07-01')), 0, 'Test Period\nHoldout\n4,345 Bars', 
        ha='center', va='center', fontsize=8.5, fontweight='bold', color='white')

ax.xaxis.set_major_locator(mdates.YearLocator())
ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m'))
ax.xaxis.set_minor_locator(mdates.MonthLocator(bymonth=[4, 7, 10]))

ax.set_ylim(-0.6, 0.8)
ax.set_yticks([])
ax.set_title('QuantCard Experimental Dataset Timeline: Historical Horizon, In-Sample & Test Period Windows', 
             fontsize=11, fontweight='bold', pad=12)
ax.legend(loc='upper center', bbox_to_anchor=(0.5, -0.15), ncol=3, frameon=True, fontsize=9)

plt.tight_layout()
save_path = Path(__file__).resolve().parent.parent / 'figures' / 'experimental_timeline.png'
plt.savefig(save_path, dpi=300)
plt.close()
print("Timeline generated successfully.")

