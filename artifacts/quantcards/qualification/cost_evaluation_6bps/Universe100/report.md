# Four-Portfolio Transaction-Cost Evaluation: Universe100

**Evaluation Timestamp:** `2026-10-12T13:47:09.057664+00:00`  
**Universe:** `Universe100` (`Universe100_2021-2026`)  
**Data Frequency:** `1h`  
**Test Period Range:** `2026-04-01` to `2026-09-29`  
**Execution Lag:** `1 bar` (trade at next bar open/close)  
**Cost Model:** Round-trip `6.0 bps` (`3.0 bps` per side; charged per one-way leg as `turnover * (cost_bps / 2e4)`)  
**Portfolio Construction:** Equal-weighted average of dollar-neutral, unit-gross alpha position vectors via `build_ensemble_weights()`  

---

## Authoritative Locked Inputs & Membership Invariance

- **Alpha Pool Source:** `alpha_pool\Universe100_pool\alpha_pool.json`  
  - Pool Size: **137** alphas  
  - File SHA256: `471369a3928053805fb8678e2735f0abbdcce9dea6bc328966147aa2f6471a9c`  
  - Alpha IDs Hash: `afbcf079cd61d2b1c4cd8d37051d6346eab91eadfca8a8594388d1bd62b18a9e`  
- **Qualified Alphas Source:** `alpha_pool\Universe100_pool\qualified_alphas.csv`  
  - Qualified Size: **15** alphas  
  - File SHA256: `f7f5c82a84dd60bd325be7b5a6727aa35661ab02149d4e624aed72fb5f78d7d4`  
  - Qualified IDs Hash: `912fc12935f075b20e5b2ed04e98c557ed8b9123bc4d894b45ba36210e9d471f`  
- **Qualification Invariance:** Downstream qualification was **NOT rerun**. Locked qualified alphas were loaded directly from authoritative artifacts without re-filtering or re-qualification.

---

## Four-Portfolio Comparative Evaluation Table

| Universe | Portfolio | Alpha Count | Cost (bps) | Net Sharpe | Net Return | CAGR | Max Drawdown | Turnover | Margin |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Universe100 | Alpha Pool | 137 | 0.0 | 2.841 | 1.0465 | 3.2367 | 0.3299 | 0.8034 | 3.00 |
| Universe100 | Qualified Alphas | 15 | 0.0 | 8.653 | 1.0422 | 3.2188 | 0.0942 | 1.3706 | 1.75 |
| Universe100 | Alpha Pool | 137 | 6.0 | -0.002 | -0.0007 | -0.0014 | 0.5360 | 0.8034 | -0.00 |
| Universe100 | Qualified Alphas | 15 | 6.0 | -6.180 | -0.7444 | -0.9361 | 0.7520 | 1.3706 | -1.25 |

---

## Verification & Audit Invariants

1. **Alpha Membership Invariance:** Both the 0.0 bps and 6.0 bps evaluations for Alpha Pool used the exact same 137 alphas. Both evaluations for Qualified Alphas used the exact same 15 alphas.
2. **Gross Return & Turnover Invariance:**
   - Alpha Pool Gross Turnover: `0.8034` (0.0 bps) == `0.8034` (6.0 bps) [PASS]
   - Qualified Alphas Gross Turnover: `1.3706` (0.0 bps) == `1.3706` (6.0 bps) [PASS]
3. **Margin Consistency:**
   - Alpha Pool Margin Delta: `3.00 bps` (Expected: `3.00 bps`) [PASS]
   - Qualified Alphas Margin Delta: `3.00 bps` (Expected: `3.00 bps`) [PASS]
4. **Baseline Regression:** Zero-cost portfolio metrics match historical baseline values.

---

## Visualization

![Four-Portfolio Equity and Drawdown Curve](cost_comparison_equity.png)
