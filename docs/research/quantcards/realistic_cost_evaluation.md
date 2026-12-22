# Step A: Execution-Realistic Cost Evaluation

**Date:** 2026-11-08
**Goal:** Find out whether the published portfolios still make money when the backtest charges what a live Binance USDT-M book actually pays: exchange fees, bid-ask spread, market impact and perpetual funding.
**Scope:** Evaluation only. No alpha, weight, optimiser or published result was changed. The existing flat-cost backtest is untouched, and the new model reproduces it exactly when switched to flat-fee mode.

---

## 1. Bottom line

**No published configuration is profitable under realistic taker execution.** All 16 configurations (4 universes × {Alpha Pool, Qualified} × {EW, MVO}) lose money once taker fees and an estimated spread are charged, even before market impact.

| Best configuration: **Universe50 · Alpha Pool · Equal Weight** (6-month test, 2026-04-01 → 2026-09-29) | Net return | Net Sharpe |
|---|---|---|
| Paper model (flat 6 bps round trip) | +72.1% | 1.98 |
| Binance taker fee only (5 bps/side = 10 bps round trip) | +6.7% | 0.18 |
| + estimated spread | −78.9% | −2.17 |
| + market impact at $1M (Y = 0.5) + funding | −481% | −13.2 |
| + market impact at $1M (Y = 1.0) + funding (**headline**) | −865% | −23.7 |
| *Optimistic bound: all maker fills at 2 bps/side, no spread, no impact, with funding* | *+85.8%* | *2.36* |

Returns are arithmetic sums of hourly returns on unit gross exposure, the same convention as the paper. Values below −100% mean the losses exceed starting capital in this non-compounding accounting. A real account would have been liquidated long before that.

**What this means:**
- The gross edge of the best book is about **5.2 bps per side** (10.4 bps round trip). Every other configuration has 0.6–3.0 bps per side.
- The book turns over about 75% of gross exposure **every hour**.
- Binance's VIP0 taker fee alone (5 bps/side) consumes the whole edge. The strategy can only survive if most fills are passive maker orders, and only in the U50 / U100 Alpha Pool books.
- The finding from §6 of the earlier assessment is confirmed and sharpened. **Turnover reduction (step B) is a prerequisite, not an optimisation.**

---

## 2. What was built

| File | Purpose |
|---|---|
| `quantcard/evaluation/costs.py` (new) | Realistic cost model: `CostModelConfig`, `realistic_backtest`, `funding_matrix`, and helpers for trailing volume, volatility and spread |
| `crypto_universe/binance_client.py` (modified) | New `BinanceClient.get_funding_rates()`, paginated `GET /fapi/v1/fundingRate` |
| `scripts/download_funding_rates.py` (new) | Downloads funding history for every symbol in the published portfolios into `data/raw/funding_rates_<start>_<end>.parquet` (cached; reruns skip symbols already downloaded) |
| `scripts/evaluate_realistic_costs.py` (new) | Rebuilds the 16 published portfolios, verifies they reproduce the paper, and re-costs them under 8 scenarios plus a capital sweep |
| `tests/test_costs.py` (new) | 12 unit tests |
| `experiments/realistic_costs/` (new output) | `realistic_cost_results.csv` (all results), `reproduction_check.json`, `weights/*_EW.parquet` (rebuilt equal-weight target weights, reusable in step B) |
| `data/raw/funding_rates_2026-03-01_2026-09-30.parquet` (new data, untracked) | 270,431 funding settlements for 231 symbols |

### 2.1 Cost model

Each cost is charged per asset, per bar, on the traded notional `|Δw_i| × capital`, where `w` is the held (post-lag) weight:

| Component | Formula | Inputs and assumptions |
|---|---|---|
| **Fee** | `turnover × fee_bps_per_side / 1e4` | Binance USDT-M VIP0: taker 5 bps, maker 2 bps per side. With `fee = cost_bps / 2` this equals the paper model. |
| **Spread** | `Σ_i |Δw_i| × half_spread_i` | Half-spread tiered by trailing 24h USD volume: ≥$1B → 0.25 bps; ≥$200M → 0.75; ≥$50M → 1.5; ≥$10M → 3.0; otherwise 6.0. *Assumed values; no historical order-book data exists in the repo.* |
| **Impact** | `Σ_i |Δw_i| × Y × σ_daily,i × sqrt(|Δw_i| × C / V_daily,i)` | Square-root law. `σ_daily` = trailing 168h std of hourly returns × √24. `V_daily` = trailing 24h quote volume. `Y = 1.0` (headline) or `0.5`. |
| **Funding** | `−Σ_i w_i × rate_i` at each settlement | Actual Binance settlement times (most contracts settle every 4h, some hourly). A positive rate means longs pay shorts. A settlement at time T is charged on the position held during bar `[T−1h, T)`. |

