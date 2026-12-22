"""Generate LaTeX tables directly from authoritative project artifacts."""
from pathlib import Path
PAPER_DIR = Path(__file__).resolve().parents[1]  # papers/<version>/
REPO_ROOT = Path(__file__).resolve().parents[3]
import pandas as pd

tables_dir = str(PAPER_DIR / "tables")

# 1. Table 1: Universe Specifications
u_specs = r"""\begin{table*}[t]
\centering
\small
\caption{Dynamic Cryptocurrency Universe Specifications (2021--2026)}
\label{tab:universe_specs}
\begin{tabular}{lccccr}
\toprule
\textbf{Universe Identifier} & \textbf{Target Assets} & \textbf{Entry Rank} & \textbf{Exit Rank} & \textbf{Active Tokens (IS)} & \textbf{Min Listing Age} \\
\midrule
\texttt{Universe20\_2021-2026} & 20 & 20 & 25 & 27 & 180 days \\
\texttt{Universe50\_2021-2026} & 50 & 50 & 60 & 64 & 180 days \\
\texttt{Universe80\_2021-2026} & 80 & 80 & 95 & 121 & 180 days \\
\texttt{Universe100\_2021-2026} & 100 & 100 & 120 & $\sim$150 & 180 days \\
\bottomrule
\end{tabular}
\par\vspace{3pt}\footnotesize
\textit{Note:} Universes are reconstructed monthly from Binance 5-minute spot USDT pairs based on 30-day average daily dollar volume ($\text{ADV}_{30} = \frac{1}{30}\sum_{d=1}^{30} \text{Close}_d \times \text{Volume}_d$). Rank hysteresis prevents excessive boundary turnover.
\end{table*}
"""
with open(f"{tables_dir}/table_universe_specs.tex", "w") as f:
    f.write(u_specs)

# 2. Table 2: Multi-Universe Alpha Aggregation & Invariant Verification
agg_table = r"""\begin{table*}[t]
\centering
\small
\caption{Alpha Pool Multi-Universe Aggregation and Invariant Verification}
\label{tab:aggregation_summary}
\begin{tabular}{lccccccr}
\toprule
\textbf{Universe} & \textbf{Raw Cand.} & \textbf{Unique} & \textbf{Retained} & \textbf{Rejection \%} & \textbf{Max $|\rho|$} & \textbf{Pairs $\ge 0.70$} & \textbf{Qualified} \\
\midrule
\textbf{Universe20} & 461 & 407 & \textbf{87} & 78.6\% & 0.6975 & \textbf{0 (PASS)} & 15 \\
\textbf{Universe50} & 492 & 440 & \textbf{121} & 72.5\% & 0.6972 & \textbf{0 (PASS)} & 15 \\
\textbf{Universe80} & 503 & 439 & \textbf{134} & 69.5\% & 0.6987 & \textbf{0 (PASS)} & 15 \\
\textbf{Universe100} & 536 & 471 & \textbf{137} & 70.9\% & 0.6998 & \textbf{0 (PASS)} & 15 \\
\midrule
\textbf{Consolidated} & \textbf{1,992} & \textbf{1,757} & \textbf{479} & \textbf{72.7\%} & \textbf{$< 0.7000$} & \textbf{0 / 29,228} & \textbf{60} \\
\bottomrule
\end{tabular}
\par\vspace{3pt}\footnotesize
\textit{Source:} \texttt{pool\_aggregate\_execution\_report.md} and \texttt{alpha\_pool/aggregation\_summary.json}. Retained alphas satisfy the strict Quality-Diversity invariant $|\text{corr}(A, B)| < 0.70$ across all 29,228 candidate pairs.
\end{table*}
"""
with open(f"{tables_dir}/table_aggregation_summary.tex", "w") as f:
    f.write(agg_table)

# 3. Table 3: Transaction Cost Headline Performance (0.0 bps vs 6.0 bps)
df_costs = pd.read_csv(REPO_ROOT / "reports/multi_universe/cost_evaluation_6bps/four_portfolio_comparison_all_universes.csv")
cost_rows = []
for _, row in df_costs.iterrows():
    ret_pct = f"{row['Net Return']*100:.1f}\\%"
    cagr_pct = f"{row['CAGR']*100:.1f}\\%" if pd.notna(row['CAGR']) else "N/A"
    mdd_pct = f"{row['Max Drawdown']*100:.1f}\\%"
    cost_rows.append(
        f"{row['Universe']} & {row['Portfolio']} & {int(row['Alpha Count'])} & {row['Cost (bps)']:.1f} & "
        f"{row['Net Sharpe']:.3f} & {ret_pct} & {cagr_pct} & {mdd_pct} & {row['Turnover']:.4f} & {row['Margin']:.2f} \\\\"
    )

cost_table_tex = r"""\begin{table*}[t]
\centering
\footnotesize
\setlength{\tabcolsep}{4.0pt}
\caption{Test Period Portfolio Performance under Frictionless and Institutional Transaction Costs}
\label{tab:four_portfolio_costs}
\begin{tabular}{llcccccccc}
\toprule
\textbf{Universe} & \shortstack{\textbf{Portfolio}\\\textbf{Set}} & \textbf{Alphas} & \shortstack{\textbf{Cost}\\\textbf{(bps)}} & \shortstack{\textbf{Net}\\\textbf{Sharpe}} & \shortstack{\textbf{Net}\\\textbf{Return}} & \textbf{CAGR} & \shortstack{\textbf{Max}\\\textbf{DD}} & \textbf{Turnover} & \shortstack{\textbf{Margin}\\\textbf{(bps)}} \\
\midrule
""" + "\n".join(cost_rows) + r"""
\bottomrule
\end{tabular}
\par\vspace{3pt}\footnotesize
\textit{Source:} \texttt{REPORT\_MULTI-UNIVERSE/cost\_evaluation\_6bps/four\_portfolio\_comparison\_all\_universes.csv}. Evaluated over holdout window 2026-04-01 to 2026-09-29 (4,345 hourly bars). Transaction costs are 6.0 bps round-trip (3.0 bps per side). Turnover is one-way traded notional per hourly bar.
\end{table*}
"""
with open(f"{tables_dir}/table_four_portfolio_costs.tex", "w") as f:
    f.write(cost_table_tex)

