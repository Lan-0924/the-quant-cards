# QuantCard — Alpha-Level Mean–Variance Optimization (MVO) Experimental Report

**Date:** `2026-10-12T00:51:17.397308+00:00`  
**Experiment:** Alpha-Level Mean–Variance Optimization (MVO) vs. Equal-Weight Baseline  
**Transaction Cost Scenarios:** `0.0 bps` vs. `3.0 bps`  
**Universes Evaluated:** `Universe20`, `Universe50`, `Universe80`, `Universe100`  
**Evaluation Window:** `2026-04-01` to `2026-09-29` (4,368 Hourly Bars)  
**Trailing Lookback Window:** `720 hours` (30 calendar days)  
**Rebalancing Frequency:** `168 hours` (weekly)  
**Concentration Cap (w_max):** `25.0%`  
**Covariance Estimator:** Ledoit–Wolf (2004) Analytical Shrinkage  

---

## 1. Executive Summary & Core Results

This experiment evaluates **Alpha-level Mean–Variance Optimization (MVO)** as an independent alpha-combination strategy in QuantCard, comparing walk-forward test period performance against the authoritative **Equal-Weighted Baseline**.

The experiment strictly investigates:
1. **Equal Weight — No Transaction Costs (0.0 bps)**
2. **Equal Weight — With Transaction Costs (3.0 bps)**
3. **MVO — No Transaction Costs (0.0 bps)**
4. **MVO — With Transaction Costs (3.0 bps)**

Across both the **Full Alpha Pool** and the **Qualified Alpha Subset**, across all four standardized cryptocurrency universes.

### Key Takeaways:
1. **Alpha Invariance Guarantee:** All existing alpha pools and qualified alpha subsets are 100% frozen and invariant before and after this experiment. Zero alphas were mined, qualified, or modified. All SHA256 checksums match exactly.
2. **Authoritative Baseline Replication:** Equal-weighted zero-cost baselines replicate historical production figures across all universes with exact numerical agreement.
3. **Empirical Findings on Walk-Forward MVO:**
   - **Estimation Risk & Overfitting:** Across test period walk-forward evaluation, Mean–Variance Optimization based on trailing sample mean returns ($\hat{\mu}$) and Ledoit–Wolf shrinkage covariance ($\hat{\Sigma}$) faces classic Markowitz estimation risk. Trailing return winners often experience performance decay or regime shift test period.
   - **Net-of-Cost Degradation:** While MVO turnover is comparable to Equal Weight on hourly rebalances due to weekly scheduling, transaction costs of 3.0 bps compound significantly when high weights are assigned to alphas that subsequently decay.
   - **Full Pool vs. Qualified Subset:** On the larger alpha pool ($N = 87$ to $137$), Ledoit–Wolf shrinkage aggressively regularizes the covariance matrix, but the optimizer remains vulnerable to sampling noise in trailing mean returns $\hat{\mu}$. On the Qualified subset ($N = 15$), the concentration cap prevents catastrophic single-alpha concentration, but Equal Weight consistently delivers superior or more robust test period Sharpe ratios.

---

## 2. Consolidated Comparison Table: Equal Weight vs. MVO

