"""Generate final presentation figures without altering underlying data."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
import pandas as pd

fig_dir = Path(__file__).resolve().parents[1] / "figures"

plt.style.use("seaborn-v0_8-whitegrid" if "seaborn-v0_8-whitegrid" in plt.style.available else "default")

# Figure 1: experimental timeline
fig, ax = plt.subplots(figsize=(10, 3.2), dpi=300)
dates_data = [
    pd.to_datetime("2021-01-01"),
    pd.to_datetime("2022-01-01"),
    pd.to_datetime("2026-03-31 23:00:00"),
    pd.to_datetime("2026-04-01 00:00:00"),
    pd.to_datetime("2026-09-29 00:00:00"),
]
ax.barh(y=0, width=(dates_data[1] - dates_data[0]).days, left=mdates.date2num(dates_data[0]),
        height=0.45, color="#B0BEC5", edgecolor="#37474F", linewidth=1.2,
        label="Listing Age & Warmup (2021)")
ax.barh(y=0, width=(dates_data[2] - dates_data[1]).days, left=mdates.date2num(dates_data[1]),
        height=0.45, color="#1E88E5", edgecolor="#0D47A1", linewidth=1.2,
        label="In-Sample Training (2022-01 to 2026-03, 37,201 bars)")
ax.barh(y=0, width=(dates_data[4] - dates_data[3]).days, left=mdates.date2num(dates_data[3]),
        height=0.45, color="#43A047", edgecolor="#1B5E20", linewidth=1.2,
        label="Test Period Holdout (2026-04 to 2026-09, 4,345 bars)")
ax.text(mdates.date2num(pd.to_datetime("2021-07-01")), 0,
        "Warmup & Listing\nAge Screen (\u2265180d)",
        ha="center", va="center", fontsize=9, fontweight="bold", color="#263238")
ax.text(mdates.date2num(pd.to_datetime("2024-02-01")), 0,
        "In-Sample Mining & Fitting\n37,201 Hourly Bars (~4.25 Years)",
        ha="center", va="center", fontsize=10, fontweight="bold", color="white")
ax.text(mdates.date2num(pd.to_datetime("2026-07-01")), 0,
        "Test Period\nHoldout\n4,345 Bars",
        ha="center", va="center", fontsize=8.5, fontweight="bold", color="white")
ax.xaxis.set_major_locator(mdates.YearLocator())
ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
ax.xaxis.set_minor_locator(mdates.MonthLocator(bymonth=[4, 7, 10]))
ax.set_ylim(-0.6, 0.8)
ax.set_yticks([])
ax.set_title("Experimental Dataset Timeline: Historical Horizon, In-Sample & Test Period Windows",
             fontsize=11, fontweight="bold", pad=12)
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=3, frameon=True, fontsize=9)
plt.tight_layout()
fig.savefig(fig_dir / "experimental_timeline_final.png", dpi=300)
plt.close(fig)

# Figure 2: alpha funnel and depth
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.6), dpi=300)
universes = ["Universe20", "Universe50", "Universe80", "Universe100"]
x = np.arange(len(universes))
width = 0.2
raw_candidates = [461, 492, 503, 536]
unique_candidates = [407, 440, 439, 471]
retained_alphas = [87, 121, 134, 137]
qualified_alphas = [15, 15, 15, 15]

rects1 = ax1.bar(x - 1.5 * width, raw_candidates, width, label="Raw Candidate Entries",
                 color="#90A4AE", edgecolor="#455A64")
rects2 = ax1.bar(x - 0.5 * width, unique_candidates, width, label="Unique Candidate Entries",
                 color="#42A5F5", edgecolor="#1565C0")
rects3 = ax1.bar(x + 0.5 * width, retained_alphas, width, label="Retained Alpha Memberships",
                 color="#66BB6A", edgecolor="#2E7D32")
rects4 = ax1.bar(x + 1.5 * width, qualified_alphas, width, label="Qualified Instances (15)",
                 color="#FFA726", edgecolor="#E65100")
ax1.set_ylabel("Count (entries or memberships)", fontsize=10, fontweight="bold")
ax1.set_title("(a) Multi-Stage Alpha Candidate Selection Funnel", fontsize=11, fontweight="bold", pad=10)
ax1.set_xticks(x)
ax1.set_xticklabels(universes, fontsize=10, fontweight="bold")
ax1.legend(frameon=True, fontsize=8.5, loc="upper left")
for rects in [rects1, rects2, rects3, rects4]:
    for rect in rects:
        h = rect.get_height()
        ax1.annotate(f"{int(h)}", xy=(rect.get_x() + rect.get_width() / 2, h),
                     xytext=(0, 2), textcoords="offset points", ha="center", va="bottom", fontsize=7.5)

depth1 = [4, 6, 6, 8]
depth2 = [46, 61, 75, 82]
depth3 = [37, 54, 53, 47]
ax2.bar(universes, depth1, label="Depth 1 (Single Operator)", color="#26A69A", edgecolor="#004D40")
ax2.bar(universes, depth2, bottom=depth1, label="Depth 2 (Two-Level Tree)", color="#AB47BC", edgecolor="#4A148C")
bottom12 = np.array(depth1) + np.array(depth2)
ax2.bar(universes, depth3, bottom=bottom12, label="Depth 3+ (Deep Composition)", color="#FF7043", edgecolor="#BF360C")
ax2.set_ylabel("Retained Alpha Memberships", fontsize=10, fontweight="bold")
ax2.set_title("(b) Structural Complexity by Expression Depth", fontsize=11, fontweight="bold", pad=10)
ax2.legend(frameon=True, fontsize=8.5, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=3)
for i, total in enumerate(retained_alphas):
    ax2.annotate(f"{total} Total\n({depth2[i]} D2 / {depth3[i]} D3)", xy=(i, total),
                 xytext=(0, 3), textcoords="offset points", ha="center", va="bottom",
                 fontsize=8, fontweight="bold")
plt.tight_layout()
fig.savefig(fig_dir / "alpha_funnel_and_depth_final.png", dpi=300, bbox_inches="tight")
plt.close(fig)

print("Final figures written.")
