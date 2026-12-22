# Module: PattCards — H&S + CNN, Branch A v2 (`pattcards/`) — D9 (with D5)

## Purpose

Tests whether a 1-D CNN, trained on the 64 hourly bars before a Head & Shoulders breakout,
improves the rule-based H&S trade. The detector proposes candidates; the CNN scores each
one; only candidates scoring at least the locked threshold τ* are traded. Branch A v2 is the
only PattCards variant in scope (Branch A v1 and Branch B were removed, see
`docs/architecture/final_inventory.md`).

## Pipeline and files

| Step | Code | Entry point | Output |
|---|---|---|---|
| 1. Load 1h OHLCV + Universe20 membership | `pattcards/market_data.py::MarketDataLoader` (reads `research_data/cache/matrix`) | — | wide matrices |
| 2. Detect H&S patterns (order=6, `early_find=False`) | `pattcards/detector/upstream/head_shoulders.py` (MIT, byte-identical), `pattcards/detector/adapter.py::QuantCardHSAdapter` | `scripts/pattcards/detect_and_simulate.py` | `artifacts/pattcards/detector/universe20_patterns.parquet` |
| 3. Simulate trades (entry at the open after the break, stop / target / timeout, OHLC adverse rule, 6 bps round trip) | `pattcards/simulator/trade_simulator.py` | same | `artifacts/pattcards/detector/universe20_trades.parquet` |
| 4. Build the CNN dataset (64 bars × 7 channels, normalised at the decision bar; label = net return at 6 bps > 0) | `pattcards/dataset/{features,splits,builder}.py` | `scripts/pattcards/build_dataset.py` | `artifacts/pattcards/dataset/branch_a_universe20.npz` + metadata + `dataset_manifest.json` |
| 5. Train the CNN | `pattcards/cnn/{model,trainer}.py` (`BranchA_CNN`, `BranchAv2Trainer`) | `scripts/pattcards/train_cnn.py` (`configs/pattcards/train_config_lr{1e-4,3e-4}.json`) | `artifacts/pattcards/cnn/checkpoints/branch_a_v2_lr*_best.pt`, `cnn/logs/training_*.json` |
| 6. Select τ* on IS-validation only | `pattcards/cnn/inference.py::select_optimal_threshold` | `scripts/pattcards/select_threshold.py` | `configs/pattcards/locked_filter_config.json`, `cnn/logs/threshold_scan_*.csv` |
| 7. Score the holdout once with the locked model and τ* | `pattcards/cnn/inference.py`, `pattcards/evaluation/metrics.py` | `scripts/pattcards/evaluate_holdout.py` | `cnn/logs/holdout_evaluation.json`, `cnn/logs/holdout_scored_trades.parquet` |
| 8. Paper analyses (Variant b recalculation, multi-seed, causality, charts) | — | `scripts/pattcards/analysis/*.py` | `artifacts/pattcards/analysis/{results,charts}/`, paper figures |

## Splits (`pattcards/dataset/splits.py`)

| Split | Period | Samples (Universe20) |
|---|---|---|
| Warm-up (not used for training) | 2021-01-01 → 2021-12-31 | 169 |
| IS train | 2022-01-01 → 2024-12-31 | 1119 |
| IS validation (τ* selection) | 2025-01-01 → 2026-03-31 | 464 |
| Holdout | 2026-04-01 → 2026-09-29 | 176 |

Boundary-crossing trades are purged (embargo). Counts from `artifacts/pattcards/dataset/dataset_manifest.json`.

## Locked model

`configs/pattcards/locked_filter_config.json`: Model A2 (lr = 3e-4, seed 42),
checkpoint `artifacts/pattcards/cnn/checkpoints/branch_a_v2_lr3e-4_best.pt`,
τ* = 0.525939404964447 (50 % coverage tier on IS validation), locked 2026-10-17.
τ* must never be re-selected on holdout data. Seeds 43–46 checkpoints are kept for the
multi-seed robustness analysis (`scripts/pattcards/analysis/phase1_variant_b_multiseed.py`).

## Inputs and outputs

- Input: `research_data/cache/matrix/{open,high,low,close,volume}__1h__*.parquet` and
  `membership__Universe20_2021-2026.parquet` (built by the shared data foundation).
- Outputs: everything under `artifacts/pattcards/`; reports under `artifacts/pattcards/reports/`
  (created on demand); paper figures are regenerated into `docs/research/papers/pattcards_paper/figures/`.

## Dependencies

`shared.paths`, `shared.evaluation.metrics` (baseline simulator), PyTorch, scikit-learn.
`pattcards` does not import `quantcards` or `paper_trading`.

## Verification

```powershell
python -m pytest tests/pattcards     # features, splits, leakage/causality, evaluation utils, Branch A v2 model
```

During the consolidation the full chain (detector → simulator → normalisation → CNN scores on
IS-validation and holdout with the locked checkpoint → τ* filter → trade and portfolio metrics) was
re-run on BTC/ETH/SOL/XRP before and after the restructure; all outputs were bit-identical
(406 patterns, 406 trades, 76 accepted holdout trades, stored-score max diff 0.0).