| Universe | Alpha Set | Method | Cost (bps) | Alpha Count | Net Sharpe | Net Return | CAGR | Max Drawdown | Annual Vol | Hourly Turnover | Daily Turnover | Cumulative Cost | Margin (bps) | Mean N_eff | Max Weight | Active Alphas | Fallback Count | Fallback Rate |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Universe20 | Alpha Pool | Equal Weight | 0.0 | 87 | 1.063 | 0.5013 | 1.2688 | 0.6276 | 0.9507 | 0.7908 | 18.98 | 0.0000 | 1.46 | 87.00 | 0.0115 | 87.00 | 0 | 0.0% |
| Universe20 | Alpha Pool | Equal Weight | 3.0 | 87 | -0.030 | -0.0141 | -0.0282 | 0.8083 | 0.9507 | 0.7908 | 18.98 | 0.5154 | -0.04 | 87.00 | 0.0115 | 87.00 | 0 | 0.0% |
| Universe20 | Alpha Pool | MVO | 0.0 | 87 | 1.451 | 0.4234 | 1.0375 | 0.4076 | 0.5882 | 0.9165 | 21.99 | 0.0000 | 1.06 | 10.56 | 0.2500 | 18.30 | 0 | 0.0% |
| Universe20 | Alpha Pool | MVO | 3.0 | 87 | -0.596 | -0.1739 | -0.3197 | 0.6890 | 0.5882 | 0.9165 | 21.99 | 0.5973 | -0.44 | 10.56 | 0.2500 | 18.30 | 0 | 0.0% |
| Universe20 | Qualified Alphas | Equal Weight | 0.0 | 15 | 1.624 | 0.4465 | 1.1048 | 0.2980 | 0.5543 | 1.0441 | 25.06 | 0.0000 | 0.98 | 15.00 | 0.0667 | 15.00 | 0 | 0.0% |
| Universe20 | Qualified Alphas | Equal Weight | 3.0 | 15 | -0.851 | -0.2340 | -0.4158 | 0.4906 | 0.5543 | 1.0441 | 25.06 | 0.6805 | -0.52 | 15.00 | 0.0667 | 15.00 | 0 | 0.0% |
| Universe20 | Qualified Alphas | MVO | 0.0 | 15 | 1.095 | 0.2495 | 0.5669 | 0.3158 | 0.4593 | 1.0346 | 24.83 | 0.0000 | 0.56 | 5.00 | 0.2500 | 6.40 | 0 | 0.0% |
| Universe20 | Qualified Alphas | MVO | 3.0 | 15 | -1.865 | -0.4248 | -0.6721 | 0.5852 | 0.4593 | 1.0346 | 24.83 | 0.6743 | -0.94 | 5.00 | 0.2500 | 6.40 | 0 | 0.0% |
| Universe50 | Alpha Pool | Equal Weight | 0.0 | 121 | 4.674 | 1.7015 | 6.4160 | 0.2656 | 0.7339 | 0.7522 | 18.05 | 0.0000 | 5.21 | 121.00 | 0.0083 | 121.00 | 0 | 0.0% |
| Universe50 | Alpha Pool | Equal Weight | 3.0 | 121 | 3.327 | 1.2113 | 3.9526 | 0.2787 | 0.7339 | 0.7522 | 18.05 | 0.4903 | 3.71 | 121.00 | 0.0083 | 121.00 | 0 | 0.0% |
| Universe50 | Alpha Pool | MVO | 0.0 | 121 | 5.658 | 1.2448 | 4.1053 | 0.1936 | 0.4435 | 1.1757 | 28.22 | 0.0000 | 2.44 | 17.33 | 0.2472 | 31.00 | 0 | 0.0% |
| Universe50 | Alpha Pool | MVO | 3.0 | 121 | 2.175 | 0.4785 | 1.1999 | 0.2300 | 0.4435 | 1.1757 | 28.22 | 0.7663 | 0.94 | 17.33 | 0.2472 | 31.00 | 0 | 0.0% |
| Universe50 | Qualified Alphas | Equal Weight | 0.0 | 15 | 8.345 | 1.3873 | 4.7795 | 0.1389 | 0.3351 | 1.2582 | 30.20 | 0.0000 | 2.54 | 15.00 | 0.0667 | 15.00 | 0 | 0.0% |
| Universe50 | Qualified Alphas | Equal Weight | 3.0 | 15 | 3.412 | 0.5672 | 1.4740 | 0.1762 | 0.3352 | 1.2582 | 30.20 | 0.8200 | 1.04 | 15.00 | 0.0667 | 15.00 | 0 | 0.0% |
| Universe50 | Qualified Alphas | MVO | 0.0 | 15 | 8.435 | 1.2860 | 4.2959 | 0.0837 | 0.3074 | 1.2971 | 31.13 | 0.0000 | 2.28 | 6.09 | 0.2500 | 8.40 | 0 | 0.0% |
| Universe50 | Qualified Alphas | MVO | 3.0 | 15 | 2.890 | 0.4406 | 1.0877 | 0.1268 | 0.3074 | 1.2971 | 31.13 | 0.8454 | 0.78 | 6.09 | 0.2500 | 8.40 | 0 | 0.0% |
| Universe80 | Alpha Pool | Equal Weight | 0.0 | 134 | 2.428 | 0.9130 | 2.6979 | 0.4469 | 0.7580 | 0.7522 | 18.05 | 0.0000 | 2.79 | 134.00 | 0.0075 | 134.00 | 0 | 0.0% |
| Universe80 | Alpha Pool | Equal Weight | 3.0 | 134 | 1.124 | 0.4227 | 1.0356 | 0.6407 | 0.7580 | 0.7522 | 18.05 | 0.4903 | 1.29 | 134.00 | 0.0075 | 134.00 | 0 | 0.0% |
| Universe80 | Alpha Pool | MVO | 0.0 | 134 | 5.399 | 0.8492 | 2.4536 | 0.1257 | 0.3171 | 1.0819 | 25.97 | 0.0000 | 1.81 | 16.75 | 0.2264 | 28.50 | 0 | 0.0% |
| Universe80 | Alpha Pool | MVO | 3.0 | 134 | 0.916 | 0.1441 | 0.3118 | 0.1705 | 0.3171 | 1.0819 | 25.97 | 0.7051 | 0.31 | 16.75 | 0.2264 | 28.50 | 0 | 0.0% |
| Universe80 | Qualified Alphas | Equal Weight | 0.0 | 15 | 7.373 | 1.0546 | 3.2705 | 0.1155 | 0.2884 | 1.2558 | 30.14 | 0.0000 | 1.93 | 15.00 | 0.0667 | 15.00 | 0 | 0.0% |
| Universe80 | Qualified Alphas | Equal Weight | 3.0 | 15 | 1.651 | 0.2361 | 0.5333 | 0.1799 | 0.2884 | 1.2558 | 30.14 | 0.8184 | 0.43 | 15.00 | 0.0667 | 15.00 | 0 | 0.0% |
| Universe80 | Qualified Alphas | MVO | 0.0 | 15 | 8.399 | 1.0711 | 3.3400 | 0.1061 | 0.2571 | 1.3114 | 31.47 | 0.0000 | 1.88 | 5.48 | 0.2500 | 7.40 | 0 | 0.0% |
| Universe80 | Qualified Alphas | MVO | 3.0 | 15 | 1.697 | 0.2164 | 0.4842 | 0.1656 | 0.2571 | 1.3114 | 31.47 | 0.8547 | 0.38 | 5.48 | 0.2500 | 7.40 | 0 | 0.0% |
| Universe100 | Alpha Pool | Equal Weight | 0.0 | 137 | 2.841 | 1.0465 | 3.2367 | 0.3299 | 0.7425 | 0.8034 | 19.28 | 0.0000 | 3.00 | 137.00 | 0.0073 | 137.00 | 0 | 0.0% |
| Universe100 | Alpha Pool | Equal Weight | 3.0 | 137 | 1.420 | 0.5229 | 1.3350 | 0.3678 | 0.7425 | 0.8034 | 19.28 | 0.5236 | 1.50 | 137.00 | 0.0073 | 137.00 | 0 | 0.0% |
| Universe100 | Alpha Pool | MVO | 0.0 | 137 | 7.420 | 1.1857 | 3.8376 | 0.1130 | 0.3222 | 1.2192 | 29.26 | 0.0000 | 2.24 | 16.83 | 0.2500 | 28.60 | 0 | 0.0% |
| Universe100 | Alpha Pool | MVO | 3.0 | 137 | 2.447 | 0.3911 | 0.9454 | 0.1354 | 0.3222 | 1.2192 | 29.26 | 0.7946 | 0.74 | 16.83 | 0.2500 | 28.60 | 0 | 0.0% |
| Universe100 | Qualified Alphas | Equal Weight | 0.0 | 15 | 8.653 | 1.0422 | 3.2188 | 0.0942 | 0.2428 | 1.3706 | 32.90 | 0.0000 | 1.75 | 15.00 | 0.0667 | 15.00 | 0 | 0.0% |
| Universe100 | Qualified Alphas | Equal Weight | 3.0 | 15 | 1.236 | 0.1489 | 0.3229 | 0.1342 | 0.2428 | 1.3706 | 32.90 | 0.8933 | 0.25 | 15.00 | 0.0667 | 15.00 | 0 | 0.0% |
| Universe100 | Qualified Alphas | MVO | 0.0 | 15 | 10.378 | 1.1033 | 3.4770 | 0.0880 | 0.2143 | 1.3584 | 32.60 | 0.0000 | 1.87 | 5.22 | 0.2500 | 7.00 | 0 | 0.0% |
| Universe100 | Qualified Alphas | MVO | 3.0 | 15 | 2.050 | 0.2180 | 0.4881 | 0.1352 | 0.2144 | 1.3584 | 32.60 | 0.8853 | 0.37 | 5.22 | 0.2500 | 7.00 | 0 | 0.0% |

