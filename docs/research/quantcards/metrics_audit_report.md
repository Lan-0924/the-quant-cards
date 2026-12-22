# QuantCard Metrics Audit Report

**Date:** 2026-11-08
**Scope (as agreed):** audit every metric QuantCard currently computes and **fix the existing metrics only**. No new metrics are implemented (missing ones are listed in §7). Alpha mining, alpha formulas, portfolio construction, backtest PnL logic, data and IS/OOS boundaries are unchanged.
**Order followed:** audit → document findings → implement → test → recalculate → report.
**Companion document:** `METRICS_DEFINITIONS_AND_METHODOLOGY.md` (formulas, units, conventions).

---

## 1. Summary

- **The core formulas are sound.** Sharpe, volatility, MaxDD, turnover, the cost deduction, margin and rank IC are all computed correctly and consistently. Recomputing 1,053 stored values from the saved return series and weights reproduces every one within its rounding. An independent plain-numpy check agrees to 2e-16.
- **One material error: "CAGR" (F1).** It compounds an additive PnL stream:
  - it **overstates gains** by 5–96% (median +48%);
  - it **understates losses**, because it can never go below −100%;
  - it is undefined in 3 configurations.

  It is replaced by **Annualized Return = mean(R) × 8760**. The old value survives only as a clearly labelled legacy column. Rankings by annualized return are identical (rank correlation 1.0); the magnitudes are what change.
- **Calmar (F5)** inherited the error and is corrected. Its rankings shift slightly (rank correlation 0.96).
- **Labelling problems** are fixed:
  - F2: MaxDD described as a "fraction";
  - F6: MaxDD printed as a percentage;
  - F8: rank IC called "IC".

  The drawdown metric is named **MaxDD** throughout, in initial-capital units.
- **Latent numeric bug (F4):** the cumulative-cost approximation. It is fixed, but it changes **no** stored number, because none of the stored runs has a NaN bar.
- **Duplicated metric code (F7)** in 9 scripts now calls one central module.

---

## 2. Audit findings

