# QuantCard: Metric Definitions and Methodology

**Version:** 2026-11-08 (metrics audit). **Code:** `quantcard/evaluation/metrics.py` (the only place metric formulas live).
**Scope:** every metric QuantCard currently computes. Metrics that are not yet implemented are listed in §8.

---

## 1. Accounting conventions (apply to every metric)

| Convention | Definition |
|---|---|
| Frequency | Hourly bars. Annualisation factor **P = 8,760** (24 × 365; crypto trades continuously). `PERIODS_PER_YEAR_1H`. |
| Position convention | At each bar, target weights are dollar-neutral (Σwᵢ ≈ 0) with unit gross exposure (Σ\|wᵢ\| = 1). `to_positions`. |
| Execution lag | Weights decided at bar *t* are held during bar *t+1* (lag = 1). Applied once, in `_pnl_from_weights`. |
| Period return Rₜ | `Rₜ = Σᵢ w_{i,t−1} · r_{i,t}`, where r is the raw-close bar return. Units: **fraction of initial capital** (the book is re-scaled to unit gross every bar). |
| **Additive PnL** | PnL does **not** compound into position size. Equity is **Eₜ = 1 + Σ_{s=1}^{t} R_s** (`equity_curve`). |
| Compounded equity | ∏(1+Rₜ). **Not used** by any QuantCard metric, because the strategy does not reinvest. A true CAGR is therefore not reported. |
| Missing values | A bar whose PnL is unknown (open position with an unknown return) is NaN and is **dropped** from every metric. In equity and drawdown paths it is treated as 0 PnL. A bar with no position earns exactly 0. |
| Risk-free rate | 0 everywhere. |
| Std. deviation | Sample standard deviation, ddof = 1, everywhere. |
| Gross vs net | **Gross** = 0 bps cost; **net** = after transaction costs. They are always computed from the same weights and reported in separate rows or columns. |

---

## 2. Performance metrics

| Metric (column) | Formula | Units | Code | Notes |
|---|---|---|---|---|
| **Net Return** (also "Total PnL") | $\sum_t R_t$ | initial-capital units | `PerformanceMetrics.total_return` | Additive. +0.72 means +72% of initial capital. Can be below −1. |
| **Annualized Return** | $\bar R \cdot P = \frac{P}{T}\sum_t R_t$ | initial capital per year | `annualized_return`, `annualized_return_from_metrics` | **Primary annualized metric** (corrected in the 2026-11 audit). Correct for constant-capital, additive PnL. |
| Legacy Additive-Equity Growth (formerly "CAGR") | $E_T^{\,P/T} - 1$ | per year | `cagr` (legacy) | **Do not use for reporting.** It compounds an additive stream: it overstates gains (+170% in 6 months → 642%/yr vs 343%/yr) and understates losses, since it is bounded at −100%. NaN when $E_T \le 0$. Kept only so existing filters and artifacts stay reproducible. |
| **Sharpe** ("Net Sharpe" / "Gross Sharpe") | $\frac{\bar R}{\sigma_R}\sqrt{P}$ | annualised, dimensionless | `sharpe_ratio` | NaN if fewer than 2 observations or σ ≤ 1e-12. Assumes i.i.d. returns (no autocorrelation adjustment). |
| **Annual Vol** | $\sigma_R\sqrt{P}$ | initial capital per year | `annualized_volatility` | ddof = 1. |
| **Calmar** | Annualized Return / MaxDD | dimensionless | `calmar_ratio`, `calmar_from_metrics` | Both terms are in initial-capital units. NaN when MaxDD = 0 (corrected in the 2026-11 audit; previously legacy CAGR / MaxDD). |
| Fitness | $\text{Sharpe}\cdot\sqrt{\lvert\text{Net Return}\rvert / \overline{\text{turnover}}}$ | dimensionless | `fitness_score` | WorldQuant-style. Here turnover is the mean **hourly** turnover, so values are not comparable to daily-data fitness. Used by the single-alpha promotion filter. |

