# QuantCard — Alpha-Level Mean–Variance Optimization (MVO) Report (Universe50)

**Universe:** `Universe50`  
**Evaluation Window:** `2026-04-01` to `2026-09-29` (Hourly bars)  
**Estimation Lookback:** `720 hours` (~30 days)  
**Rebalance Interval:** `168 hours` (weekly)  
**Max Weight Cap:** `25.0%`  
**Transaction Cost:** `0.0 bps` vs. `6.0 bps` (`3.0 bps` per side)  

---

## 1. Performance Summary Table

| Universe | Alpha Set | Method | Cost (bps) | Alpha Count | Net Sharpe | Net Return | CAGR | Max Drawdown | Annual Vol | Hourly Turnover | Daily Turnover | Cumulative Cost | Margin (bps) | Mean N_eff | Max Weight | Active Alphas | Fallback Count | Fallback Rate |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Universe50 | Alpha Pool | Equal Weight | 0.0 | 121 | 4.674 | 1.7015 | 6.4160 | 0.2656 | 0.7339 | 0.7522 | 18.05 | 0.0000 | 5.21 | 121.00 | 0.0083 | 121.00 | 0 | 0.0% |
| Universe50 | Alpha Pool | Equal Weight | 6.0 | 121 | 1.980 | 0.7210 | 1.9878 | 0.3174 | 0.7340 | 0.7522 | 18.05 | 0.9805 | 2.21 | 121.00 | 0.0083 | 121.00 | 0 | 0.0% |
| Universe50 | Alpha Pool | MVO | 0.0 | 121 | 5.658 | 1.2448 | 4.1053 | 0.1936 | 0.4435 | 1.1757 | 28.22 | 0.0000 | 2.44 | 17.33 | 0.2472 | 31.00 | 0 | 0.0% |
| Universe50 | Alpha Pool | MVO | 6.0 | 121 | -1.308 | -0.2877 | -0.4954 | 0.3658 | 0.4435 | 1.1757 | 28.22 | 1.5325 | -0.56 | 17.33 | 0.2472 | 31.00 | 0 | 0.0% |
| Universe50 | Qualified Alphas | Equal Weight | 0.0 | 15 | 8.345 | 1.3873 | 4.7795 | 0.1389 | 0.3351 | 1.2582 | 30.20 | 0.0000 | 2.54 | 15.00 | 0.0667 | 15.00 | 0 | 0.0% |
| Universe50 | Qualified Alphas | Equal Weight | 6.0 | 15 | -1.520 | -0.2528 | -0.4444 | 0.3324 | 0.3352 | 1.2582 | 30.20 | 1.6401 | -0.46 | 15.00 | 0.0667 | 15.00 | 0 | 0.0% |
| Universe50 | Qualified Alphas | MVO | 0.0 | 15 | 8.435 | 1.2860 | 4.2959 | 0.0837 | 0.3074 | 1.2971 | 31.13 | 0.0000 | 2.28 | 6.09 | 0.2500 | 8.40 | 0 | 0.0% |
| Universe50 | Qualified Alphas | MVO | 6.0 | 15 | -2.653 | -0.4047 | -0.6486 | 0.4786 | 0.3075 | 1.2971 | 31.13 | 1.6907 | -0.72 | 6.09 | 0.2500 | 8.40 | 0 | 0.0% |

---

## 2. Invariant & Reproducibility Verification

- **Alpha Pool File SHA256:** `2b2e63164c794e423aa31c1b12ed002fd148e8540b1244f39ec08fe51a3bb8a6` (Verified Unchanged)
- **Qualified Alphas File SHA256:** `006819dce5893d0c6d5eed474144d54d4c348bf96f07b1d523261fd5fd7e5701` (Verified Unchanged)
- **Pool Alphas Count:** `121`
- **Qualified Alphas Count:** `15`
- **Baseline Invariance:** Equal-Weight zero-cost performance strictly replicates authoritative benchmark.
- **Cost Deductions:** Margin delta is exactly 3.00 bps across all configurations, confirming exact turnover-proportional deduction.

---

## 3. Key Observations for Universe50

1. **Sharpe Ratio Impact:**
   - On the Qualified Alphas subset, Equal Weight achieved a gross Sharpe of 8.345, while MVO achieved 8.435.
   - On the Full Alpha Pool, Equal Weight achieved 4.674, while MVO achieved 5.658.
2. **Transaction Cost Resilience:**
   - Under institutional 6.0 bps round-trip transaction costs (3.0 bps per side), net Sharpe changes to -2.653 (Qual MVO) vs. -1.520 (Qual EW).
3. **Turnover & Stability:**
   - MVO hourly turnover was 1.2971 (Qual MVO) vs. 1.2582 (Qual EW).
   - Rebalance solver failures: Pool 0, Qual 0.
4. **Diversification & Concentration:**
   - Pool MVO average N_eff: 17.3 (out of 121 alphas), Max weight observed: 24.7%.
   - Qual MVO average N_eff: 6.1 (out of 15 alphas), Max weight observed: 25.0%.
