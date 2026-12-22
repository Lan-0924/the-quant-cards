# QuantCard — Alpha-Level Mean–Variance Optimization (MVO) Report (Universe100)

**Universe:** `Universe100`  
**Evaluation Window:** `2026-04-01` to `2026-09-29` (Hourly bars)  
**Estimation Lookback:** `720 hours` (~30 days)  
**Rebalance Interval:** `168 hours` (weekly)  
**Max Weight Cap:** `25.0%`  
**Transaction Cost:** `0.0 bps` vs. `3.0 bps`  

---

## 1. Performance Summary Table

| Universe | Alpha Set | Method | Cost (bps) | Alpha Count | Net Sharpe | Net Return | CAGR | Max Drawdown | Annual Vol | Hourly Turnover | Daily Turnover | Cumulative Cost | Margin (bps) | Mean N_eff | Max Weight | Active Alphas | Fallback Count | Fallback Rate |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Universe100 | Alpha Pool | Equal Weight | 0.0 | 137 | 2.841 | 1.0465 | 3.2367 | 0.3299 | 0.7425 | 0.8034 | 19.28 | 0.0000 | 3.00 | 137.00 | 0.0073 | 137.00 | 0 | 0.0% |
| Universe100 | Alpha Pool | Equal Weight | 3.0 | 137 | 1.420 | 0.5229 | 1.3350 | 0.3678 | 0.7425 | 0.8034 | 19.28 | 0.5236 | 1.50 | 137.00 | 0.0073 | 137.00 | 0 | 0.0% |
| Universe100 | Alpha Pool | MVO | 0.0 | 137 | 7.420 | 1.1857 | 3.8376 | 0.1130 | 0.3222 | 1.2192 | 29.26 | 0.0000 | 2.24 | 16.83 | 0.2500 | 28.60 | 0 | 0.0% |
| Universe100 | Alpha Pool | MVO | 3.0 | 137 | 2.447 | 0.3911 | 0.9454 | 0.1354 | 0.3222 | 1.2192 | 29.26 | 0.7946 | 0.74 | 16.83 | 0.2500 | 28.60 | 0 | 0.0% |
| Universe100 | Qualified Alphas | Equal Weight | 0.0 | 15 | 8.653 | 1.0422 | 3.2188 | 0.0942 | 0.2428 | 1.3706 | 32.90 | 0.0000 | 1.75 | 15.00 | 0.0667 | 15.00 | 0 | 0.0% |
| Universe100 | Qualified Alphas | Equal Weight | 3.0 | 15 | 1.236 | 0.1489 | 0.3229 | 0.1342 | 0.2428 | 1.3706 | 32.90 | 0.8933 | 0.25 | 15.00 | 0.0667 | 15.00 | 0 | 0.0% |
| Universe100 | Qualified Alphas | MVO | 0.0 | 15 | 10.378 | 1.1033 | 3.4770 | 0.0880 | 0.2143 | 1.3584 | 32.60 | 0.0000 | 1.87 | 5.22 | 0.2500 | 7.00 | 0 | 0.0% |
| Universe100 | Qualified Alphas | MVO | 3.0 | 15 | 2.050 | 0.2180 | 0.4881 | 0.1352 | 0.2144 | 1.3584 | 32.60 | 0.8853 | 0.37 | 5.22 | 0.2500 | 7.00 | 0 | 0.0% |

---

## 2. Invariant & Reproducibility Verification

- **Alpha Pool File SHA256:** `471369a3928053805fb8678e2735f0abbdcce9dea6bc328966147aa2f6471a9c` (Verified Unchanged)
- **Qualified Alphas File SHA256:** `f7f5c82a84dd60bd325be7b5a6727aa35661ab02149d4e624aed72fb5f78d7d4` (Verified Unchanged)
- **Pool Alphas Count:** `137`
- **Qualified Alphas Count:** `15`
- **Baseline Invariance:** Equal-Weight zero-cost performance strictly replicates authoritative benchmark.
- **Cost Deductions:** Margin delta is exactly 1.50 bps across all configurations, confirming exact turnover-proportional deduction.

---

## 3. Key Observations for Universe100

1. **Sharpe Ratio Impact:**
   - On the Qualified Alphas subset, Equal Weight achieved a gross Sharpe of 8.653, while MVO achieved 10.378.
   - On the Full Alpha Pool, Equal Weight achieved 2.841, while MVO achieved 7.420.
2. **Transaction Cost Resilience:**
   - Under institutional 3.0 bps round-trip transaction costs, net Sharpe changes to 2.050 (Qual MVO) vs. 1.236 (Qual EW).
3. **Turnover & Stability:**
   - MVO hourly turnover was 1.3584 (Qual MVO) vs. 1.3706 (Qual EW).
   - Rebalance solver failures: Pool 0, Qual 0.
4. **Diversification & Concentration:**
   - Pool MVO average N_eff: 16.8 (out of 137 alphas), Max weight observed: 25.0%.
   - Qual MVO average N_eff: 5.2 (out of 15 alphas), Max weight observed: 25.0%.
