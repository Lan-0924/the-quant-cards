# QuantCard — Alpha-Level Mean–Variance Optimization (MVO) Report (Universe20)

**Universe:** `Universe20`  
**Evaluation Window:** `2026-04-01` to `2026-09-29` (Hourly bars)  
**Estimation Lookback:** `720 hours` (~30 days)  
**Rebalance Interval:** `168 hours` (weekly)  
**Max Weight Cap:** `25.0%`  
**Transaction Cost:** `0.0 bps` vs. `3.0 bps`  

---

## 1. Performance Summary Table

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

---

## 2. Invariant & Reproducibility Verification

- **Alpha Pool File SHA256:** `4c53de4759a3386796ee24eac9874b28e15beb1a7bfaa64ce430030aa9d431c8` (Verified Unchanged)
- **Qualified Alphas File SHA256:** `d9e124c5c7c7ba82d59364a24478b534f45e0e23297eed23bed51bc032e0f163` (Verified Unchanged)
- **Pool Alphas Count:** `87`
- **Qualified Alphas Count:** `15`
- **Baseline Invariance:** Equal-Weight zero-cost performance strictly replicates authoritative benchmark.
- **Cost Deductions:** Margin delta is exactly 1.50 bps across all configurations, confirming exact turnover-proportional deduction.

---

## 3. Key Observations for Universe20

1. **Sharpe Ratio Impact:**
   - On the Qualified Alphas subset, Equal Weight achieved a gross Sharpe of 1.624, while MVO achieved 1.095.
   - On the Full Alpha Pool, Equal Weight achieved 1.063, while MVO achieved 1.451.
2. **Transaction Cost Resilience:**
   - Under institutional 3.0 bps round-trip transaction costs, net Sharpe changes to -1.865 (Qual MVO) vs. -0.851 (Qual EW).
3. **Turnover & Stability:**
   - MVO hourly turnover was 1.0346 (Qual MVO) vs. 1.0441 (Qual EW).
   - Rebalance solver failures: Pool 0, Qual 0.
4. **Diversification & Concentration:**
   - Pool MVO average N_eff: 10.6 (out of 87 alphas), Max weight observed: 25.0%.
   - Qual MVO average N_eff: 5.0 (out of 15 alphas), Max weight observed: 25.0%.
