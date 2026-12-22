# Holdout Partition Access Ledger

**Quarantined Final Holdout:** `2026-04-01 00:00:00 UTC` to `2026-09-29 23:59:59 UTC` ($N = 176$ candidates)  
**Governance:** Non-negotiable research integrity rule (P2 & P8). Every computation touching the holdout must be logged with timestamp, script, purpose, output, and classification (`correctness check` vs `performance evaluation`).

---

## 1. Pre-Pass 4 Historical Holdout Accesses (Prior Audit Record)

| Date (UTC) | Script / Module | Purpose | Classification | Key Findings / Outputs |
| :--- | :--- | :--- | :--- | :--- |
| **2026-10-17** | `branch_a_v2/src/run_holdout_evaluation.py` | Locked seed 42 model evaluation | Performance evaluation | 176 candidates, 76 accepted (+5.86 bps net), 100 rejected (-19.81 bps net). Double-lag portfolio reported +22.48% (Sharpe 1.174). |
| **2026-10-18** | `branch_a_v2/scratch/stat_analysis.py` | Post-hoc statistical tests | Correctness check | Welch $t$-test $p = 0.5673$, bootstrap CI $[-64.05, +75.11]$ bps, MDE $\approx 122.8$ bps. |
| **2026-10-18** | `branch_a_v2/reports/07_TRANSACTION_COST_SENSITIVITY.md` | Cost sensitivity sweep (6, 8, 10, 12 bps) | Performance evaluation | Trade breakeven at 11.86 bps. Double-lag portfolio breakeven at 33.86 bps. |
| **2026-10-18** | `research_finalization/scripts/audit_calculations.py` | Compounding & timing reconciliation | Correctness check | Detected double-lag mechanism bypassing -15.61% adverse entry-bar pullback. |
| **2026-10-18** | `research_finalization/scripts/generate_all_final_charts.py` | Single-lag portfolio evaluation | Performance evaluation | Accepted portfolio +6.88% (Sharpe 0.523), Baseline -12.93% (Sharpe -0.254), Volume heuristic +7.91% (Sharpe 0.592). |
| **2026-10-18** | `research_finalization/scripts/generate_all_final_charts.py` | Random pruning baseline ($M=1,000$, $N=76$) | Performance evaluation | Median -9.42 bps, 95th pct +30.81 bps, empirical $p = 0.2790$. |
| **2026-10-19** | `experiments/hns_baseline_1h/` / Revalidation run | Multi-seed sweep (seeds 42–46) | Performance evaluation (Exploratory) | 5-seed mean net return -23.67 bps (std: 19.88 bps in reval run, 25.93 bps sample std in Table 6 run). 4 of 5 seeds negative. |

---

## 2. Pass 4 Holdout Access Log (Current Audit)

| Date (UTC) | Script | Purpose | Classification | Key Findings / Outputs |
| :--- | :--- | :--- | :--- | :--- |
| **2026-10-20** | `reports/scratch/phase0_repro.py` | Phase 0 baseline & manuscript reproduction gate | Correctness check | Verified all 176 candidates, 76 accepted (+5.86 bps), baseline -8.73 bps, +6.88% single-lag return, +22.48% double-lag return, Sharpe 0.523 vs 1.174. Found seed std defect (manuscript 19.88 vs true sample std 25.93 bps). |
| **2026-10-20** | `reports/scratch/phase1_entry_price.py` | Phase 1 entry price and execution timing audit | Correctness check | Verified 76/76 accepted trades have entry_price == close[break_time]. Quantified extra-lag impact: mean -20.54 bps (-15.61% sum) adverse move bypassed by double lag. |
| **2026-10-20** | `reports/scratch/phase1_variant_b_audit.py` | Phase 1 execution timing Variant (b) audit (open entry sensitivity) | Correctness check | Evaluated Variant (b) [entry at open(t_break+1)] vs Model A and Model B across Accepted, Rejected, Baseline, Volume, and Random baselines. Audited stop/TP/gap logic. |
| **2026-10-20** | `reports/scratch/phase1_variant_b_tables.py` | Full recomputation of Tables 5, 6, 7, and 9 under Variant (b) open execution | Performance evaluation (Exploratory) | Accepted mean net +20.57 bps, port +13.41%, Sharpe 0.853; Baseline -8.33 bps, port -15.44%; Volume +1.37 bps, port +2.79%; Random N=76 p=0.1050; Trade BE 26.57 bps, Port BE 23.28 bps; Welch p=0.2319, Perm p=0.2160, Paired CNN-Vol p=0.4820. |
| **2026-10-20** | `reports/scratch/phase1_variant_b_multiseed.py` | Multi-seed training & validation-threshold selection across seeds 42–46 under Variant (b) | Performance evaluation (Exploratory) | Seeds 42–46 holdout means: +20.57, -7.50, -8.18, -29.89, -12.69 bps; 5-seed mean -7.54 bps (sample std: 18.14 bps, pop std: 16.23 bps); port returns: +13.41%, -14.12%, -15.14%, -23.38%, -21.43% (mean -12.13%). 4 of 5 seeds negative. |
| **2026-10-20** | `reports/scratch/verify_breakeven_details.py` | Verification of breakeven cost definitions and calculations | Correctness check | Confirmed trade-level breakeven (26.5702 bps, zero arithmetic mean) vs. portfolio compounding breakeven (23.2807 bps, zero ending equity after turnover rebalancing). |
| **2026-10-20** | `research_finalization/scripts/generate_all_final_charts.py` | Regeneration of publication 10-chart package under Variant (b) open execution | Performance evaluation (Exploratory) | Regenerated all 10 high-resolution charts in research_finalization/charts/ and synced to reports/hns_cnn/figures/ without forbidden vocabulary. |

---

## 3. Methodological Note (Principle P8 Compliance)

All holdout evaluations conducted in or after Phase 0 are strictly diagnostic or exploratory. Logging in this ledger documents transparency; it does not constitute fresh confirmation on an uninspected sample.
