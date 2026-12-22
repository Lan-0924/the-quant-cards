# Phase 1 Entry-Price Audit Report
**Script:** `reports/scratch/phase1_entry_price.py`  
**Date:** 2026-10-20  
**JSON:** `reports/phase1_entry_price.json`  
**Status:** COMPLETE — layers documented; defect identified; manuscript uses single-lag (correct)

---

## Q1: What is entry_price in the trade parquet?

**Result: entry_price = close[break_time] for all 76 accepted trades (76/76 exact match, relative diff = 0.00e+00).**

The trade ticket records `entry_price` as the close price of the breakout confirmation bar
(`break_time`). The `entry_time` column = `break_time + 1h` in all cases (lag always exactly 1 hour).

Sample rows:
| Symbol | break_time | entry_time | lag | entry_price | close[break_time] | match |
|---|---|---|---|---|---|---|
| SIRENUSDT | …23:00 | …00:00 | 1h | 0.51596 | 0.51596 | True |
| SIRENUSDT | …09:00 | …10:00 | 1h | 0.59157 | 0.59157 | True |
| TAOUSDT | …10:00 | …11:00 | 1h | 263.82000 | 263.82000 | True |
| DOGEUSDT | …17:00 | …18:00 | 1h | 0.09299 | 0.09299 | True |

---

## Q2: Portfolio Engine Comparison

### Model A — Double-lag (`evaluation_utils.py`)
```
raw_w.loc[entry_time:exit_time, sym] = dir_val
held = target_w.shift(1)
```
→ Weights set starting at `entry_time = break_time + 1h`.  
→ `shift(1)` adds one more bar: position held starting at `entry_time + 1h = break_time + 2h`.  
→ The bar `break_time → break_time+1h` (i.e., the bar FOLLOWING the breakout, which is `entry_time`) is **missed** entirely.

### Model B — Single-lag (`generate_all_final_charts.py`)
```
raw_w.loc[break_time:exit_time, sym] = dir_val
held = target_w.shift(1)
```
→ Weights set starting at `break_time`.  
→ `shift(1)` means position held starting at `break_time + 1h = entry_time`.  
→ First return accrual at bar `break_time + 1h` = entry_time open.  
→ This is **consistent with entry_price = close[break_time]**: trade enters at next bar open after close.

### Consistency verdict
**Model B (single-lag) is the consistent model.** `entry_price = close[break_time]` → fill at open of `break_time+1h` bar = `entry_time` = first bar held in Model B. Model A adds a spurious second lag.

---

## Q3: Quantified Impact of Extra Lag Bar

Across 76 accepted trades, the **extra lag bar** (from `entry_time` to `entry_time+1h`) had:
- **Mean directional move: −20.54 bps** (adverse for accepted trades)
- **Cumulative sum: −15.61%** across all 76 accepted trades

This means the double-lag model (Model A) bypassed an average adverse pullback of 20.54 bps per trade, inflating:
- **Portfolio return: +22.48%** (Model A) vs **+6.88%** (Model B)
- **Sharpe: 1.174** (Model A) vs **0.523** (Model B)
- **Baseline also affected:** +0.38% Sharpe 0.272 (A) vs −12.93% Sharpe −0.254 (B)

---

## Finding: Consistent Entry Rule

| Metric | Trade ticket | Model A (double-lag) | Model B (single-lag) |
|---|---|---|---|
| Reference price | close[break_time] | — | close[break_time] (via break_time anchor) |
| Effective entry bar | break_time+1h | break_time+2h | break_time+1h |
| First return bar | — | break_time+2h | break_time+1h |
| Trade/portfolio consistent? | — | **NO** | **YES** |
| Portfolio return accepted | — | **+22.48%** | **+6.88%** |

**The single-lag model (Model B) is internally consistent with the trade-ticket entry_price.**  
The manuscript correctly identifies +22.48% as from an "earlier double-lag implementation"
and uses +6.88% (Model B) as the reference result. The current `evaluation_utils.py` still
implements Model A (double-lag). The "corrected" single-lag engine lives in
`research_finalization/scripts/generate_all_final_charts.py`.

---

## Implication for Pipeline Code (AUDIT NOTE — do not modify without approval)

The `evaluation_utils.py::compute_portfolio_backtest()` function implements Model A.
Changing it to Model B would shift every downstream result that uses this function.
Since the manuscript already uses Model B numbers (from `generate_all_final_charts.py`),
the fix needed is to align `evaluation_utils.py` — but this requires author approval per P7.

---

## CHECKPOINT A Item

**Proposed minimal fix:** Change `evaluation_utils.py::compute_portfolio_backtest()` to
use `break_time` instead of `entry_time` as the weight anchor, matching Model B semantics.

**Dependent reruns:** All code that calls `compute_portfolio_backtest()`:
- `run_holdout_evaluation.py` (outputs `holdout_evaluation.json` — currently showing +22.48%)
- `stat_analysis.py` (bootstrap CIs)
- Multi-seed evaluation scripts (if they exist separately)
- Any cost sweep scripts using the function

Since the manuscript already presents single-lag numbers (+6.88%), fixing the code would
make the code match the paper (not change the paper's numbers). The conclusion direction
does not change. However, per P7 this requires author approval before code modification.
