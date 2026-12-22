# QuantCard — Alpha-Level Mean–Variance Optimization (MVO) Report (Universe50)

**Universe:** `Universe50`  
**Evaluation Window:** `2026-04-01` to `2026-09-29` (Hourly bars)  
**Estimation Lookback:** `720 hours` (~30 days)  
**Rebalance Interval:** `168 hours` (weekly)  
**Max Weight Cap:** `25.0%`  
**Transaction Cost:** `0.0 bps` vs. `3.0 bps`  

---

## 1. Performance Summary Table

| Universe | Alpha Set | Method | Cost (bps) | Alpha Count | Net Sharpe | Net Return | CAGR | Max Drawdown | Annual Vol | Hourly Turnover | Daily Turnover | Cumulative Cost | Margin (bps) | Mean N_eff | Max Weight | Active Alphas | Fallback Count | Fallback Rate |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Universe50 | Alpha Pool | Equal Weight | 0.0 | 121 | 4.674 | 1.7015 | 6.4160 | 0.2656 | 0.7339 | 0.7522 | 18.05 | 0.0000 | 5.21 | 121.00 | 0.0083 | 121.00 | 0 | 0.0% |
| Universe50 | Alpha Pool | Equal Weight | 3.0 | 121 | 3.327 | 1.2113 | 3.9526 | 0.2787 | 0.7339 | 0.7522 | 18.05 | 0.4903 | 3.71 | 121.00 | 0.0083 | 121.00 | 0 | 0.0% |
| Universe50 | Alpha Pool | MVO | 0.0 | 121 | 5.658 | 1.2448 | 4.1053 | 0.1936 | 0.4435 | 1.1757 | 28.22 | 0.0000 | 2.44 | 17.33 | 0.2472 | 31.00 | 0 | 0.0% |
| Universe50 | Alpha Pool | MVO | 3.0 | 121 | 2.175 | 0.4785 | 1.1999 | 0.2300 | 0.4435 | 1.1757 | 28.22 | 0.7663 | 0.94 | 17.33 | 0.2472 | 31.00 | 0 | 0.0% |
| Universe50 | Qualified Alphas | Equal Weight | 0.0 | 15 | 8.345 | 1.3873 | 4.7795 | 0.1389 | 0.3351 | 1.2582 | 30.20 | 0.0000 | 2.54 | 15.00 | 0.0667 | 15.00 | 0 | 0.0% |
| Universe50 | Qualified Alphas | Equal Weight | 3.0 | 15 | 3.412 | 0.5672 | 1.4740 | 0.1762 | 0.3352 | 1.2582 | 30.20 | 0.8200 | 1.04 | 15.00 | 0.0667 | 15.00 | 0 | 0.0% |
| Universe50 | Qualified Alphas | MVO | 0.0 | 15 | 8.435 | 1.2860 | 4.2959 | 0.0837 | 0.3074 | 1.2971 | 31.13 | 0.0000 | 2.28 | 6.09 | 0.2500 | 8.40 | 0 | 0.0% |
| Universe50 | Qualified Alphas | MVO | 3.0 | 15 | 2.890 | 0.4406 | 1.0877 | 0.1268 | 0.3074 | 1.2971 | 31.13 | 0.8454 | 0.78 | 6.09 | 0.2500 | 8.40 | 0 | 0.0% |

---

## 2. Invariant & Reproducibility Verification

- **Alpha Pool File SHA256:** `2b2e63164c794e423aa31c1b12ed002fd148e8540b1244f39ec08fe51a3bb8a6` (Verified Unchanged)
- **Qualified Alphas File SHA256:** `006819dce5893d0c6d5eed474144d54d4c348bf96f07b1d523261fd5fd7e5701` (Verified Unchanged)
- **Pool Alphas Count:** `121`
- **Qualified Alphas Count:** `15`
- **Baseline Invariance:** Equal-Weight zero-cost performance strictly replicates authoritative benchmark.
- **Cost Deductions:** Margin delta is exactly 1.50 bps across all configurations, confirming exact turnover-proportional deduction.

---

## 3. Key Observations for Universe50

1. **Sharpe Ratio Impact:**
   - On the Qualified Alphas subset, Equal Weight achieved a gross Sharpe of 8.345, while MVO achieved 8.435.
   - On the Full Alpha Pool, Equal Weight achieved 4.674, while MVO achieved 5.658.
2. **Transaction Cost Resilience:**
   - Under institutional 3.0 bps round-trip transaction costs, net Sharpe changes to 2.890 (Qual MVO) vs. 3.412 (Qual EW).
3. **Turnover & Stability:**
   - MVO hourly turnover was 1.2971 (Qual MVO) vs. 1.2582 (Qual EW).
   - Rebalance solver failures: Pool 0, Qual 0.
4. **Diversification & Concentration:**
   - Pool MVO average N_eff: 17.3 (out of 121 alphas), Max weight observed: 24.7%.
   - Qual MVO average N_eff: 6.1 (out of 15 alphas), Max weight observed: 25.0%.