| # | Severity | Location (before the fix) | Finding | Resolution |
|---|---|---|---|---|
| **F1** | **High: misleading values** | `metrics.cagr`; the "CAGR" column in `evaluate_mvo`, `evaluate_turnover_aware_mvo`, `evaluate_alpha_pool`, `evaluate_arw1`, `evaluate_arw1_smoothing`, `evaluate_arw2`, `compute_pnl_and_correlation_artifacts`; "CAGR" legends; the risk-return scatter and the "CAGR Drag" / "CAGR Delta" tables in `generate_mvo_report_artifacts`; `generate_table7` | `CAGR = E_T^{P/T} − 1` with `E_T = 1 + ΣR`. QuantCard PnL is additive (the book is re-scaled to unit gross every bar), so compounding it is wrong. U50 Pool EW at 0 bps: "CAGR" **641.6%** vs arithmetic **343.0%**/yr. For losses the formula is bounded at −100% (U20 Qual EW at 6 bps: −99.3% vs −184.4%) and NaN once equity falls below 0. | New `annualized_return` (mean·8760) is the reported metric. `cagr` is kept **numerically unchanged** (still used inside `PerformanceMetrics`) but documented as legacy. New outputs carry "Annualized Return" plus "Legacy Additive-Equity Growth" in place of "CAGR". |
| **F2** | Medium: label | `metrics.max_drawdown` and `PerformanceMetrics` docstrings; `filters.MetricFilterConfig.max_drawdown` | Described as a "positive fraction (0.25 = 25% drawdown)". It is actually MaxDD on the additive curve in **initial-capital units**: not a percentage of peak, and it can exceed 1. | Docstrings now give the agreed MaxDD definition. Values and the filter threshold (0.35) are unchanged. |
| **F3** | Info | `metrics.max_drawdown` | The agreed formula takes peaks over s ≥ 1, so `E_0 = 1` is excluded. Every backtest's first return is exactly 0 (1-bar lag), so `E_1 = E_0` and the result is unaffected. | Documented. Unit test `test_maxdd_peak_excludes_initial_capital_f3`. |
| **F4** | Medium: latent numeric | `evaluate_mvo.py:486`, `evaluate_turnover_aware_mvo.py:542`, `compute_pnl_and_correlation_artifacts.py:310` | "Cumulative Cost" = `mean(turnover) × len(returns) × c/2e4`. The mean drops NaN bars but `len` counts them, so the result diverges whenever a bar's PnL is NaN. `compute_pnl…` hard-codes 6 bps; this matches its `cfg_net_ref`, but the coupling was implicit. | New `cumulative_cost(turnover, cost, returns)` sums exactly over valid bars. Scripts rebuild per-bar turnover with `turnover_from_weights` (identical to the backtest). **No stored value changes**, because no stored run has NaN bars. |
| **F4b** | Low: latent | `backtest._summarize` (margin) | Margin = net return (NaN bars dropped) / Σ turnover (all bars): the same inconsistency as F4. | **Not changed**, because `_summarize` belongs to the backtest module, which is out of scope. Documented; no effect without NaN bars. Recommended follow-up. |
| **F5** | Medium | `compute_pnl_and_correlation_artifacts.py:327`, `generate_mvo_report_artifacts.py:50` | Calmar = legacy CAGR / MaxDD, inheriting F1's distortion. It also used ad-hoc guards (`max(1e-6, DD)`, `replace(0, nan)`). | `calmar_ratio` / `calmar_from_metrics` = Annualized Return / MaxDD (same units), NaN when MaxDD = 0. |
| **F6** | Low: label | Plot text in `evaluate_alpha_pool` (stats box, four-portfolio summary), `compute_pnl…` (8 legends), `generate_mvo_report_artifacts` (2 legends), `generate_table7`; axis labels "Drawdown" in 9 places; "Max Drawdown" / "Max DD" / "MaxDDabs" names | MaxDD printed as a percentage (`{x:.1%}`) and named inconsistently. | MaxDD is shown as a plain number (`{x:.3f}`), axes read "Drawdown (initial-capital units)", and the column is `MaxDD`. The "abs" suffixes were removed (`render_universe50…`). |
| **F7** | Low: duplication | Inline `eq − eq.cummax()` (8×), rolling Sharpe (2×), rolling volatility (1×) | The same formulas were copied across scripts; they could drift apart. | Central `drawdown_series`, `drawdown_from_equity`, `rolling_sharpe`, `rolling_volatility`. |
| **F8** | Medium: label | `information_coefficient`, `ic_summary`, `PerformanceMetrics.ic/ir` | "IC" is in fact Spearman **rank** IC. "IR" is a per-period ICIR, not annualised. The t-stat assumes independence. | Docstrings and labels say "Rank IC" / "Rank ICIR (per-period)", and the caveat is documented. Formula unchanged. |
| **F9** | Info | `pool_aggregator`, `pca_qd.true_similarity` | Pool "correlation" is cross-sectional **signal** similarity, not PnL correlation. | Documented in the methodology. |
| **F10** | OK | `turnover_series`, `_pnl_from_weights`, `backtest_portfolio` | Turnover is one-way on held (post-lag) weights; NaN→0 so exits count; entry counted, final exit not. Cost = turnover × bps_RT / 2e4 (half per leg). **Verified on every bar of all 48 stored configs**: gross − net = turnover·c/2e4 (max residual < 1e-12). | Documented; regression test. |
| **F11** | OK | `sharpe_ratio`, `annualized_volatility` | rf = 0, ddof = 1, √8760, NaN bars dropped. | Documented; numpy cross-check test. |
| **F12** | Gap | — | Many standard metrics are absent. | Listed in §7; **not implemented** (per scope). |

---

## 3. Changes made

### 3.1 Library (`quantcard/evaluation/metrics.py`; exported from `quantcard.evaluation`)
- **Docstrings corrected:** module header (additive convention, MaxDD definition), `PerformanceMetrics`, `max_drawdown`, `cagr` (legacy), `turnover_series`, `information_coefficient`, `ic_summary`.
- **Helpers added**, each needed by a fix. None is a new metric family:

| Helper | Purpose |
|---|---|
| `annualized_return`, `annualized_return_from_metrics` | F1. The second is exact from `PerformanceMetrics` (`total_return / periods × P`) |
| `calmar_ratio`, `calmar_from_metrics` | F5 |
| `cost_series`, `cumulative_cost`, `turnover_from_weights` | F4 |
| `drawdown_series`, `drawdown_from_equity`, `rolling_sharpe`, `rolling_volatility` | F7 |
| `METRIC_LABELS`, `MAXDD_UNITS`, `LEGACY_COLUMN_MAP`, `normalize_metric_columns` | F6. Standard names; readers accept both old and new artifacts |