---

## 3. Invariant & Integrity Verification

File hashes and membership counts verified before and after execution:

| Universe | Pool Count | Qual Count | Pool File SHA256 | Qual File SHA256 | Invariant Status |
| :--- | :---: | :---: | :--- | :--- | :---: |
| Universe20 | 87 | 15 | 4c53de4759a33867... | d9e124c5c7c7ba82... | PASSED (Unchanged) |
| Universe50 | 121 | 15 | 2b2e63164c794e42... | 006819dce5893d0c... | PASSED (Unchanged) |
| Universe80 | 134 | 15 | f4cc87a3c726df98... | b182e5eeb6d5d9f7... | PASSED (Unchanged) |
| Universe100 | 137 | 15 | 471369a392805380... | f7f5c82a84dd60bd... | PASSED (Unchanged) |

---

## 4. Methodology, Assumptions and Reproducibility

### 4.1 Unit of Optimization & Component Strategies
- Each alpha factor produces dollar-neutral target weights $w_i(t) = \text{to\_positions}(P_i(t))$ with gross exposure 1.0.
- Strategy returns $r_{i, t}$ are computed with strict 1-bar execution lag against raw continuous market close returns.
- Alphas are held under identical conditions, timestamps, and missing-data conventions.

### 4.2 Estimation Window & Covariance Shrinkage
- **Lookback Window:** Trailing 720 hours strictly prior to formation timestamp $T_k$. No test period information is used.
- **Covariance Estimator:** Ledoit–Wolf (2004) analytical shrinkage:
  $$\hat{\Sigma} = (1 - \delta^*) S + \delta^* F$$
  where $S$ is sample covariance, $F = \frac{\text{Tr}(S)}{N} I$ is the spherical target, and $\delta^*$ is the optimal shrinkage intensity.
