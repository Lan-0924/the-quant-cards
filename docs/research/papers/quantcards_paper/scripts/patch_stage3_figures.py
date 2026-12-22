from pathlib import Path

base = Path(__file__).resolve().parent

# Timeline
p = base / "generate_timeline_diagram.py"
s = p.read_text(encoding="utf-8")
s = s.replace("pd.to_datetime('2026-09-29 23:00:00')", "pd.to_datetime('2026-09-29 00:00:00')")
s = s.replace("Test Period Holdout (2026-04 to 2026-09, 4,368 bars)", "Test Period Holdout (2026-04 to 2026-09, 4,345 bars)")
s = s.replace("Test Period\nHoldout\n4,368 Bars", "Test Period\nHoldout\n4,345 Bars")
p.write_text(s, encoding="utf-8")
print("timeline updated")

# Cost chart
p = base / "generate_cost_decay_chart.py"
s = p.read_text(encoding="utf-8")
s = s.replace("['0.0 bps\\n(Frictionless)', '3.0 bps\\n(Mid-Tier)', '6.0 bps\\n(Institutional)']",
              "['0.0 bps\\n(Baseline)', '3.0 bps\\n(Reference)', '6.0 bps\\n(Stress)']")
s = s.replace("(b) Maximum Drawdown Escalation (Universe 50)", "(b) Maximum Absolute Drawdown (Universe 50)")
s = s.replace("Test Period Max Drawdown (%)", "MaxDD$_{abs}$ (initial-capital units)")
s = s.replace("label='Qualified Subset (15 Alphas)'", "label='Qualified Pool (15 Alphas)'")
s = s.replace("label='Universe 50: Qualified Subset (15 Alphas, Turn=1.26)'",
              "label='Universe 50: Qualified Pool (15 Alphas, Turnover=1.26)'")
s = s.replace("label='Universe 50: Full Pool (121 Alphas, Turn=0.75)'",
              "label='Universe 50: Full Pool (121 Alphas, Turnover=0.75)'")
s = s.replace("label='Universe 100: Full Pool (137 Alphas, Turn=0.80)'",
              "label='Universe 100: Full Pool (137 Alphas, Turnover=0.80)'")
s = s.replace("label='Universe 100: Qualified Subset (15 Alphas, Turn=1.37)'",
              "label='Universe 100: Qualified Pool (15 Alphas, Turnover=1.37)'")
s = s.replace("[m*100 for m in pool_u50_mdd]", "[m for m in pool_u50_mdd]")
s = s.replace("[m*100 for m in qual_u50_mdd]", "[m for m in qual_u50_mdd]")
s = s.replace("f'{h:.1f}%'", "f'{h:.3f}'")
p.write_text(s, encoding="utf-8")
print("cost chart updated")

# Alpha funnel
p = base / "generate_alpha_depth_and_funnel.py"
s = p.read_text(encoding="utf-8")
s = s.replace("import matplotlib.pyplot as plt\nimport numpy as np",
              "from pathlib import Path\nimport matplotlib.pyplot as plt\nimport numpy as np")
s = s.replace("label='Raw Candidates'", "label='Raw Candidate Entries'")
s = s.replace("label='Unique (De-duplicated)'", "label='Unique Candidate Entries'")
s = s.replace("label='Retained (Pool, |ρ|<0.7)'", "label='Retained Alpha Memberships'")
s = s.replace("label='Qualified Subset (Top 15)'", "label='Qualified Instances (15)'")
s = s.replace("ax1.set_ylabel('Number of Alpha Factors'", "ax1.set_ylabel('Count (entries or memberships)'")
s = s.replace("ax2.set_ylabel('Retained Alphas Count'", "ax2.set_ylabel('Retained Alpha Memberships'")
s = s.replace("plt.savefig('E:/PycharmProjects/05_QUANTCARDS/paper/figures/alpha_funnel_and_depth.png', dpi=300)",
              "plt.savefig(Path(__file__).resolve().parent.parent / 'figures' / 'alpha_funnel_and_depth.png', dpi=300)")
p.write_text(s, encoding="utf-8")
print("funnel updated")