**No look-ahead:** volume and volatility are trailing windows shifted by one bar, so a trade at the open of bar *t* uses only bars ≤ *t−1*. A unit test checks this.

### 2.2 Scenarios (all at $1M capital unless stated)

| Scenario | Fee/side | Spread | Impact | Funding |
|---|---|---|---|---|
| `paper_6bps` | 3.0 | – | – | – |
| `taker_fee` | 5.0 | – | – | – |
| `taker_fee_spread` | 5.0 | ✓ | – | – |
| `taker_fee_spread_impact` | 5.0 | ✓ | Y=1 | – |
| `realistic_taker_low_impact` | 5.0 | ✓ | Y=0.5 | ✓ |
| **`realistic_taker`** (headline) | 5.0 | ✓ | Y=1 | ✓ |
| `maker_bound` (optimistic) | 2.0 | – | – | ✓ |
| `stress` | 5.0 | ×2 | Y=1.5 | ✓ |

`realistic_taker` is also run at $100k, $1M, $10M and $50M.

---

## 3. Validation

| Check | Result |
|---|---|
| **Reproduction:** all 16 portfolios rebuilt and backtested with the existing `backtest_portfolio` at 0 and 6 bps, compared with `experiments/alpha_level_mvo_6bps/consolidated_comparison_metrics.csv` | **32/32 match** (Sharpe within 1.5e-3, return within 1.5e-4). The script aborts on any mismatch. |
| Fee-only mode equals the flat backtest | Unit test: the net return series is identical to `backtest_portfolio` at 0, 3, 6 and 10 bps (atol 1e-15) |
| Components add up | `gross − fee − spread − impact + funding = net` on every bar |
| No look-ahead in liquidity inputs | Unit test: changing bar *t*'s volume does not change bar *t*'s estimate |
| Impact scaling | Unit test: 4× capital gives exactly 2× impact |
| Funding sign and timing | Unit test: a long position pays a positive rate; the 08:00 settlement lands on the 07:00 bar |
| Break-even fee | Unit test: re-running at the reported break-even fee gives a net return of 0 |
| Funding by hand | LABUSDT funding PnL recomputed from raw records: −0.1655, vs −0.1655 from the model |
| Funding data coverage | All 231 held symbols have funding records (0 symbols missing) |
| Full test suite | **921 passed** (909 existing + 12 new) |

---

## 4. Results

### 4.1 Net return by scenario ($1M capital)

| Config | paper 6bps | taker fee | + spread | + impact | realistic (Y=0.5) | **realistic** | maker bound | stress |
|---|---|---|---|---|---|---|---|---|
| U20 Pool EW | −0.53 | −1.22 | −1.83 | −11.71 | −7.06 | **−11.99** | −0.47 | −17.55 |
| U20 Pool MVO | −0.77 | −1.57 | −2.24 | −12.25 | −7.31 | **−12.32** | −0.44 | −18.00 |
| U20 Qual EW | −0.92 | −1.82 | −2.61 | −13.91 | −8.35 | **−14.00** | −0.55 | −20.44 |
| U20 Qual MVO | −1.10 | −2.00 | −2.76 | −13.12 | −7.97 | **−13.15** | −0.68 | −19.09 |
| **U50 Pool EW** | **+0.72** | **+0.07** | −0.79 | −8.46 | −4.81 | **−8.65** | **+0.86** | −13.33 |
| U50 Pool MVO | −0.29 | −1.31 | −2.62 | −14.75 | −8.76 | **−14.82** | +0.15 | −22.20 |
| U50 Qual EW | −0.25 | −1.35 | −2.77 | −16.13 | −9.53 | **−16.20** | +0.22 | −24.31 |
| U50 Qual MVO | −0.41 | −1.53 | −2.99 | −16.70 | −9.90 | **−16.76** | +0.11 | −25.07 |
| U80 Pool EW | −0.07 | −0.72 | −1.68 | −8.41 | −5.36 | **−8.73** | −0.05 | −13.05 |
| U80 Pool MVO | −0.56 | −1.50 | −2.88 | −12.52 | −7.78 | **−12.60** | −0.17 | −18.80 |
| U80 Qual EW | −0.58 | −1.67 | −3.35 | −15.94 | −9.72 | **−16.02** | −0.11 | −23.99 |
| U80 Qual MVO | −0.64 | −1.78 | −3.53 | −16.69 | −10.17 | **−16.75** | −0.13 | −25.08 |
| U100 Pool EW | −0.00 | −0.70 | −1.82 | −9.33 | −5.86 | **−9.62** | +0.06 | −14.49 |
| U100 Pool MVO | −0.40 | −1.46 | −3.21 | −14.96 | −9.17 | **−15.04** | +0.04 | −22.66 |
| U100 Qual EW | −0.74 | −1.94 | −3.94 | −18.36 | −11.16 | **−18.37** | −0.16 | −27.58 |
| U100 Qual MVO | −0.67 | −1.85 | −3.85 | −17.93 | −10.92 | **−17.96** | −0.10 | −27.00 |

