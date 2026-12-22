import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from pathlib import Path
import sys

_REPO_ROOT = Path(__file__).resolve().parents[3]  # project root
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from shared.paths import QUANTCARDS_REPORTS_DIR  # noqa: E402

t_dir = QUANTCARDS_REPORTS_DIR / "alpha_combination" / "tables_pnl_corr"
f_dir = QUANTCARDS_REPORTS_DIR / "alpha_combination" / "figures_pnl_corr"
df = pd.read_csv(t_dir / "table_top_correlated_pairs.csv")

fig, ax = plt.subplots(figsize=(14, 7))
ax.axis("off")

table_data = []
headers = ["Alpha ID A", "Alpha ID B", "IS Corr", "Test Corr", "Shift (Test - IS)", "Abs Change", "Both in Qual?"]
for _, r in df.iterrows():
    table_data.append([
        r["Alpha ID A"][:8],
        r["Alpha ID B"][:8],
        f"{r['IS Correlation']:.3f}",
        f"{r['OOS Correlation']:.3f}",
        f"{r['Correlation Shift (OOS - IS)']:+.3f}",
        f"{r['Abs Change']:.3f}",
        "Yes" if r["Both in Qualified"] else "No",
    ])

table = ax.table(cellText=table_data, colLabels=headers, loc="center", cellLoc="center")
table.auto_set_font_size(False)
table.set_fontsize(9)
table.scale(1.2, 1.4)

# Color header
for (row, col), cell in table.get_celld().items():
    if row == 0:
        cell.set_facecolor("#1f77b4")
        cell.set_text_props(color="white", weight="bold")
    elif row % 2 == 1:
        cell.set_facecolor("#f2f2f2")

ax.set_title("Top 15 Most Highly Correlated Component Alpha Pairs (Test Period vs IS)", fontsize=13, weight="bold", pad=20)
fig.tight_layout()
fig.savefig(f_dir / "chart_B3_highly_correlated_pairs.png", dpi=200, bbox_inches="tight")
print("Chart B3 saved successfully!")
