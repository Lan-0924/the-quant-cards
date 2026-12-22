# Four-Portfolio Transaction-Cost Evaluation: Universe80

**Evaluation Timestamp:** `2026-10-12T13:46:06.175025+00:00`  
**Universe:** `Universe80` (`Universe80_2021-2026`)  
**Data Frequency:** `1h`  
**Test Period Range:** `2026-04-01` to `2026-09-29`  
**Execution Lag:** `1 bar` (trade at next bar open/close)  
**Cost Model:** Round-trip `6.0 bps` (`3.0 bps` per side; charged per one-way leg as `turnover * (cost_bps / 2e4)`)  
**Portfolio Construction:** Equal-weighted average of dollar-neutral, unit-gross alpha position vectors via `build_ensemble_weights()`  

---

## Authoritative Locked Inputs & Membership Invariance

- **Alpha Pool Source:** `alpha_pool\Universe80_pool\alpha_pool.json`  
  - Pool Size: **134** alphas  
  - File SHA256: `f4cc87a3c726df98f13a5c36d2634fac60f9c49165e38673efac82d70c3aa385`  
  - Alpha IDs Hash: `906a2589fcbd5ce86e816352d7062193ef90fda13e3fdd811923bd89d2147265`  
- **Qualified Alphas Source:** `alpha_pool\Universe80_pool\qualified_alphas.csv`  
  - Qualified Size: **15** alphas  
  - File SHA256: `b182e5eeb6d5d9f72ec2a4d34e83447cbd577724bbbee990efd5ba7f2bc1aed8`  
  - Qualified IDs Hash: `1dd1e14fee543d8ee9ba4794f34393c0568d0aa1e601dd5cc8668af8b1e872bb`  
- **Qualification Invariance:** Downstream qualification was **NOT rerun**. Locked qualified alphas were loaded directly from authoritative artifacts without re-filtering or re-qualification.

---

## Four-Portfolio Comparative Evaluation Table

| Universe | Portfolio | Alpha Count | Cost (bps) | Net Sharpe | Net Return | CAGR | Max Drawdown | Turnover | Margin |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Universe80 | Alpha Pool | 134 | 0.0 | 2.428 | 0.9130 | 2.6979 | 0.4469 | 0.7522 | 2.79 |
| Universe80 | Qualified Alphas | 15 | 0.0 | 7.373 | 1.0546 | 3.2705 | 0.1155 | 1.2558 | 1.93 |
| Universe80 | Alpha Pool | 134 | 6.0 | -0.180 | -0.0676 | -0.1316 | 0.8347 | 0.7522 | -0.21 |
| Universe80 | Qualified Alphas | 15 | 6.0 | -4.071 | -0.5823 | -0.8280 | 0.5948 | 1.2558 | -1.07 |

---

## Verification & Audit Invariants

1. **Alpha Membership Invariance:** Both the 0.0 bps and 6.0 bps evaluations for Alpha Pool used the exact same 134 alphas. Both evaluations for Qualified Alphas used the exact same 15 alphas.
2. **Gross Return & Turnover Invariance:**
   - Alpha Pool Gross Turnover: `0.7522` (0.0 bps) == `0.7522` (6.0 bps) [PASS]
   - Qualified Alphas Gross Turnover: `1.2558` (0.0 bps) == `1.2558` (6.0 bps) [PASS]
3. **Margin Consistency:**
   - Alpha Pool Margin Delta: `3.00 bps` (Expected: `3.00 bps`) [PASS]
   - Qualified Alphas Margin Delta: `3.00 bps` (Expected: `3.00 bps`) [PASS]
4. **Baseline Regression:** Zero-cost portfolio metrics match historical baseline values.

---

## Visualization

![Four-Portfolio Equity and Drawdown Curve](cost_comparison_equity.png)