- **Unchanged numerically:** `sharpe_ratio`, `annualized_volatility`, `equity_curve`, `max_drawdown`, `cagr`, `turnover_series`, `fitness_score`, `information_coefficient`, `ic_summary`, `PerformanceMetrics`, and everything in `backtest.py`.
- `quantcard/evaluation/filters.py`: docstring only.

### 3.2 Scripts (affect future reruns only; no stored artifact was rewritten)

| Script | Fixes |
|---|---|
| `evaluate_mvo.py`, `evaluate_turnover_aware_mvo.py` | F1 columns and legends; F4 exact cost; F6 `MaxDD` column, axis label; F7 drawdown |
| `evaluate_alpha_pool.py` | F1 columns, stats box, metrics maps; F6 (stats box and four-portfolio summary no longer print MaxDD as a %); F7 (3 drawdown curves) |
| `evaluate_arw1.py`, `evaluate_arw1_smoothing.py`, `evaluate_arw2.py` | F1 columns and legends; F6; F7 |
| `compute_pnl_and_correlation_artifacts.py` | F1; F4 exact cost; F5 Calmar; F6 (8 MaxDD legends); F7 drawdown and rolling Sharpe |
| `generate_mvo_report_artifacts.py` | F1: annualized return derived **exactly** from the stored return series when reading old CSVs; Tables B/D/F, Chart 3 and the scatter use Annualized Return. The **hard-coded (stale) Sharpe/CAGR legend strings** in Chart 1 are replaced by values computed from the series. F5 Calmar; F6; F7 |
| `generate_table7.py` | F1/F6 via `normalize_metric_columns`; MaxDD shown as `.3f`; added the `sys.path` bootstrap |
| `render_universe50_equity_drawdown_revised.py` | F6 (reads `MaxDD` or legacy `Max Drawdown`; "MaxDDabs" → "MaxDD"); F7; added the `sys.path` bootstrap |
| `evaluate_realistic_costs.py` | Column `Max Drawdown` → `MaxDD` |

Frozen paper scripts under `papers/` and all existing artifacts were **not** modified.

### 3.3 New files
- `tests/test_metrics_standard.py`: 20 hand-verifiable tests.
- `scripts/recompute_metrics.py` → `experiments/metrics_audit/`: `standard_metrics.csv`, `old_vs_new.csv`, `figures/`.
- `METRICS_DEFINITIONS_AND_METHODOLOGY.md` and this report.

---

## 4. Tests

`tests/test_metrics_standard.py` uses the reference series R = [0, 0.10, −0.05, 0.02, −0.08, 0.03], with E = [1, 1.10, 1.05, 1.07, 0.99, 1.02]:

| Test | Hand value |
|---|---|
| Additive equity | [1.00, 1.10, 1.05, 1.07, 0.99, 1.02] |
| MaxDD | 1.10 − 0.99 = **0.11** |
| Drawdown path | [0, 0, −0.05, −0.03, −0.11, −0.08] |
| MaxDD can exceed 1 | R = [0.5, −2.0] → **2.0** |
| F3 peak set | [−0.10, 0.05] → 0; [0, −0.10, 0.05] → 0.10 |
| NaN bars dropped | remove the −0.05 bar → MaxDD 0.08 |
| Annualized Return | 0.02/6 × 8760 = **29.2** |
| Legacy growth | 1.02^(8760/6) − 1 (> 10⁶ × 29.2, illustrating F1); NaN when E_T ≤ 0 |
| Calmar | 29.2 / 0.11 |
| Sharpe, volatility, rolling Sharpe, rolling volatility | equal plain-numpy formulas; a zero-vol window gives NaN |
| Turnover | weight flip 0.5/−0.5 → −0.5/0.5 gives 2.0 |
| Cost | 6 bps RT → 3 bps per leg |
| Cumulative cost with a NaN bar | exact 0.00045 vs old approximation 0.00060 (F4 demonstrated) |
| Backtest reconciliation | gross − net = cost series per bar; Σ = gross − net total return |
| Rank IC | rows give 1.0 and −1.0 (4 assets) and −0.5 (3 assets, one NaN dropped); mean, ICIR and t-stat by hand |
| Column normalisation | legacy → standard; idempotent |

**Results:**

