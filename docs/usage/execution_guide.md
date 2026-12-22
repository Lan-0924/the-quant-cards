# Execution Guide

Every command below exists in this repository and was checked with `--help` (or, for scripts
without arguments, by resolving their imports) after the December 2026 consolidation.
Commands are shown for Windows PowerShell from the project root, but every script resolves
paths from `shared/paths.py` and can be started from any working directory.

> **Published artifacts are overwritten by default.** Most pipeline scripts write their outputs
> to the same folders that hold the published results (`artifacts/…`, `configs/pattcards/`).
> For any re-run, pass `--out-dir <scratch>` where available, or point `QUANT_ARTIFACTS_DIR` /
> `QUANT_CONFIG_DIR` at a scratch copy (section 7).

## 1. Setup

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -e . --no-deps
```

`research_data/` (≈68 GB: raw 5m klines, feature store, matrix cache) is not in git. Copy it
from the research machine, or rebuild it with section 3 (several hours of downloads).

## 2. Tests and regression checks (cheap, no network, no orders)

```powershell
python -m pytest                                   # whole suite (≈1 min)
python -m pytest tests/quantcards                  # operators, AutoAlpha, backtest, costs, MVO, metrics
python -m pytest tests/pattcards                   # features, splits, leakage, Branch A v2 model
python -m pytest tests/paper_trading               # execution planning, ledger, risk, testnet guard
python -m pytest tests/test_project_layout.py      # path contract and layering rules

# Signal parity: live code vs stored test-period weights (needs research_data, no credentials)
python scripts/paper_trading/paper_trade.py --root $env:TEMP\pt_parity parity --universe Universe20

# MVO regression on one universe (≈1 min), compare with artifacts/quantcards/allocation/alpha_level_mvo_6bps/Universe20
python scripts/quantcards/evaluate_mvo.py --universe Universe20 --cost-bps 6 --skip-plots --out-dir $env:TEMP\mvo_check

# Qualification regression on one universe (≈8 min), compare with artifacts/quantcards/alpha_pool/Universe20_pool
python scripts/quantcards/evaluate_alpha_pool.py --run-dir artifacts/quantcards/alpha_pool/Universe20_pool --out-dir $env:TEMP\eap_check