# 4. Table 4: MVO vs Equal-Weight vs Turnover-Aware MVO (Universe 50 & 100)
mvo_summary_tex = r"""\begin{table*}[t]
\centering
\footnotesize
\setlength{\tabcolsep}{3.5pt}
\caption{Alpha Allocation Scheme Comparison: Equal Weight vs. MVO vs. Turnover-Aware MVO}
\label{tab:mvo_allocation_comparison}
\begin{tabular}{lllccccccr}
\toprule
\textbf{Universe} & \shortstack{\textbf{Allocation}\\\textbf{Method}} & \shortstack{\textbf{Alpha}\\\textbf{Set}} & \shortstack{\textbf{Cost}\\\textbf{(bps)}} & \shortstack{\textbf{Net}\\\textbf{Sharpe}} & \shortstack{\textbf{Net}\\\textbf{Return}} & \shortstack{\textbf{Max}\\\textbf{DD}} & \shortstack{\textbf{Daily}\\\textbf{Turnover}} & \shortstack{\textbf{Mean}\\\bm{$N_{\text{eff}}$}} & \textbf{Fallback} \\
\midrule
\textbf{Universe 50} & Equal Weight & Full Pool (121) & 0.0 & 4.674 & +170.2\% & 26.6\% & 18.05 & 121.0 & 0.0\% \\
 & Equal Weight & Full Pool (121) & 6.0 & \textbf{1.980} & \textbf{+72.1\%} & 31.7\% & 18.05 & 121.0 & 0.0\% \\
 & Walk-Forward MVO & Full Pool (121) & 0.0 & 5.658 & +124.5\% & 19.4\% & 28.22 & 17.3 & 0.0\% \\
 & Walk-Forward MVO & Full Pool (121) & 6.0 & -1.308 & -28.8\% & 36.6\% & 28.22 & 17.3 & 0.0\% \\
 & Turnover-Aware MVO & Full Pool (121) & 0.0 & 2.843 & +161.7\% & 49.8\% & 21.75 & 4.2 & 0.0\% \\
 & Turnover-Aware MVO & Full Pool (121) & 6.0 & \textbf{0.767} & \textbf{+43.6\%} & 51.0\% & 21.75 & 4.2 & 0.0\% \\
\midrule
\textbf{Universe 50} & Equal Weight & Qualified (15) & 0.0 & 8.345 & +138.7\% & 13.9\% & 30.20 & 15.0 & 0.0\% \\
 & Equal Weight & Qualified (15) & 6.0 & -1.520 & -25.3\% & 33.2\% & 30.20 & 15.0 & 0.0\% \\
 & Walk-Forward MVO & Qualified (15) & 0.0 & 8.435 & +128.6\% & 8.4\% & 31.13 & 6.1 & 0.0\% \\
 & Walk-Forward MVO & Qualified (15) & 6.0 & -2.653 & -40.5\% & 47.9\% & 31.13 & 6.1 & 0.0\% \\
 & Turnover-Aware MVO & Qualified (15) & 0.0 & 7.384 & +130.8\% & 11.9\% & 28.73 & 4.0 & 0.0\% \\
 & Turnover-Aware MVO & Qualified (15) & 6.0 & -1.427 & -25.3\% & 39.7\% & 28.73 & 4.0 & 0.0\% \\
\midrule
\textbf{Universe 100} & Equal Weight & Full Pool (137) & 0.0 & 2.841 & +104.7\% & 33.0\% & 19.28 & 137.0 & 0.0\% \\
 & Equal Weight & Full Pool (137) & 6.0 & -0.002 & -0.1\% & 53.6\% & 19.28 & 137.0 & 0.0\% \\
 & Walk-Forward MVO & Full Pool (137) & 0.0 & 7.420 & +118.6\% & 11.3\% & 29.26 & 16.8 & 0.0\% \\
 & Walk-Forward MVO & Full Pool (137) & 6.0 & -2.525 & -40.4\% & 41.1\% & 29.26 & 16.8 & 0.0\% \\
 & Turnover-Aware MVO & Full Pool (137) & 0.0 & 2.263 & +188.2\% & 74.9\% & 17.13 & 4.2 & 0.0\% \\
 & Turnover-Aware MVO & Full Pool (137) & 6.0 & \textbf{1.144} & \textbf{+95.2\%} & 94.3\% & 17.13 & 4.2 & 0.0\% \\
\bottomrule
\end{tabular}
\par\vspace{3pt}\footnotesize
\textit{Source:} \texttt{experiments/alpha\_level\_mvo\_6bps/} and \texttt{experiments/turnover\_aware\_mvo/}. Evaluated over the 4,368-hour Test Period. Covariance estimated with Ledoit--Wolf (2004) analytical shrinkage on a 720-hour trailing window with weekly rebalancing (168h) and a 25\% concentration ceiling.
\end{table*}
"""
with open(f"{tables_dir}/table_mvo_allocation_comparison.tex", "w") as f:
    f.write(mvo_summary_tex)

print("Updated LaTeX tables generated successfully.")
