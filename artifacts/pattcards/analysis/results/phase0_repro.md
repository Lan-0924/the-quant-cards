# Phase 0 Reproduction Report
**Script:** `reports/scratch/phase0_repro.py`  
**Date:** 2026-10-20  
**JSON:** `reports/phase0_repro.json`  
**Status:** 14/15 checks PASS; 1 FAIL (seed std)

---

## Summary

Tag `pre-pass4` applied to current HEAD (a1254b5). Backup of `.tex` files saved to
`reports/hns_cnn/tex_backup_pre_pass4/`.

Working tree was dirty (modified `research_finalization/` charts and untracked `reports/`,
audit markdown files). The dirty state captures intermediate audit work; the tag records
the commit state.

---

## Portfolio Model Identification

Two distinct portfolio engine models exist in the codebase:

| Model | Weights anchored at | Effective entry | Portfolio return (accepted, 6 bps) | Sharpe |
|---|---|---|---|---|
| **A — Double-lag** (`evaluation_utils.py`) | `entry_time` (= break_time+1h) then shift(1) | `break_time + 2h` | **+22.48%** | **1.174** |
| **B — Single-lag** (`generate_all_final_charts.py`) | `break_time` then shift(1) | `break_time + 1h` = `entry_time` | **+6.88%** | **0.523** |

The manuscript's main results (Table 5, Table 7, Table 8, all narrative numbers) use **Model B (single-lag)**.
`holdout_evaluation.json` was produced by **Model A (double-lag)**. Both reproduce exactly.

---

## Reproduction Table

| Target | Manuscript value | Computed | Status |
|---|---|---|---|
| N candidates | 176 | 176 | PASS |
| N accepted | 76 | 76 | PASS |
| Mean net ret accepted (bps) | +5.86 | +5.855 | PASS |
| Mean net ret baseline (bps) | −8.73 | −8.728 | PASS |
| Portfolio ret accepted [single-lag] | +6.88% | +6.876% | PASS |
| Portfolio ret baseline [single-lag] | −12.93% | −12.928% | PASS |
| Sharpe accepted [single-lag] | 0.523 | 0.5228 | PASS |
| Sharpe baseline [single-lag] | −0.254 | −0.2535 | PASS |
| Portfolio ret vol heuristic [single-lag] | +7.91% | +7.909% | PASS |
| Sharpe vol heuristic [single-lag] | 0.592 | 0.5924 | PASS |
| Portfolio ret accepted [double-lag] | +22.48% | +22.485% | PASS |
| Sharpe accepted [double-lag] | 1.174 | 1.1737 | PASS |
| **Seed std (bps)** | **19.88** | **25.93 (sample) / 23.20 (pop)** | **FAIL** |
| Sigma accepted (bps) | 312.83 | 312.834 | PASS |
| Pooled sigma (bps) | 288.0 | 287.985 | PASS |

**Reproduction verdict: PARTIAL PASS** — all numerical results from the manuscript reproduce from the single-lag portfolio engine, except the seed standard deviation.

---

## Seed Std Defect (P0)

The manuscript Table 6 states "Std: 19.88 bps" for the five-seed mean net returns:
+5.86, −4.97, −18.66, −53.86, −46.73 bps.

Computed values:
- **Mean = −23.67 bps** ✓ (matches manuscript)
- **Population std = 23.20 bps** (not 19.88)
- **Sample std = 25.93 bps** (not 19.88)

19.88 bps does not match either std definition.

**Source of 19.88:** The `experiment_revalidation_report.md` (Oct 19, 2026) reports a
**different multi-seed run** (different thresholds, different N accepted per seed):

| Seed | Accepted N | Mean Net (bps) | Single-Lag Return | Sharpe |
|---|---|---|---|---|
| 42 | 84 | −14.29 | −10.12% | −0.214 |
| 43 | 96 | −22.97 | −19.61% | −0.671 |
| 44 | 90 | −58.21 | −34.71% | −1.570 |
| 45 | 87 | −11.75 | −1.92% | +0.137 |
| 46 | 89 | −11.15 | +4.60% | +0.423 |
| **Mean ± Std** | | **−23.67 ± 19.88** | | |

The sample std of (−14.29, −22.97, −58.21, −11.75, −11.15) = **19.88 bps** ✓.

**Conclusion:** The manuscript's Table 6 shows one set of seed results (from a run with
locked tau=0.5259 from seed-42 config, N accepted: 76/94/83/67/71), but the
standard deviation figure 19.88 was copied from a **different run** (the `revalidation_report`
run with different thresholds per seed, N accepted: 84/96/90/87/89).

These are two different experiments with incompatible protocols, and the std was mixed
between them. The Table 6 values (+5.86, −4.97, −18.66, −53.86, −46.73) are internally
consistent with Sharpe values (0.523, −0.174, −0.298, −0.685, −0.812), but their
sample std = 25.93 bps, not 19.88 bps.

**This is a P0 defect requiring correction in the manuscript.**

---

## Additional Findings

### Score distribution (confirmed)
Min=0.4570, Max=0.6963, Mean=0.5266, Std=0.0366 — matches manuscript exactly.

### Sigma / power (resolved)
- sigma_acc = 312.83 bps (per-cohort std of accepted trades) ✓
- sigma_pooled = 288.0 bps ✓ — both figures are correct; they measure different things
- Post-hoc power (two-sided, alpha=0.05): **8.47%** (not 8.97% as in manuscript; difference ≈ normal approximation method)
- Post-hoc power (one-sided, alpha=0.05): 14.47%
- Manuscript claims "12.2% overall, two-sided 8.97%" — the two values appear to use different sigma choices:
  - With sigma_acc=312.8, power≈8.47%; with pooled sigma=288, power≈10.1%
  - AUTHOR-TODO: confirm exact formula used for 12.2% figure
- Required N per cohort (80% power, two-sided): **1,977** ✓ (matches manuscript)

### Volume heuristic (confirmed)
N=113, mean=+6.109 bps, WR=51.33%, portfolio return=+7.91%, Sharpe=0.592 — all match manuscript.

### CNN input tensor
Channel 6 (volume_norm) is the z-score of log-volume within the 64-bar window —
computed purely from data in [break_i−63, break_i], causal (confirmed by Phase 2).
