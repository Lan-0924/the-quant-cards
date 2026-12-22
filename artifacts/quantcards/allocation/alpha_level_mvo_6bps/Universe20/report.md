# QuantCard — Alpha-Level Mean–Variance Optimization (MVO) Report (Universe20)

**Universe:** `Universe20`  
**Evaluation Window:** `2026-04-01` to `2026-09-29` (Hourly bars)  
**Estimation Lookback:** `720 hours` (~30 days)  
**Rebalance Interval:** `168 hours` (weekly)  
**Max Weight Cap:** `25.0%`  
**Transaction Cost:** `0.0 bps` vs. `6.0 bps` (`3.0 bps` per side)  

---

## 1. Performance Summary Table

| Universe | Alpha Set | Method | Cost (bps) | Alpha Count | Net Sharpe | Net Return | CAGR | Max Drawdown | Annual Vol | Hourly Turnover | Daily Turnover | Cumulative Cost | Margin (bps) | Mean N_eff | Max Weight | Active Alphas | Fallback Count | Fallback Rate |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Universe20 | Alpha Pool | Equal Weight | 0.0 | 87 | 1.063 | 0.5013 | 1.2688 | 0.6276 | 0.9507 | 0.7908 | 18.98 | 0.0000 | 1.46 | 87.00 | 0.0115 | 87.00 | 0 | 0.0% |
| Universe20 | Alpha Pool | Equal Weight | 6.0 | 87 | -1.123 | -0.5295 | -0.7813 | 1.0431 | 0.9507 | 0.7908 | 18.98 | 1.0308 | -1.54 | 87.00 | 0.0115 | 87.00 | 0 | 0.0% |
| Universe20 | Alpha Pool | MVO | 0.0 | 87 | 1.451 | 0.4234 | 1.0375 | 0.4076 | 0.5882 | 0.9165 | 21.99 | 0.0000 | 1.06 | 10.56 | 0.2500 | 18.30 | 0 | 0.0% |
| Universe20 | Alpha Pool | MVO | 6.0 | 87 | -2.643 | -0.7712 | -0.9489 | 1.0275 | 0.5883 | 0.9165 | 21.99 | 1.1946 | -1.94 | 10.56 | 0.2500 | 18.30 | 0 | 0.0% |
| Universe20 | Qualified Alphas | Equal Weight | 0.0 | 15 | 1.624 | 0.4465 | 1.1048 | 0.2980 | 0.5543 | 1.0441 | 25.06 | 0.0000 | 0.98 | 15.00 | 0.0667 | 15.00 | 0 | 0.0% |
| Universe20 | Qualified Alphas | Equal Weight | 6.0 | 15 | -3.327 | -0.9145 | -0.9930 | 1.0166 | 0.5543 | 1.0441 | 25.06 | 1.3610 | -2.02 | 15.00 | 0.0667 | 15.00 | 0 | 0.0% |
| Universe20 | Qualified Alphas | MVO | 0.0 | 15 | 1.095 | 0.2495 | 0.5669 | 0.3158 | 0.4593 | 1.0346 | 24.83 | 0.0000 | 0.56 | 5.00 | 0.2500 | 6.40 | 0 | 0.0% |
| Universe20 | Qualified Alphas | MVO | 6.0 | 15 | -4.824 | -1.0991 | NaN | 1.1832 | 0.4593 | 1.0346 | 24.83 | 1.3486 | -2.44 | 5.00 | 0.2500 | 6.40 | 0 | 0.0% |

---

## 2. Invariant & Reproducibility Verification

- **Alpha Pool File SHA256:** `4c53de4759a3386796ee24eac9874b28e15beb1a7bfaa64ce430030aa9d431c8` (Verified Unchanged)
- **Qualified Alphas File SHA256:** `d9e124c5c7c7ba82d59364a24478b534f45e0e23297eed23bed51bc032e0f163` (Verified Unchanged)
- **Pool Alphas Count:** `87`
- **Qualified Alphas Count:** `15`
- **Baseline Invariance:** Equal-Weight zero-cost performance strictly replicates authoritative benchmark.
- **Cost Deductions:** Margin delta is exactly 3.00 bps across all configurations, confirming exact turnover-proportional deduction.

---

## 3. Key Observations for Universe20

1. **Sharpe Ratio Impact:**
   - On the Qualified Alphas subset, Equal Weight achieved a gross Sharpe of 1.624, while MVO achieved 1.095.
   - On the Full Alpha Pool, Equal Weight achieved 1.063, while MVO achieved 1.451.
2. **Transaction Cost Resilience:**
   - Under institutional 6.0 bps round-trip transaction costs (3.0 bps per side), net Sharpe changes to -4.824 (Qual MVO) vs. -3.327 (Qual EW).
3. **Turnover & Stability:**
   - MVO hourly turnover was 1.0346 (Qual MVO) vs. 1.0441 (Qual EW).
   - Rebalance solver failures: Pool 0, Qual 0.
4. **Diversification & Concentration:**
   - Pool MVO average N_eff: 10.6 (out of 87 alphas), Max weight observed: 25.0%.
   - Qual MVO average N_eff: 5.0 (out of 15 alphas), Max weight observed: 25.0%.
