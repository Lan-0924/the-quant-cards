# Four-Portfolio Transaction-Cost Evaluation: Universe20

**Evaluation Timestamp:** `2026-10-12T13:44:54.666989+00:00`  
**Universe:** `Universe20` (`Universe20_2021-2026`)  
**Data Frequency:** `1h`  
**Test Period Range:** `2026-04-01` to `2026-09-29`  
**Execution Lag:** `1 bar` (trade at next bar open/close)  
**Cost Model:** Round-trip `6.0 bps` (`3.0 bps` per side; charged per one-way leg as `turnover * (cost_bps / 2e4)`)  
**Portfolio Construction:** Equal-weighted average of dollar-neutral, unit-gross alpha position vectors via `build_ensemble_weights()`  

---

## Authoritative Locked Inputs & Membership Invariance

- **Alpha Pool Source:** `alpha_pool\Universe20_pool\alpha_pool.json`  
  - Pool Size: **87** alphas  
  - File SHA256: `4c53de4759a3386796ee24eac9874b28e15beb1a7bfaa64ce430030aa9d431c8`  
  - Alpha IDs Hash: `7a8e440138ef33576c0dd44684ce124a47d042ce10e88ea9887de5d5749ec3be`  
- **Qualified Alphas Source:** `alpha_pool\Universe20_pool\qualified_alphas.csv`  
  - Qualified Size: **15** alphas  
  - File SHA256: `d9e124c5c7c7ba82d59364a24478b534f45e0e23297eed23bed51bc032e0f163`  
  - Qualified IDs Hash: `eaac7f41c57e1ca3fb05e225fcba5c0fe9fd93c65c722e72ea7909340b51e373`  
- **Qualification Invariance:** Downstream qualification was **NOT rerun**. Locked qualified alphas were loaded directly from authoritative artifacts without re-filtering or re-qualification.

---

## Four-Portfolio Comparative Evaluation Table

| Universe | Portfolio | Alpha Count | Cost (bps) | Net Sharpe | Net Return | CAGR | Max Drawdown | Turnover | Margin |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Universe20 | Alpha Pool | 87 | 0.0 | 1.063 | 0.5013 | 1.2688 | 0.6276 | 0.7908 | 1.46 |
| Universe20 | Qualified Alphas | 15 | 0.0 | 1.624 | 0.4465 | 1.1048 | 0.2980 | 1.0441 | 0.98 |
| Universe20 | Alpha Pool | 87 | 6.0 | -1.123 | -0.5295 | -0.7813 | 1.0431 | 0.7908 | -1.54 |
| Universe20 | Qualified Alphas | 15 | 6.0 | -3.327 | -0.9145 | -0.9930 | 1.0166 | 1.0441 | -2.02 |

---

## Verification & Audit Invariants

1. **Alpha Membership Invariance:** Both the 0.0 bps and 6.0 bps evaluations for Alpha Pool used the exact same 87 alphas. Both evaluations for Qualified Alphas used the exact same 15 alphas.
2. **Gross Return & Turnover Invariance:**
   - Alpha Pool Gross Turnover: `0.7908` (0.0 bps) == `0.7908` (6.0 bps) [PASS]
   - Qualified Alphas Gross Turnover: `1.0441` (0.0 bps) == `1.0441` (6.0 bps) [PASS]
3. **Margin Consistency:**
   - Alpha Pool Margin Delta: `3.00 bps` (Expected: `3.00 bps`) [PASS]
   - Qualified Alphas Margin Delta: `3.00 bps` (Expected: `3.00 bps`) [PASS]
4. **Baseline Regression:** Zero-cost portfolio metrics match historical baseline values.

---

## Visualization

![Four-Portfolio Equity and Drawdown Curve](cost_comparison_equity.png)
