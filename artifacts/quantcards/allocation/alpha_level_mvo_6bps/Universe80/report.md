# QuantCard — Alpha-Level Mean–Variance Optimization (MVO) Report (Universe80)

**Universe:** `Universe80`  
**Evaluation Window:** `2026-04-01` to `2026-09-29` (Hourly bars)  
**Estimation Lookback:** `720 hours` (~30 days)  
**Rebalance Interval:** `168 hours` (weekly)  
**Max Weight Cap:** `25.0%`  
**Transaction Cost:** `0.0 bps` vs. `6.0 bps` (`3.0 bps` per side)  

---

## 1. Performance Summary Table

| Universe | Alpha Set | Method | Cost (bps) | Alpha Count | Net Sharpe | Net Return | CAGR | Max Drawdown | Annual Vol | Hourly Turnover | Daily Turnover | Cumulative Cost | Margin (bps) | Mean N_eff | Max Weight | Active Alphas | Fallback Count | Fallback Rate |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Universe80 | Alpha Pool | Equal Weight | 0.0 | 134 | 2.428 | 0.9130 | 2.6979 | 0.4469 | 0.7580 | 0.7522 | 18.05 | 0.0000 | 2.79 | 134.00 | 0.0075 | 134.00 | 0 | 0.0% |
| Universe80 | Alpha Pool | Equal Weight | 6.0 | 134 | -0.180 | -0.0676 | -0.1316 | 0.8347 | 0.7580 | 0.7522 | 18.05 | 0.9805 | -0.21 | 134.00 | 0.0075 | 134.00 | 0 | 0.0% |
| Universe80 | Alpha Pool | MVO | 0.0 | 134 | 5.399 | 0.8492 | 2.4536 | 0.1257 | 0.3171 | 1.0819 | 25.97 | 0.0000 | 1.81 | 16.75 | 0.2264 | 28.50 | 0 | 0.0% |
| Universe80 | Alpha Pool | MVO | 6.0 | 134 | -3.566 | -0.5611 | -0.8099 | 0.5733 | 0.3172 | 1.0819 | 25.97 | 1.4103 | -1.19 | 16.75 | 0.2264 | 28.50 | 0 | 0.0% |
| Universe80 | Qualified Alphas | Equal Weight | 0.0 | 15 | 7.373 | 1.0546 | 3.2705 | 0.1155 | 0.2884 | 1.2558 | 30.14 | 0.0000 | 1.93 | 15.00 | 0.0667 | 15.00 | 0 | 0.0% |
| Universe80 | Qualified Alphas | Equal Weight | 6.0 | 15 | -4.071 | -0.5823 | -0.8280 | 0.5948 | 0.2884 | 1.2558 | 30.14 | 1.6369 | -1.07 | 15.00 | 0.0667 | 15.00 | 0 | 0.0% |
| Universe80 | Qualified Alphas | MVO | 0.0 | 15 | 8.399 | 1.0711 | 3.3400 | 0.1061 | 0.2571 | 1.3114 | 31.47 | 0.0000 | 1.88 | 5.48 | 0.2500 | 7.40 | 0 | 0.0% |
| Universe80 | Qualified Alphas | MVO | 6.0 | 15 | -5.005 | -0.6384 | -0.8713 | 0.6560 | 0.2571 | 1.3114 | 31.47 | 1.7094 | -1.12 | 5.48 | 0.2500 | 7.40 | 0 | 0.0% |

---

## 2. Invariant & Reproducibility Verification

- **Alpha Pool File SHA256:** `f4cc87a3c726df98f13a5c36d2634fac60f9c49165e38673efac82d70c3aa385` (Verified Unchanged)
- **Qualified Alphas File SHA256:** `b182e5eeb6d5d9f72ec2a4d34e83447cbd577724bbbee990efd5ba7f2bc1aed8` (Verified Unchanged)
- **Pool Alphas Count:** `134`
- **Qualified Alphas Count:** `15`
- **Baseline Invariance:** Equal-Weight zero-cost performance strictly replicates authoritative benchmark.
- **Cost Deductions:** Margin delta is exactly 3.00 bps across all configurations, confirming exact turnover-proportional deduction.

---

## 3. Key Observations for Universe80

1. **Sharpe Ratio Impact:**
   - On the Qualified Alphas subset, Equal Weight achieved a gross Sharpe of 7.373, while MVO achieved 8.399.
   - On the Full Alpha Pool, Equal Weight achieved 2.428, while MVO achieved 5.399.
2. **Transaction Cost Resilience:**
   - Under institutional 6.0 bps round-trip transaction costs (3.0 bps per side), net Sharpe changes to -5.005 (Qual MVO) vs. -4.071 (Qual EW).
3. **Turnover & Stability:**
   - MVO hourly turnover was 1.3114 (Qual MVO) vs. 1.2558 (Qual EW).
   - Rebalance solver failures: Pool 0, Qual 0.
4. **Diversification & Concentration:**
   - Pool MVO average N_eff: 16.8 (out of 134 alphas), Max weight observed: 22.6%.
   - Qual MVO average N_eff: 5.5 (out of 15 alphas), Max weight observed: 25.0%.