---

## 3. Risk metrics

### MaxDD (agreed convention)

$$E_t = 1 + \sum_{s=1}^{t} R_s, \qquad \text{MaxDD} = \max_t\Big(\max_{s\le t} E_s - E_t\Big)$$

- **Name:** "MaxDD" in code, columns, plot labels and documents (column `MaxDD`; function `max_drawdown`).
- **Units:** initial-capital units. MaxDD = 0.25 means equity fell by 0.25 × the initial capital from a previous peak. It is **not** a percentage of peak equity. It can exceed 1.0 when cumulative PnL falls below zero, in which case a real account would have been liquidated.
- **Peak set:** $s \ge 1$, so the initial capital $E_0 = 1$ is not a peak candidate. In QuantCard backtests the first return is always exactly 0 (the 1-bar lag means no position), so $E_1 = E_0$ and this never changes the result. A unit test documents this (`test_maxdd_peak_excludes_initial_capital_f3`).
- **Missing values:** NaN bars are dropped before accumulation.
- **Display:** a plain number with three decimals (e.g. `MaxDD 0.317`). It is not formatted as a percentage.

| Metric | Formula | Units | Code |
|---|---|---|---|
| Drawdown path | $E_t - \max_{s\le t}E_s$ (≤ 0) | initial-capital units | `drawdown_series` (from returns), `drawdown_from_equity` (from an equity curve) |

---

## 4. Predictive-quality metrics (signal level, not PnL)

These describe how well an alpha **ranks** next-bar returns. They are computed on the signal panel, not on portfolio returns, and are never mixed with PnL metrics.

| Metric | Formula | Units | Code | Notes |
|---|---|---|---|---|
| **Rank IC** (shown as "IC" in older outputs) | Per timestamp: Spearman correlation between the signal at *t* and the forward return $r_{t\to t+h}$ across symbols. Reported value = mean over timestamps. | correlation, [−1, 1] | `information_coefficient` → mean via `ic_summary` | Ties get average ranks. A timestamp needs at least 3 symbols with both values. Forward return: $\text{close}_{t+h}/\text{close}_t - 1$ with $h = 1$ in search. This is the same return that weights decided at *t* earn in the backtest. No Pearson IC is computed. |
| **Rank ICIR** (field `ir`, "IC IR") | $\overline{IC}/\sigma_{IC}$ | per-period, **not annualised** | `ic_summary` | ddof = 1. |
| IC t-stat | $\text{ICIR}\cdot\sqrt{n}$ | — | `ic_summary` | Assumes independent IC observations. With $h = 1$ there is no overlap, but IC serial correlation is ignored, so treat it as indicative. |

**Signal similarity is not return correlation.** Alpha-pool diversity (`pool_aggregator`, `pca_qd.true_similarity`) measures the time-averaged cross-sectional correlation of **signal values**. It does not measure the correlation of the alphas' PnL streams.

---

## 5. Trading and cost metrics

| Metric | Formula | Units | Code | Notes |
|---|---|---|---|---|
| **Turnover** (per bar) | $\tau_t = \sum_i \lvert w^{held}_{i,t} - w^{held}_{i,t-1}\rvert$ | fraction of gross book, **one-way** | `turnover_series`, `turnover_from_weights` | Computed on held (post-lag) weights. NaN weight → 0 position, so a universe exit counts as a trade. The initial entry is counted; the final liquidation is not. |
| **Hourly Turnover** | mean of $\tau_t$ over valid bars | per hour | `PerformanceMetrics.turnover` | 0.75 = 75% of gross exposure traded each hour. |
| Daily Turnover | Hourly Turnover × 24 | per day | — | |
| **Transaction cost** (per bar) | $c_t = \tau_t \cdot \text{cost\_bps}/(2\times10^4)$ | initial-capital units | `cost_series` | `cost_bps` is **round-trip**. Each one-way leg pays half (6 bps RT = 3 bps per side). Identical to the backtest's deduction. |
| **Cumulative Cost** | $\sum_t c_t$ over bars with valid PnL | initial-capital units | `cumulative_cost` | Exact. Corrected in the 2026-11 audit; previously approximated as mean τ × bar count. |
| **Gross / Net return** | gross = $\sum R_t$ at 0 bps; net = gross − Cumulative Cost | initial-capital units | backtest | Always reported separately. "Cost-adjusted Sharpe" = Sharpe of the net series. |
| **Margin (bps)** | Net Return / $\sum_t \tau_t$ × 10⁴ | bps of PnL per unit one-way turnover | `backtest._summarize` | Gross margin = the break-even **per-side** cost. Known latent inconsistency: the numerator drops NaN-PnL bars but the denominator does not (no effect when there are no NaN bars; see audit F4b). |