| Suite | Result |
|---|---|
| `tests/test_metrics_standard.py` | **20 passed** |
| Full suite | **941 passed** (921 before + 20 new), 0 failed |
| Plain-numpy independent check (3 configs × 7 metrics, no quantcard import) | max relative discrepancy **2.2e-16** |
| `--help` smoke test of every refactored CLI script | all OK; all scripts compile |
| Rerun of refactored `evaluate_mvo.py --universe Universe20 --cost-bps 6` into scratch, diffed against `experiments/alpha_level_mvo_6bps/Universe20/` | **all 14 shared numeric columns and all per-bar returns identical (max diff 0.0)**; only the documented columns differ |
| Run of refactored `generate_mvo_report_artifacts.py` (old CSV inputs → legacy-column reader) | completed; all 6 tables contain only standard columns. Output moved to scratch, so the repo was not changed |

`compute_pnl_and_correlation_artifacts.py` and `generate_table7.py` were not executed end to end, because they require multi-year IS re-backtests. They are covered by compilation, the unit tests of every helper they call, and the identical code paths exercised above.

---

## 5. Recalculation: old vs new

`scripts/recompute_metrics.py` read the stored return series of every config in `experiments/alpha_level_mvo` (3 bps), `alpha_level_mvo_6bps` (6 bps) and `turnover_aware_mvo` (6 bps): 4 universes × 4 configs × {gross, net} = 96 series. It rebuilt per-bar turnover from the stored weights and compared against the stored consolidated CSVs and the two `reports/multi_universe/cost_evaluation*` tables.

**1,309 stored values were compared** (`experiments/metrics_audit/old_vs_new.csv`).

### 5.1 Unchanged definitions: all reproduced (integrity gate; the script aborts on any miss)

| Metric | n | Max abs diff | Stored rounding |
|---|---|---|---|
| Net Sharpe | 128 | 4.9e-4 | 3 dp |
| Net Return | 128 | 5.0e-5 | 4 dp |
| MaxDD (was "Max Drawdown") | 128 | 4.9e-5 | 4 dp |
| Annual Vol | 96 | 5.0e-5 | 4 dp |
| Hourly / Daily Turnover | 128 / 96 | 5.0e-5 | 4 dp |
| Margin (bps) | 128 | 4.9e-3 | 2 dp |
| Legacy Additive-Equity Growth (was "CAGR") | 125 | 5.0e-5 | 4 dp (3 NaN, as stored) |
| Cumulative Cost (F4, exact) | 96 | 4.9e-5 | 4 dp |

Every difference is below half of the stored rounding unit, so it is rounding only. Also verified on every bar: gross − net = turnover × c / 2e4 (all 48 configs, residual < 1e-12).

### 5.2 Corrected definitions: material differences, all explained

