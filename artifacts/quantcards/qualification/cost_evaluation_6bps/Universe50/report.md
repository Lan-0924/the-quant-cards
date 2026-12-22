# Four-Portfolio Transaction-Cost Evaluation: Universe50

**Evaluation Timestamp:** `2026-10-12T13:45:15.804787+00:00`  
**Universe:** `Universe50` (`Universe50_2021-2026`)  
**Data Frequency:** `1h`  
**Test Period Range:** `2026-04-01` to `2026-09-29`  
**Execution Lag:** `1 bar` (trade at next bar open/close)  
**Cost Model:** Round-trip `6.0 bps` (`3.0 bps` per side; charged per one-way leg as `turnover * (cost_bps / 2e4)`)  
**Portfolio Construction:** Equal-weighted average of dollar-neutral, unit-gross alpha position vectors via `build_ensemble_weights()`  

---

## Authoritative Locked Inputs & Membership Invariance

- **Alpha Pool Source:** `alpha_pool\Universe50_pool\alpha_pool.json`  
  - Pool Size: **121** alphas  
  - File SHA256: `2b2e63164c794e423aa31c1b12ed002fd148e8540b1244f39ec08fe51a3bb8a6`  
  - Alpha IDs Hash: `915c54b6864c07cf56b37c05645bc364aba4d89722cd1b5613d62d1ced2f7974`  
- **Qualified Alphas Source:** `alpha_pool\Universe50_pool\qualified_alphas.csv`  
  - Qualified Size: **15** alphas  
  - File SHA256: `006819dce5893d0c6d5eed474144d54d4c348bf96f07b1d523261fd5fd7e5701`  
  - Qualified IDs Hash: `4861887074da5d3176f7264654935e3fe094915466ab7ec54e08e9ec899796e2`  
- **Qualification Invariance:** Downstream qualification was **NOT rerun**. Locked qualified alphas were loaded directly from authoritative artifacts without re-filtering or re-qualification.

---

## Four-Portfolio Comparative Evaluation Table

| Universe | Portfolio | Alpha Count | Cost (bps) | Net Sharpe | Net Return | CAGR | Max Drawdown | Turnover | Margin |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Universe50 | Alpha Pool | 121 | 0.0 | 4.674 | 1.7015 | 6.4160 | 0.2656 | 0.7522 | 5.21 |
| Universe50 | Qualified Alphas | 15 | 0.0 | 8.345 | 1.3873 | 4.7795 | 0.1389 | 1.2582 | 2.54 |
| Universe50 | Alpha Pool | 121 | 6.0 | 1.980 | 0.7210 | 1.9878 | 0.3174 | 0.7522 | 2.21 |
| Universe50 | Qualified Alphas | 15 | 6.0 | -1.520 | -0.2528 | -0.4444 | 0.3324 | 1.2582 | -0.46 |

---

## Verification & Audit Invariants

1. **Alpha Membership Invariance:** Both the 0.0 bps and 6.0 bps evaluations for Alpha Pool used the exact same 121 alphas. Both evaluations for Qualified Alphas used the exact same 15 alphas.
2. **Gross Return & Turnover Invariance:**
   - Alpha Pool Gross Turnover: `0.7522` (0.0 bps) == `0.7522` (6.0 bps) [PASS]
   - Qualified Alphas Gross Turnover: `1.2582` (0.0 bps) == `1.2582` (6.0 bps) [PASS]
3. **Margin Consistency:**
   - Alpha Pool Margin Delta: `3.00 bps` (Expected: `3.00 bps`) [PASS]
   - Qualified Alphas Margin Delta: `3.00 bps` (Expected: `3.00 bps`) [PASS]
4. **Baseline Regression:** Zero-cost portfolio metrics match historical baseline values.

---

## Visualization

![Four-Portfolio Equity and Drawdown Curve](cost_comparison_equity.png)
