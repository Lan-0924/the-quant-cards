import pandas as pd
from pathlib import Path

repo_root = Path(__file__).resolve().parents[3]
tables_dir = Path(__file__).resolve().parent.parent / "tables"
tables_dir.mkdir(parents=True, exist_ok=True)

universes = ['Universe20', 'Universe50', 'Universe80', 'Universe100']
rows = []

for u in universes:
    p3 = repo_root / f"experiments/alpha_level_mvo/{u}/metrics_comparison.csv"
    p6 = repo_root / f"experiments/alpha_level_mvo_6bps/{u}/metrics_comparison.csv"
    
    if not p3.exists() or not p6.exists():
        continue
        
    df3 = pd.read_csv(p3)
    df6 = pd.read_csv(p6)
    
    df6_cost6 = df6[df6['Cost (bps)'] == 6.0]
    df_combined = pd.concat([df3, df6_cost6], ignore_index=True)
    
    for aset in ['Alpha Pool', 'Qualified Alphas']:
        for method in ['Equal Weight', 'MVO']:
            for cost in [0.0, 3.0, 6.0]:
                sub = df_combined[(df_combined['Alpha Set'] == aset) & (df_combined['Method'] == method) & (df_combined['Cost (bps)'] == cost)]
                if not sub.empty:
                    r = sub.iloc[0]
                    rows.append({
                        'Universe': u,
                        'Alpha Set': 'Full Pool' if aset == 'Alpha Pool' else 'Qualified',
                        'Alphas': int(r['Alpha Count']),
                        'Method': 'EW' if method == 'Equal Weight' else 'MVO',
                        'Cost': f"{cost:.1f}",
                        'Sharpe': f"{r['Net Sharpe']:.3f}",
                        'Net Return': f"{r['Net Return']*100:+.1f}\\%",
                        'CAGR': f"{r['CAGR']*100:+.1f}\\%" if pd.notna(r['CAGR']) else 'N/A',
                        'MaxDD': f"{r['Max Drawdown']*100:.1f}\\%",
                        'Daily Turn': f"{r['Daily Turnover']:.2f}",
                        'N_eff': f"{r['Mean N_eff']:.1f}" if pd.notna(r['Mean N_eff']) else '-'
                    })

out_df = pd.DataFrame(rows)
print(f"Generated {len(out_df)} rows.")

# Create LaTeX table
tex_lines = [
    r"\begin{table*}[htbp]",
    r"\centering",
    r"\scriptsize",
    r"\renewcommand{\arraystretch}{0.92}",
    r"\setlength{\tabcolsep}{3.5pt}",
    r"\caption{Comprehensive Portfolio Performance across All Universes, Methods, and Cost Scenarios}",
    r"\label{tab:comprehensive_all_universes}",
    r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}lllcrrrrrrr}",
    r"\toprule",
    r"\textbf{Universe} & \textbf{Alpha Set} & \textbf{Method} & \textbf{Cost} & \shortstack{\textbf{Net}\\\textbf{Sharpe}} & \shortstack{\textbf{Net}\\\textbf{Return}} & \textbf{CAGR} & \shortstack{\textbf{Max}\\\textbf{DD}} & \shortstack{\textbf{Daily}\\\textbf{Turnover}} & \shortstack{\textbf{Mean}\\\bm{$N_{\text{eff}}$}} & \shortstack{\textbf{Alpha}\\\textbf{Count}} \\",
    r"\midrule"
]

current_univ = None
for _, row in out_df.iterrows():
    if row['Universe'] != current_univ:
        if current_univ is not None:
            tex_lines.append(r"\midrule")
        current_univ = row['Universe']
        u_str = f"\\textbf{{{row['Universe']}}}"
    else:
        u_str = ""
    tex_lines.append(
        f"{u_str} & {row['Alpha Set']} & {row['Method']} & {row['Cost']} & {row['Sharpe']} & {row['Net Return']} & {row['CAGR']} & {row['MaxDD']} & {row['Daily Turn']} & {row['N_eff']} & {row['Alphas']} \\\\"
    )

tex_lines.extend([
    r"\bottomrule",
    r"\end{tabular*}",
    r"\par\vspace{3pt}\footnotesize",
    r"\textit{Source:} \texttt{experiments/alpha\_level\_mvo/} and \texttt{experiments/alpha\_level\_mvo\_6bps/}. Evaluated over the Test Period (2026-04-01 to 2026-09-29, 4,345 valid hourly bars). Transaction costs are round-trip in basis points (e.g., 6.0 bps = 3.0 bps per side charged on one-way traded turnover).",
    r"\end{table*}",
    ""
])

tex_content = "\n".join(tex_lines)
target_tex = tables_dir / "table_comprehensive_all_universes.tex"
target_tex.write_text(tex_content, encoding="utf-8")
print(f"Saved LaTeX table to {target_tex}")