# Re-derive every stored metric table from stored returns, old vs new comparison
python scripts/quantcards/recompute_metrics.py --out-dir $env:TEMP\metrics_check
```

## 3. Shared data foundation (D10, D11, D4) — network, hours

```powershell
python scripts/data/crawl_universe.py --futures --start 2021-01-01 --end 2026-09-29   # 5m klines + Universe20/50/80/100
python scripts/data/rebuild_universes.py --help                    # rebuild universe files from cached klines
python -m shared.features.price_volume --help                      # per-symbol price/volume feature store
python scripts/data/build_matrix_cache.py --all --freq 1h          # wide <feature>__1h__<agg>.parquet + membership
python scripts/data/cache_aggregations.py                          # all aggregations (last/mean/max/min/sum/std), no arguments
python scripts/data/cache_feature_groups.py --check --group all    # report missing feature groups, build nothing
python scripts/data/check_universe_coverage.py                     # universe symbols vs feature store
python scripts/data/download_funding_rates.py --start 2026-03-01 --end 2026-09-30   # funding for realistic costs
```

Outputs: `research_data/raw/`, `research_data/feature_store/price_volume/`, `research_data/cache/matrix/`.

## 4. QuantCards (D2, D5, D6, D7, D8)

| Step | Command | Default output (published) |
|---|---|---|
| AutoAlpha search, 4 universes, one seed (**expensive: hours per seed**) | `python scripts/quantcards/run_multi_universe_search.py --seed 42 --out <scratch>` | `artifacts/quantcards/autoalpha_runs/` |
| Single search | `python scripts/quantcards/run_alpha_search.py --universe Universe20_2021-2026 --out <scratch>` | `artifacts/quantcards/autoalpha_single_runs/` |
| Alpha Pool per universe (corr ≤ 0.7) | `python scripts/quantcards/pool_aggregate.py --input-dir artifacts/quantcards/autoalpha_runs --out-dir <scratch>` | `artifacts/quantcards/alpha_pool/` |
| Pool invariant check | `python scripts/quantcards/verify_pool_invariant.py --all` | — (read only) |
| Qualification funnel + EW + flat-cost 4-portfolio comparison | `python scripts/quantcards/evaluate_alpha_pool.py --all-universes --cost-bps 6 --out-dir <scratch>` | `artifacts/quantcards/qualification/cost_evaluation/` |
| Walk-forward MVO vs EW | `python scripts/quantcards/evaluate_mvo.py --cost-bps 6 --out-dir <scratch>` (omit `--universe` for all four) | `artifacts/quantcards/reports/alpha_level_mvo/`, mirrored to `allocation/alpha_level_mvo/` |
| Realistic costs (fee + spread + impact + funding) | `python scripts/quantcards/evaluate_realistic_costs.py --out-dir <scratch>` | `artifacts/quantcards/realistic_costs/` |
| Metric audit | `python scripts/quantcards/recompute_metrics.py --out-dir <scratch>` | `artifacts/quantcards/metrics_audit/` |
| Operator benchmark | `python scripts/quantcards/bench_operators.py --help` | — |

Paper and report figures: `scripts/quantcards/reporting/*.py` (read published artifacts, write
under `artifacts/quantcards/reports/`).

Train / test split: train 2022-01-01 → 2026-03-31, test 2026-04-01 → 2026-09-29 (script defaults;
override with `--train-start/--train-end/--test-start/--test-end`).

## 5. PattCards Branch A v2 (D9, D5)

The scripts below take no arguments and write to the published folders; run them with the
overrides of section 7 unless you intend to replace the published results.

```powershell
python scripts/pattcards/detect_and_simulate.py              # Universe20 (use --universes for others)
python scripts/pattcards/build_dataset.py                    # artifacts/pattcards/dataset/
python scripts/pattcards/train_cnn.py                        # retrains lr1e-4 and lr3e-4, overwrites their checkpoints
python scripts/pattcards/select_threshold.py                 # rewrites configs/pattcards/locked_filter_config.json
python scripts/pattcards/evaluate_holdout.py                 # locked model + τ* on the holdout, rewrites cnn/logs/holdout_*
python scripts/pattcards/analysis/phase1_variant_b_tables.py # paper tables (Variant b, single lag)
python scripts/pattcards/analysis/generate_all_final_charts.py
python scripts/pattcards/detector_demo.py                    # upstream detector demo on research_data/samples (needs mplfinance)
```

`select_threshold.py` must never be run on holdout data; τ* = 0.525939404964447 is locked.

## 6. Paper trading

```powershell
python scripts/paper_trading/paper_trade.py --help
python scripts/paper_trading/paper_trade.py bootstrap              # live universe + kline history (≈10 min, public data)
python scripts/paper_trading/paper_trade.py parity                 # all universes (slow)
python scripts/paper_trading/paper_trade.py run-once               # one cycle, orders planned but NOT sent
python scripts/paper_trading/paper_trade.py run-once --live        # sends orders to the Binance futures TESTNET
python scripts/paper_trading/paper_trade.py loop --live            # every hour at minute 01
python scripts/paper_trading/paper_trade.py report
python scripts/paper_trading/paper_trade.py dashboard
python scripts/paper_trading/paper_trade.py flatten --live         # close all testnet positions
```

`--live` needs `secret/binance_testnet`. Only one machine may run `--live` against the testnet
account (the `ml` server does; see `paper_trading/deploy/README.md`). `New-Item <runtime>\state\KILL`
blocks all orders.

## 7. Redirecting outputs (reproduction runs)

```powershell
$env:QUANT_ARTIFACTS_DIR = "D:\scratch\artifacts"      # copy artifacts/ there first if inputs are needed
$env:QUANT_CONFIG_DIR    = "D:\scratch\configs"        # copy configs/ there first
$env:QUANT_DATA_DIR      = "D:\data\research_data"   # optional: dataset elsewhere
$env:PAPER_TRADING_DIR   = "D:\scratch\paper_trading"
```

Paths stored in config files (`"artifacts/pattcards/…"`, `"research_data/…"`) follow these
overrides through `shared.paths.project_path`.