The execution-realistic cost model (taker/maker fees, spread, square-root impact, funding) is documented separately in `A_report.md` and `quantcard/evaluation/costs.py`.

---

## 6. Portfolio and diversification metrics (as currently implemented)

| Metric | Formula | Code | Notes |
|---|---|---|---|
| Portfolio return, Sharpe, Annual Vol, MaxDD | §2–§3 applied to the combined book's $R_t$ | `backtest_portfolio` | Same definitions as single alphas. |
| **Mean N_eff** (MVO / ARW) | $N_{eff,t} = 1/\sum_k a_{k,t}^2$ over alpha-level weights $a$, averaged over time | `mvo.MVODiagnostics.mean_neff` | For equal weight, N_eff = alpha count by definition. |
| Max Weight, Active Alphas | max $a_{k,t}$; count of $a_{k,t} > 10^{-4}$ | MVO / ARW diagnostics | |
| Alpha return correlation | Pearson correlation of per-alpha PnL series | `compute_pnl_and_correlation_artifacts.py` | Report artifact only; no library function. |

---

## 7. Rolling diagnostics

| Metric | Formula | Code |
|---|---|---|
| Rolling Sharpe | $\text{mean}_{w}(R)/\text{std}_{w}(R)\cdot\sqrt{P}$, default w = 720 h (30 days) | `rolling_sharpe` (NaN for zero-vol windows) |
| Rolling volatility | $\text{std}_{w}(R)\sqrt{P}$ | `rolling_volatility` |
| Monthly PnL | Σ of $R_t$ within each calendar month (additive) | `scripts/recompute_metrics.py` figures |

---

## 8. Standard labels and legacy columns

`METRIC_LABELS` in `metrics.py` fixes one display name per metric. `normalize_metric_columns()` maps legacy column names in existing artifacts, so readers accept both:

| Legacy column (existing artifacts) | Standard column (new outputs) |
|---|---|
| `Max Drawdown` | `MaxDD` |
| `CAGR` | `Legacy Additive-Equity Growth` (plus a new `Annualized Return` column) |

Existing artifacts on disk are **not rewritten**; they keep their original column names.

**Not yet implemented** (deliberately out of scope for this audit): Sortino, downside deviation, drawdown duration and time under water, worst/best period, profit factor, win rate, expectancy, Pearson IC, IC win rate, autocorrelation-robust (Newey–West) IC t-stat, alpha PnL contribution and attribution, average pairwise return correlation, diversification ratio, effective number of bets. See `METRICS_AUDIT_REPORT.md` §7.

---

## 9. Interpretation guide

- **Compare strategies on Sharpe and Annualized Return.** Never on the legacy growth figure.
- **Read MaxDD against Net Return**, in the same units: a book with Net Return +0.72 and MaxDD 0.32 gave back up to 0.32 × initial capital along the way.
- **Gross Margin vs fee per side:** a strategy is viable only if gross Margin (bps) clearly exceeds the realistic one-way cost (fee + half-spread + impact).
- **Rank IC answers "does the signal rank returns?"** It ignores trading costs and position sizing; a high IC with high turnover can still lose money net.