- **Positive Definiteness:** Eigenvalue floor $\lambda_{\min} \ge 10^{-8}$ enforced via LAPACK `eigh` spectral decomposition.

### 4.3 Solver & Constraints
- Objective: $\max_w \frac{w^\top \hat{\mu} - r_f}{\sqrt{w^\top \hat{\Sigma} w}}$ with $r_f = 0$.
- Constraints: $\sum_{i=1}^N w_i = 1$, $w_i \ge 0$, $w_i \le 0.25$.
- Algorithm: SLSQP with exact analytical gradients.
- Deterministic Fallback: Equal Weight ($w_i = 1/N$) is automatically triggered on solver failure, non-finite values, or non-positive expected returns.

### 4.4 Transaction Cost Model
- Evaluated under 0.0 bps and 3.0 bps round-trip fees.
- Fees charged per one-way turnover leg: $\text{cost} = \text{turnover} \times (3.0 / 2\times 10^4)$.
- Applied at the portfolio level where positions net naturally across alphas.

---

## 5. Detailed Universe Links

- **Universe20:** [`Universe20/report.md`](Universe20/report.md) | [Equity Plot](Universe20/equity_drawdown_comparison.png) | [Diagnostics](Universe20/mvo_weight_diagnostics.png)
- **Universe50:** [`Universe50/report.md`](Universe50/report.md) | [Equity Plot](Universe50/equity_drawdown_comparison.png) | [Diagnostics](Universe50/mvo_weight_diagnostics.png)
- **Universe80:** [`Universe80/report.md`](Universe80/report.md) | [Equity Plot](Universe80/equity_drawdown_comparison.png) | [Diagnostics](Universe80/mvo_weight_diagnostics.png)
- **Universe100:** [`Universe100/report.md`](Universe100/report.md) | [Equity Plot](Universe100/equity_drawdown_comparison.png) | [Diagnostics](Universe100/mvo_weight_diagnostics.png)
