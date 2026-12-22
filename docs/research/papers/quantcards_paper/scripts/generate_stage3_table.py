"""Generate the Stage 3 comprehensive results table from authoritative CSVs.

Inputs:
  experiments/alpha_level_mvo/consolidated_comparison_metrics.csv      (0 and 3 bps)
  experiments/alpha_level_mvo_6bps/consolidated_comparison_metrics.csv (0 and 6 bps)

Output:
  papers/v3_stage3_submission/tables/table_comprehensive_all_universes.tex
"""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "papers" / "v3_stage3_submission" / "tables" / "table_comprehensive_all_universes.tex"

frames = []
for rel in [
    "experiments/alpha_level_mvo/consolidated_comparison_metrics.csv",
    "experiments/alpha_level_mvo_6bps/consolidated_comparison_metrics.csv",
]:
    frames.append(pd.read_csv(ROOT / rel))

df = pd.concat(frames, ignore_index=True)
df = df.drop_duplicates(
    subset=["Universe", "Alpha Set", "Method", "Cost (bps)"], keep="first"
)

universe_order = {"Universe20": 0, "Universe50": 1, "Universe80": 2, "Universe100": 3}
set_order = {"Alpha Pool": 0, "Qualified Alphas": 1}
method_order = {"Equal Weight": 0, "MVO": 1}
df["_u"] = df["Universe"].map(universe_order)
df["_s"] = df["Alpha Set"].map(set_order)
df["_m"] = df["Method"].map(method_order)
df = df.sort_values(["_u", "_s", "_m", "Cost (bps)"]).reset_index(drop=True)


def pct(x):
    if pd.isna(x):
        return "N/A"
    return f"{x * 100:+.1f}\\%"


def units(x):
    if pd.isna(x):
        return "N/A"
    return f"{x:.3f}"


def sharpe(x):
    return f"{x:.3f}"


def turnover(x):
    return f"{x:.4f}"


def neff(x):
    return f"{x:.1f}"


rows = []
current_universe = None
for _, r in df.iterrows():
    universe = r["Universe"]
    universe_label = "" if universe == current_universe else universe.replace("Universe", "Universe~")
    current_universe = universe
    alpha_set = "Full Pool" if r["Alpha Set"] == "Alpha Pool" else "Qualified"
    count = int(r["Alpha Count"])
    alpha_label = f"{alpha_set} ({count})"
    method = "EW" if r["Method"] == "Equal Weight" else "MVO"
    cost = f"{r['Cost (bps)']:.1f}"
    row = " & ".join([
        universe_label,
        alpha_label,
        method,
        cost,
        sharpe(r["Net Sharpe"]),
        pct(r["Net Return"]),
        pct(r["CAGR"]),
        units(r["Max Drawdown"]),
        turnover(r["Hourly Turnover"]),
        neff(r["Mean N_eff"]),
    ])
    rows.append(row + r" \\")
    if universe == "Universe20" and r["Alpha Set"] == "Qualified Alphas" and method == "MVO" and cost == "6.0":
        rows.append(r"\midrule")
    if universe == "Universe50" and r["Alpha Set"] == "Qualified Alphas" and method == "MVO" and cost == "6.0":
        rows.append(r"\midrule")
    if universe == "Universe80" and r["Alpha Set"] == "Qualified Alphas" and method == "MVO" and cost == "6.0":
        rows.append(r"\midrule")

body = "\n".join(rows)
body = body.replace(r"\\" + "\n" + r"\midrule" + "\n" + r"\\", r"\\" + "\n" + r"\midrule" + "\n")

tex = rf"""\begin{{table}}[htbp]
\centering
\footnotesize
\renewcommand{{\arraystretch}}{{0.94}}
\setlength{{\tabcolsep}}{{3.0pt}}
\caption{{Portfolio Performance across Universes, Pools, Methods, and Cost Scenarios}}
\label{{tab:comprehensive_all_universes}}
\begin{{tabular*}}{{\textwidth}}{{@{{\extracolsep{{\fill}}}}lllcrrrrrr}}
\toprule
\textbf{{Universe}} & \textbf{{Alpha Set}} & \textbf{{Method}} & \shortstack{{\textbf{{Cost}}\\\textbf{{(bps)}}}} & \shortstack{{\textbf{{Net}}\\\textbf{{Sharpe}}}} & \shortstack{{\textbf{{Net}}\\\textbf{{Return}}}} & \textbf{{CAGR}} & \shortstack{{\textbf{{MaxDD}}\\\textbf{{$_{{abs}}$}}}} & \shortstack{{\textbf{{Hourly}}\\\textbf{{Turnover}}}} & \shortstack{{\textbf{{Mean}}\\\textbf{{$N_{{eff}}$}}}} \\
\midrule
{body}
\bottomrule
\end{{tabular*}}
\par\vspace{{3pt}}
\scriptsize
\textit{{Source:}} \texttt{{experiments/alpha\_level\_mvo/}} and \texttt{{experiments/alpha\_level\_mvo\_6bps/}}.
Evaluated over the out-of-sample period 2026-04-01 to 2026-09-29 (4,345 valid hourly bars).
MaxDD$_{{abs}}$ is the maximum absolute drawdown in initial-capital units: with $E_t = 1 + \sum_{{i=1}}^t r_i$ and $P_t = \max_{{i \le t}} E_i$, MaxDD$_{{abs}} = \max_t (P_t - E_t)$.
Values can exceed 1.0 when cumulative arithmetic returns fall below zero; the calculation does not model liquidation or capital depletion.
Net Return is the arithmetic cumulative sum of period returns; CAGR is annualized from the arithmetic equity curve and is reported as N/A when that curve ends non-positive.
Transaction costs are round-trip basis points: Cost$_t$ = Turnover$_t \times$ Cost\_bps$/(2 \times 10^4)$, where Turnover$_t = \sum_j |w_{{t,j}} - w_{{t-1,j}}|$ is total absolute weight change per hourly bar.
Reported turnover is the mean hourly value. The results cover the tested configurations only.
\end{{table}}
"""

OUT.write_text(tex, encoding="utf-8")
print(f"Wrote {OUT}")
print(df[["Universe", "Alpha Set", "Method", "Cost (bps)", "Net Sharpe", "Net Return", "CAGR", "Max Drawdown", "Hourly Turnover", "Mean N_eff"]].to_string(index=False))
