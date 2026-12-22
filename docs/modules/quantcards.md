# Module: QuantCards — Data Mining branch (`quantcards/`)

**Products:** D4 (operators as part of feature engineering), D5 (mined alpha formulas = trained /
optimised models), D6 (signal qualification integrated with backtesting), D2 (allocation, risk and
empirical evaluation), D7 (backtest with trade simulation), D8 (metrics, via `shared`).

Pipeline: `operators → autoalpha → qualification → allocation → backtest`, all on wide matrices
from `shared.data.MatrixStore`, all metrics from `shared.evaluation.metrics`.

---

## 1. `quantcards/operators/` — operator library

| File | Content |
|---|---|
| `registry.py`, `specs.py` | decorator registry (`@operator`), operator specs (axis, category, sign behaviour); registry names `abs`, `and`, `or`, `not` map to `absolute`, `logical_*` |
| `math.py` | element-wise maths (log, signed power, …) |
| `cross_sectional.py` | `X[t, :]` operators (rank, zscore, demean, …) |
| `time_series.py` | `X[:, i]` rolling operators (`ts_mean`, `ts_rank`, `ts_decay_linear`, `ts_backfill`, …) with NumPy kernels |
| `statistical.py` | rolling correlation / covariance / skew / kurtosis |
| `logical.py` | three-valued (1/0/NaN) logical operators |
| `utils.py` | `safe_div`, `sanitize_numeric`, chunked rolling kernels; re-exports `validate_matrix` |

52 registered operators. Spec: `docs/specs/operator_library_spec.md` and
`docs/specs/operator_spec_addendum_v1.1.md`. Benchmark: `scripts/quantcards/bench_operators.py`.
Tests: `tests/quantcards/operators/` (incl. `test_no_lookahead.py`).

## 2. `quantcards/autoalpha/` — AutoAlpha search (D5)

| File | Content |
|---|---|
| `ast_nodes.py` | typed expression tree (`FeatureNode`, `ConstantNode`, `OperatorNode`), canonical string, (de)serialisation `node_from_dict` |
| `search_space.py` | feature/operator search space, random expression generator, depth-1 enumeration |
| `executor.py` | evaluates an AST on matrices with a common-sub-expression cache; health checks |
| `pca_qd.py` | PCA-QD diversity record, `true_similarity` |
| `engine.py` | hierarchical GA (warm start, replacement, PCA-QD), fitness = \|mean rank IC\|, `Candidate` (sign-flipped negative-IC alphas) |

Entry points: `scripts/quantcards/run_multi_universe_search.py` (the published 16 seeds × 4
universes), `scripts/quantcards/run_alpha_search.py` (single run).
Output: `artifacts/quantcards/autoalpha_runs/seed<S>_<Universe>_2021-2026/` (`alpha_pool.json`,
logs, configs) and `search_log.txt`.

## 3. `quantcards/qualification/` — alpha evaluation and signal qualification (D6)

| File | Content |
|---|---|
| `filters.py` | `ic_filter` (min \|IC\|, min observations), `metric_filter` (min Sharpe, max turnover, min fitness, max drawdown) |
| `pool_aggregator.py` | multi-run aggregation: dedup by canonical expression, \|corr\| ≤ 0.70, IS-Sharpe replacement rules A/B/C (`select_diverse_alpha_pool`) |
| `pool_io.py` | `load_alpha_pool(alpha_pool.json)` → metadata + `Candidate` list |

Entry points:

| Script | Does | Output |
|---|---|---|
| `scripts/quantcards/pool_aggregate.py` | aggregate runs into the Alpha Pool per universe | `artifacts/quantcards/alpha_pool/<U>_pool/` |
| `scripts/quantcards/cache_universe_sharpes.py` | cache IS Sharpe ratios used by aggregation | `alpha_pool/cache/is_sharpe_<U>.json` |
| `scripts/quantcards/verify_pool_invariant.py` | re-checks pool invariants (correlation cap, determinism) | console |
| `scripts/quantcards/evaluate_alpha_pool.py` | qualification funnel (IC → zero-cost backtest → metric filter) and Alpha Pool vs Qualified Alphas comparison (EW, 0 bps / cost) | `qualified_alphas.csv`, `qualification_summary.json`; `--all-universes`: `artifacts/quantcards/qualification/cost_evaluation*/` |
| `scripts/quantcards/run_production_rebacktest.py` | re-backtest of the stored pool | `research_data/results/` |

Default funnel thresholds (CLI of `evaluate_alpha_pool.py`): `--min-abs-ic 0.01`,
`--min-observations 500`, `--min-sharpe 1.0`, `--max-turnover 2.0`, `--min-fitness 0.3`,
`--max-drawdown 0.5`, `--max-pool-corr 0.7`, `--top 15`.

## 4. `quantcards/allocation/` — capital allocation (D2)

| File | Content |
|---|---|
| `equal_weight.py` | `build_ensemble_weights(panels)`: per-alpha dollar-neutral unit-gross positions, averaged, re-normalised |
| `mvo.py` | walk-forward MVO: trailing mean + Ledoit-Wolf covariance, max-Sharpe SLSQP, long-only, cap `w_max`, rebalance schedule, EW fallback, diagnostics (N_eff, condition number, solver status) |

Published setting: lookback 720 h, rebalance 168 h, cap 0.25, costs 3 and 6 bps round trip.
Entry point: `scripts/quantcards/evaluate_mvo.py` (verifies alpha-artifact SHA-256 and that EW
0 bps reproduces the production baseline). Output: `artifacts/quantcards/allocation/alpha_level_mvo{,_6bps}/`.

## 5. `quantcards/backtest/` — backtest engine and cost models (D7)

| File | Content |
|---|---|
| `engine.py` | `to_positions` (demean, unit gross), `_pnl_from_weights` (the single `shift(1)` execution lag, turnover, flat round-trip cost), `backtest_alpha` (zero cost), `backtest_portfolio` (cost), yearly tables; re-exports `bar_returns_from_close` |
| `costs.py` | `realistic_backtest`: taker fee + half spread (from dollar volume) + square-root impact + funding; `CostModelConfig`; reproduces the flat model in flat-fee mode |

Entry points: `scripts/quantcards/evaluate_realistic_costs.py` →
`artifacts/quantcards/realistic_costs/`; `scripts/quantcards/recompute_metrics.py` →
`artifacts/quantcards/metrics_audit/` (stored results re-scored with the audited metric
definitions). Reporting helpers (paper figures and tables) are in `scripts/quantcards/reporting/`.

## Dependencies

`shared` (data, metrics, paths); numpy, pandas, scipy, matplotlib (scripts only).

## Verification

`python -m pytest tests/quantcards` and `scripts/paper_trading/paper_trade.py parity`
(rebuilds the published EW and MVO test-period weights from the alpha pools).