**Annualized Return vs legacy "CAGR" (F1)** for `alpha_level_mvo_6bps` (the paper's 6 bps configurations):

| Config | Legacy "CAGR" | **Annualized Return** | Legacy Calmar | **Calmar** |
|---|---|---|---|---|
| U50 Pool EW 0 bps | 641.6% | **343.0%** | 24.16 | **12.92** |
| U50 Pool EW 6 bps | 198.8% | **145.4%** | 6.26 | **4.58** |
| U50 Qual MVO 0 bps | 429.6% | **259.3%** | 51.33 | **30.97** |
| U100 Pool MVO 0 bps | 383.8% | **239.0%** | 33.96 | **21.15** |
| U20 Pool EW 0 bps | 126.9% | **101.1%** | 2.02 | **1.61** |
| U20 Qual EW 6 bps | −99.3% | **−184.4%** | −0.98 | **−1.81** |
| U20 Pool MVO 6 bps | −94.9% | **−155.5%** | −0.92 | **−1.51** |
| U20 Qual MVO 6 bps | NaN (E_T ≤ 0) | **−221.6%** | NaN | **−1.87** |
| U100 Pool EW 6 bps | −0.1% | **−0.1%** | −0.00 | **−0.00** |

All 32 rows per experiment are in `old_vs_new.csv`.

- **Why gains shrink:** compounding `E_T` over 2.016 periods per year. For example, (2.70)^2.016 − 1 = 6.42 vs 1.70 × 2.016 = 3.43. Across 88 positive rows, legacy / new ranges from 1.05 to 1.96 (median 1.48).
- **Why losses grow:** compounding can never fall below −100%. Across 37 negative rows the legacy minimum is −99.3%, while the true annualized loss reaches −184%. In 3 rows the legacy value was NaN; it is now defined.
- **Effect on conclusions:** none on rankings. Annualized return and legacy growth are both monotone in Net Return for a fixed window (rank correlation 1.00). The magnitudes quoted in tables and charts were overstated for profitable books and understated for losing ones. Calmar rankings shift slightly (rank correlation 0.96 over 31 comparable rows).
- **The paper:** the submitted v3 table already calls this column "Annualized Arithmetic Return … not a conventional compounded CAGR", but its values are the legacy `E_T^{P/T} − 1` numbers. The paper is frozen and was not changed. If it is revised, its column should use `Annualized Return` from `experiments/metrics_audit/standard_metrics.csv`.

**Cumulative Cost (F4):** the approximation and the exact sum agree on every stored run (max diff 4.9e-5, rounding), because no stored series has a NaN bar. The fix prevents a silent error in future runs that do (demonstrated in `test_cumulative_cost_exact_vs_old_approximation`).

### 5.3 New tables and figures (`experiments/metrics_audit/`)

| Output | Content |
|---|---|
| `standard_metrics.csv` | 96 rows (experiment × universe × config × {gross, net}): Sharpe, Net Return, Annualized Return, Legacy growth, MaxDD, Annual Vol, Calmar, Hourly/Daily Turnover, Cumulative Cost, Margin, Periods |
| `old_vs_new.csv` | 1,309 rows: stored vs recomputed value, diff and reason code |
| `figures/<U>_equity_drawdown.png` | Additive equity (net) with Sharpe, Annualized Return and MaxDD in the legend, plus the drawdown path in initial-capital units |
| `figures/<U>_rolling_sharpe.png` | 720h rolling Sharpe, gross (solid) and net (dashed) |
| `figures/<U>_monthly_pnl.png` | Monthly additive net PnL per config |
| `figures/<U>_cost_analysis.png` | Gross vs net equity and cumulative transaction cost |

---

## 6. Constraint compliance

| Constraint | Status |
|---|---|
| No change to alpha mining, alpha formulas, portfolio construction, backtest logic, data, IS/OOS | ✅ `backtest.py`, `mvo.py`, `turnover_aware_mvo.py`, `arw*.py`, `autoalpha/`, `operators/`, `data/` untouched. The rerun reproduces stored returns bit for bit. |
| No strategy optimisation | ✅ Only reporting definitions changed. |
| Existing artifacts preserved; new outputs separate | ✅ Nothing under `alpha_pool/`, existing `experiments/*`, `storage/`, `reports/`, `papers/` or `data/` was modified. New outputs are in `experiments/metrics_audit/`. |
| No silent convention change | ✅ The legacy value is kept under an explicit name; every change is listed in §2–§3 with an old-vs-new table; readers accept old column names. |
| MaxDD convention preserved and named "MaxDD" | ✅ Formula unchanged; named MaxDD in code, columns, labels and docs. |
| Corrections verified independently | ✅ Plain-numpy recomputation, full integrity gate, script rerun diff. |
| Not committed | ✅ Working tree only. |

---

## 7. Remaining issues and recommendations (not implemented)

1. **Missing metrics:**
   - risk: Sortino and downside deviation; drawdown duration and time under water; worst/best period;
   - period-level: profit factor, win rate, expectancy;
   - predictive: Pearson IC, IC win rate, Newey–West IC t-stat;
   - portfolio: alpha PnL attribution, average pairwise return correlation, diversification ratio, effective number of bets;
   - costs: gross-vs-net Sharpe drag and break-even cost as library functions. `scripts/evaluate_realistic_costs.py` already computes the break-even fee; promote it later.
2. **F4b:** align the margin denominator in `backtest._summarize` with valid-PnL bars. This is a one-line change in the backtest module and needs explicit approval.
3. **Sharpe and IC t-stat ignore autocorrelation.** Hourly returns of high-turnover books may be autocorrelated; consider a Lo (2002) or Newey–West adjustment when reporting significance.
4. **Paper tables:** if the v3 paper is revised, replace the "Annualized Arithmetic Return" column values with `Annualized Return`, and display MaxDD with the same unit note.
5. **`PerformanceMetrics.cagr`** remains for backward compatibility. Once no consumer reads it, consider removing it in a future major version.