(Values are fractions of capital: −0.53 = −53%. Full metrics, including Sharpe, drawdown and volatility, are in `experiments/realistic_costs/realistic_cost_results.csv`.)

### 4.2 Cost breakdown: `realistic_taker` at $1M (fractions of capital over 6 months)

| Config | Hourly turnover | Gross | Fee | Spread | Impact | Funding | **Net** |
|---|---|---|---|---|---|---|---|
| U20 Pool EW | 0.79 | +0.50 | 1.72 | 0.62 | 9.88 | −0.28 | **−11.99** |
| U50 Pool EW | 0.75 | +1.70 | 1.63 | 0.86 | 7.67 | −0.19 | **−8.65** |
| U50 Qual EW | 1.26 | +1.39 | 2.73 | 1.43 | 13.35 | −0.08 | **−16.20** |
| U80 Pool EW | 0.75 | +0.91 | 1.63 | 0.96 | 6.73 | −0.31 | **−8.73** |
| U100 Pool EW | 0.80 | +1.05 | 1.75 | 1.12 | 7.52 | −0.28 | **−9.62** |
| U100 Qual MVO | 1.36 | +1.10 | 2.95 | 2.01 | 14.08 | −0.03 | **−17.96** |

(All 16 rows are in the CSV.) Per unit traded, the model charges a volume-weighted average half-spread of **1.7–3.4 bps** and an average impact of about **7 bps at $100k, 21–29 bps at $1M and 65–90 bps at $10M**.

### 4.3 Break-even fee (bps per side; net return = 0)

| Config | Gross edge only | Gross + funding | Realistic (spread + impact + funding) |
|---|---|---|---|
| U20 Pool EW | 1.46 | 0.63 | < 0 |
| **U50 Pool EW** | **5.21** | **4.62** | < 0 |
| U50 Qual EW | 2.54 | 2.40 | < 0 |
| U80 Pool EW | 2.79 | 1.84 | < 0 |
| U100 Pool EW | 3.00 | 2.18 | < 0 |
| Others (MVO / Qual) | 0.56 – 2.44 | 0.49 – 2.29 | < 0 |

Reference: Binance taker fee is 5.0 bps/side and maker fee is 2.0 bps/side (VIP0). Under the realistic model, spread plus impact alone exceed gross PnL for every configuration, so no fee level, not even zero, breaks even.

### 4.4 Capital sweep: `realistic_taker` net return

| Config | $100k | $1M | $10M | $50M |
|---|---|---|---|---|
| U50 Pool EW | −3.40 | −8.65 | −25.2 | −55.2 |
| U80 Pool EW | −4.12 | −8.73 | −23.3 | −49.6 |
| U100 Pool EW | −4.48 | −9.62 | −25.9 | −55.3 |
| U20 Pool EW | −5.24 | −11.99 | −33.3 | −71.9 |

There is no capacity: the strategy loses money at every size tested, and losses grow with √capital.

---

## 5. Findings

