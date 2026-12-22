# Product Traceability Matrix

Maps the 11 products committed in Section 15 of the research proposal
(*Thuyết minh chuyên đề*, "Dự kiến sản phẩm") and the paper-trading extension to the code,
entry points, artifacts, documentation and tests of the consolidated repository
(state of 2026-12-04, commit after the consolidation).

**Status labels**

| Label | Meaning |
|---|---|
| Implemented | code / artifact present, runnable, covered by tests or a regression check |
| Partially implemented | present, but part of the committed scope is missing |
| Documentation only | exists only as a document |
| Not found | no evidence in the repository |
| Requires external execution | present, but running it needs resources outside this machine (network, server, credentials) |

## Summary

| # | Product (Section 15) | Status |
|---|---|---|
| D1 | Overall architecture report of the quantitative research system, with data and research pipelines | Implemented (document) |
| D2 | Capital allocation, risk management and experimental evaluation module set | Implemented (risk management = scope agreed below) |
| D3 | Scientific research paper (co-authored) | Implemented (published PDF + sources) |
| D4 | Feature Engineering pipeline | Implemented |
| D5 | Set of trained and optimised Machine Learning models | Implemented |
| D6 | Signal-quality evaluation results integrated with the backtest system | Implemented |
| D7 | Backtest system including trade simulation | Implemented |
| D8 | Performance evaluation module with strategy metrics | Implemented |
| D9 | Head & Shoulders + CNN module | Implemented |
| D10 | Market-data collection, cleaning and normalisation pipeline | Implemented; full re-run requires external execution (Binance API) |
| D11 | Research dataset | Implemented; distributed outside git (≈68 GB) |
| PT | Paper trading (task in the proposal's work assignment, not a separate Section 15 product) | Implemented; live operation requires external execution |

## Detail

### D1 — Architecture report

| | |
|---|---|
| Deliverable | `[We iTech-Innovator - The Quant Cards] - D1 System Architecture Report (ISO 42010).pdf` (project root) |
| Sources / build | `D1_Architecture_Report/` (`latex/`: `.tex`, `figures/`, `make_figures_42010.py`; `evidence_log.md`) |
| Up-to-date technical description | `docs/architecture/system_architecture.md`, `docs/modules/*.md`, `README.md` |
| Status | Implemented. Version 2.0 (ISO/IEC/IEEE 42010) replaces the English version 1.0 of 2026-11-27 and uses the consolidated paths. |

### D2 — Capital allocation, risk management, experimental evaluation

| | |
|---|---|
| Code | `quantcards/allocation/equal_weight.py` (EW ensemble), `quantcards/allocation/mvo.py` (walk-forward MVO: 720 h lookback, 168 h rebalance, 0.25 weight cap, Ledoit–Wolf shrinkage covariance), `quantcards/backtest/costs.py` (realistic costs), `paper_trading/risk.py` (pre-trade limits) |
| Entry points | `scripts/quantcards/evaluate_alpha_pool.py --all-universes`, `scripts/quantcards/evaluate_mvo.py`, `scripts/quantcards/evaluate_realistic_costs.py` |
| Artifacts | `artifacts/quantcards/allocation/alpha_level_mvo{,_6bps}/`, `artifacts/quantcards/realistic_costs/`, `artifacts/quantcards/qualification/cost_evaluation{,_6bps}/` |
| Docs | `docs/modules/quantcards.md` §4, `docs/research/quantcards/realistic_cost_evaluation.md` |
| Tests | `tests/quantcards/test_mvo.py`, `test_costs.py`, `test_four_portfolio_cost_eval.py`, `tests/paper_trading/test_risk_state_broker.py` |
| Verified in consolidation | `evaluate_mvo` Universe20 @ 6 bps re-run: all data files byte-identical to the baseline run and to the committed artifacts |
| Scope note | Risk management is delivered as the MVO risk model (covariance-based weights, per-alpha cap), cost-aware evaluation and the paper-trading limits. ARW-1/ARW-2, the Barra-style factor risk model and turnover-aware MVO were exploratory extensions outside the published paper and were removed (`final_inventory.md` §4). |

### D3 — Scientific paper

| | |
|---|---|
| Deliverable | `Formulaic Alpha Mining and Transaction-Cost Evaluation in Cryptocurrency Markets.pdf` (project root, published) |
| Sources | `docs/research/papers/quantcards_paper/` (`paper.tex`, `tables/`, `figures/`, `scripts/`) |
| Figures / tables code | `scripts/quantcards/reporting/*.py`, `scripts/pattcards/analysis/*.py` |
| Status | Implemented (documentation-type product backed by reproducible artifacts). Paper build scripts are historical and reference pre-consolidation paths. |

### D4 — Feature Engineering pipeline

| | |
|---|---|
| Code | `shared/features/price_volume.py` (per-symbol 5m features), `shared/data/matrix.py` (`MatrixStore`: wide matrices, resampling `closed="left", label="left"`, universe masks), `pattcards/dataset/features.py` (64-bar normalised OHLCV windows) |
| Entry points | `python -m shared.features.price_volume`, `scripts/data/build_matrix_cache.py`, `scripts/data/cache_aggregations.py`, `scripts/data/cache_feature_groups.py` |
| Outputs | `research_data/feature_store/price_volume/`, `research_data/cache/matrix/` (209 files) |
| Docs | `docs/modules/shared_data_foundation.md` |
| Tests | `tests/quantcards/operators/test_no_lookahead.py`, `test_raw_price_universe_separation.py`, `test_high01_numerical_stability.py`, `tests/pattcards/test_feature_engineering.py`, `test_leakage_and_causality.py` |

### D5 — Trained and optimised ML models

| | |
|---|---|
| (a) AutoAlpha evolved alpha formulas | code `quantcards/autoalpha/` (AST, executor, GA + PCA-QD search) on `quantcards/operators/` (52 operators); runs `artifacts/quantcards/autoalpha_runs/` (64 runs = 16 seeds × 4 universes, with logs and per-seed summaries); pools `artifacts/quantcards/alpha_pool/Universe{20,50,80,100}_pool/` |
| (b) CNN Branch A v2 | code `pattcards/cnn/`; checkpoints `artifacts/pattcards/cnn/checkpoints/` (locked `branch_a_v2_lr3e-4_best.pt`, lr1e-4, seeds 43–46); locked τ* in `configs/pattcards/locked_filter_config.json` |
| Entry points | `scripts/quantcards/run_multi_universe_search.py`, `run_alpha_search.py`, `pool_aggregate.py`; `scripts/pattcards/train_cnn.py`, `select_threshold.py` |
| Docs | `docs/modules/quantcards.md` §1–2, `docs/modules/pattcards_branch_a_v2.md`, `docs/specs/operator_library_spec.md` |
| Tests | `tests/quantcards/operators/*` (697), `test_autoalpha.py`, `test_medium02_warm_start_diversity.py`, `test_pool_aggregate.py`, `tests/pattcards/test_branch_a_v2.py` |
| Verified in consolidation | locked CNN re-scores IS-validation and holdout exactly (max diff 0.0); no retraining and no new search were run |

### D6 — Signal-quality evaluation integrated with backtest

| | |
|---|---|
| Code | `quantcards/qualification/filters.py` (IC filter → zero-cost backtest → metric filter), `pool_aggregator.py` (abs(corr) ≤ 0.7), `pool_io.py` |
| Entry point | `scripts/quantcards/evaluate_alpha_pool.py` |
| Artifacts | `artifacts/quantcards/alpha_pool/*/qualified_alphas.csv`, `comparison_metrics.csv`, `artifacts/quantcards/qualification/` |
| Tests | `test_pipeline_refactor.py`, `test_p0_fixes.py`, `test_synthetic_correlation_verification.py`, `test_pool_aggregate.py` |
| Verified in consolidation | Universe20 qualification re-run: `qualified_alphas.csv` (15 alphas) and `comparison_metrics.csv` byte-identical to the committed artifacts (see `final_inventory.md` §7) |

### D7 — Backtest system with trade simulation

| | |
|---|---|
| Code | `quantcards/backtest/engine.py` (vectorised portfolio backtest, the single execution lag in `_pnl_from_weights`), `quantcards/backtest/costs.py` (fees, spread, square-root market impact, funding); `pattcards/simulator/trade_simulator.py` (event-level H&S trade simulator, OHLC adverse rule) |
| Tests | `tests/quantcards/test_backtest.py`, `test_costs.py`, `test_raw_price_universe_separation.py` |

### D8 — Performance evaluation module

| | |
|---|---|
| Code | `shared/evaluation/metrics.py` (all portfolio metrics, IC), `pattcards/evaluation/metrics.py` (trade-level, Branch A v2 holdout portfolio, ML metrics) |
| Docs | `docs/modules/shared_metrics.md`, `docs/specs/metrics_definitions_and_methodology.md`, `docs/research/quantcards/metrics_audit_report.md` |
| Entry point | `scripts/quantcards/recompute_metrics.py` |
| Tests | `tests/quantcards/test_metrics_standard.py`, `test_audit_verification.py`, `tests/pattcards/test_evaluation_utils.py` |

### D9 — Head & Shoulders + CNN module

| | |
|---|---|
| Code | `pattcards/` (detector with unchanged MIT upstream, simulator, dataset, cnn, evaluation) |
| Entry points | `scripts/pattcards/detect_and_simulate.py`, `build_dataset.py`, `train_cnn.py`, `select_threshold.py`, `evaluate_holdout.py`, `analysis/*.py` |
| Artifacts | `artifacts/pattcards/{detector,dataset,cnn,analysis}/` |
| Docs | `docs/modules/pattcards_branch_a_v2.md` |
| Tests | `tests/pattcards/*` (22) |
| Verified in consolidation | detector → simulator → normalisation → CNN → τ* → metrics chain bit-identical before / after (406 patterns, 406 trades, 76 accepted holdout trades) |

### D10 — Data collection, cleaning, normalisation pipeline

| | |
|---|---|
| Code | `shared/data/crypto_universe/` (Binance client, downloader, cleaning, monthly top-N universes by ADV), `shared/data/validation.py` (matrix contract), `shared/data/returns.py` |
| Entry points | `scripts/data/crawl_universe.py --futures`, `rebuild_universes.py`, `download_funding_rates.py`, `check_universe_coverage.py` |
| Docs | `docs/modules/shared_data_foundation.md`, `docs/research/quantcards/crypto_universe_builder.md` |
| Tests | `tests/quantcards/test_high05_historical_survivorship.py`, `operators/test_utils.py` (validation) |
| Status note | Code verified by tests and `--help`; a full re-download was not executed (network, hours). |

### D11 — Research dataset

| | |
|---|---|
| Location | `research_data/` (raw 5m klines Universe20/50/80/100 2021-01-01 → 2026-09-29, funding rates, feature store, matrix cache, results), ≈68 GB, not in git |
| Description | `research_data/README.md` |
| Status | Implemented; must be shared outside git (copy or archive). `research_data/samples/BTCUSDT3600.csv` (detector demo) is tracked. |

### PT — Paper trading

| | |
|---|---|
| Code | `paper_trading/` (14 modules), `paper_trading/deploy/` (systemd units) |
| Entry point | `scripts/paper_trading/paper_trade.py` |
| Runtime | `artifacts/paper_trading/` (untracked); live instance on the `ml` server |
| Docs | `docs/modules/paper_trading.md`, `paper_trading/deploy/README.md` |
| Tests | `tests/paper_trading/*` (56) |
| Verified in consolidation | `parity` 16/16 books `max_abs_diff = 0.0`. Live cycles, testnet orders and the server deployment were **not** executed (no credentials used, no orders sent). |