1. **Fees alone erase the published edge.** The paper's 6 bps round-trip assumption is below what a VIP0 account pays as taker (10 bps). Only U50 Pool EW keeps a positive return at 10 bps, and it is marginal (Sharpe 0.18).
2. **Turnover is the root cause.** The books trade 0.75–1.37× gross exposure per hour. Over six months that adds up to 3,300–5,900 units of capital traded, so each 1 bp/side of cost removes 33–60% of capital.
3. **Equal-weight Alpha Pools are consistently the least bad.** They have the lowest turnover (0.75–0.80/h) and the highest gross edge per unit traded. MVO and the 15-alpha Qualified subsets trade 40–70% more for less edge, which matches the paper's conclusion that pool breadth matters.
4. **Funding is always a drag, from −1% to −31% over six months.** Nearly all of it comes from the short leg. The books are systematically short crowded, squeezed small caps whose funding goes deeply negative. LABUSDT alone costs U20 Pool EW −16.5%: funding hit the −2% cap and settled hourly in June–July while the book was short about 7.7% on average. This is a real, alpha-specific risk: the signals short exactly the coins in a short squeeze.
5. **Maker execution is the only regime with positive results.** It gives U50 Pool EW +86% (Sharpe 2.36), U50 Qual EW +22% and U100 Pool EW +6%. This is an upper bound: it assumes every order fills passively at mid with no adverse selection. That is not achievable for a book that must move 75% of exposure every hour.
6. **Universe20 has no usable edge.** Its gross edge is 0.6–1.5 bps per side, and it trades the most volatile small caps in its history (median daily σ of traded names is about 4%, 95th percentile 17%).

---

## 6. Limitations

| Assumption | Direction of bias | Comment |
|---|---|---|
| Spread tiers are assumed, not measured | Unknown; probably ±50% | Needs Binance order-book snapshots or paper-trading fills. The conclusion does not depend on it: taker fees alone already leave only one config barely positive. |
| Square-root impact applied to each hourly trade independently, Y = 1 | **Probably overstates impact for small orders.** Orders below top-of-book depth (likely below $5–10k for mid caps) pay roughly the half-spread, not √-law impact. Impact also decays between hours, and the books often reverse trades. | That is why Y = 0.5 and the $100k sweep are reported. Even with **zero** impact, all configs lose money under taker fees plus spread. |
| Hourly bar-open execution, no partial fills or latency | Optimistic | Same convention as the paper. |
| Funding charged on the position held during the bar before settlement | Neutral | Verified by hand for LABUSDT. |
| Arithmetic (non-compounding) returns with unit gross exposure and no leverage or margin model | Understates ruin | Matches the paper. Losses below −100% mean liquidation in practice. |
| One 6-month test window | – | Unchanged from the paper. Step C (walk-forward) addresses it. |
| VIP0 fee tier | Pessimistic for an active account | At $1M the book trades about $540M a month, which would qualify for a higher Binance VIP tier with lower fees (check the current fee schedule). This does not change the conclusion: in U50 Pool EW, gross edge minus spread minus funding leaves only about 2.0 bps/side, below any taker fee. In every other configuration, spread alone exceeds the gross edge. |

---

## 7. Implications for the next steps

1. **Step B (turnover reduction) is mandatory.** Turnover has to fall by roughly an order of magnitude, from about 0.75/h to below 0.1/h. Then a 10 bps round trip plus spread costs well under 1 bp of edge per hour. Concretely:
   - rebalance every 4–24h;
   - add a no-trade band on weight changes;
   - smooth signals (the existing `arw1_smoothing`);
   - use turnover-aware MVO with a hard turnover budget.
2. **Make the cost model the objective.** Evaluate B's variants with `realistic_backtest` (scenario `realistic_taker`, plus `maker_bound` as the upside), not the flat model. The rebuilt equal-weight weights in `experiments/realistic_costs/weights/` can be the starting point.
3. **Add a liquidity filter.** Exclude or cap names below roughly $50M daily volume, which drive most of the spread, impact and funding losses.
4. **Add a funding-aware short constraint.** Cap or exclude shorts in symbols whose trailing funding is deeply negative. That is the squeeze signature behind finding 4.
5. **Calibrate.** During paper trading (step D), log real spreads and fills, then replace the assumed spread tiers and `Y` with measured values.

---

## 8. How to reproduce

```powershell
python scripts/download_funding_rates.py            # ~1 min, writes data/raw/funding_rates_2026-03-01_2026-09-30.parquet
python scripts/evaluate_realistic_costs.py          # ~20 min, writes experiments/realistic_costs/
python -m pytest tests/test_costs.py                # cost-model unit tests
```

Options: `--universes Universe50 --capital 5e5 --capital-sweep 1e5 1e6`. Scenario parameters are defined in `scenarios()` in `scripts/evaluate_realistic_costs.py`, and model defaults in `CostModelConfig` in `quantcard/evaluation/costs.py`.

**Git:** the new files are untracked or modified in the working tree; nothing was committed. `experiments/realistic_costs/` is about 23 MB, mostly the rebuilt equal-weight weight panels.
