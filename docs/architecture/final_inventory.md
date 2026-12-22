# Final Inventory (consolidation of 2026-12-04)

> The commits, tags, branches and backups cited here belong to the private development repository.
> This public repository starts from a clean snapshot without that history.

What the repository contains after the consolidation, where everything came from, what was
removed and why, and how the result was verified.

**Clean-up of 2026-12-22:** documents that are not acceptance products were removed (progress
report, superseded English D1 `.docx` and its build files, `workspace_audit.md`, dated experiment
and audit reports, v1 guides, background references, paper revision logs, PattCards
manuscript, conference slides). They remain in git
history: `git checkout 81df518 -- <path>`.

## 1. Final tree

```
E:\Quant_Project\                         (git root; branch main)
├── shared/                               17 .py   shared foundation
│   ├── paths.py                          project-root resolver + env overrides
│   ├── data/                             MatrixStore, validation, returns, forward returns
│   │   └── crypto_universe/              Binance client, downloader, cleaning, universes
│   ├── features/price_volume.py          per-symbol 5m features
│   └── evaluation/metrics.py             metric library
├── quantcards/                           26 .py   Data Mining branch
│   ├── operators/                        52 operators
│   ├── autoalpha/                        AST, executor, GA + PCA-QD search
│   ├── qualification/                    filters, pool aggregator, pool loader
│   ├── allocation/                       equal_weight.py, mvo.py
│   └── backtest/                         engine.py, costs.py
├── pattcards/                            18 .py   H&S + CNN Branch A v2
│   ├── detector/{adapter.py, upstream/}  upstream = MIT code, byte-identical
│   ├── simulator/trade_simulator.py
│   ├── dataset/{builder,features,splits}.py
│   ├── cnn/{model,trainer,inference}.py
│   ├── evaluation/metrics.py
│   └── market_data.py
├── paper_trading/                        14 .py + dashboard.html + deploy/ (systemd)
├── scripts/                              41 .py   entry points only
│   ├── data/  quantcards/ (+reporting/)  pattcards/ (+analysis/)  paper_trading/
├── configs/                              pattcards/ (training + locked filter), paper_trading/ (example)
├── tests/                                quantcards/ (912) pattcards/ (22) paper_trading/ (56) test_project_layout.py (11)
├── artifacts/
│   ├── quantcards/      (tracked, 245 MB)  alpha_pool, autoalpha_runs, qualification, allocation, realistic_costs, metrics_audit
│   ├── pattcards/       (tracked, 14 MB)   detector, dataset, cnn/{checkpoints,logs}, analysis/{results,charts}
│   └── paper_trading/   (untracked, 319 MB) runtime state, books, logs, klines, dashboard, snapshots
├── research_data/                        (untracked, 68 GB) raw, feature_store, cache/matrix, results; samples/ tracked
├── docs/                                 architecture/, modules/, usage/, specs/, research/
├── D1_Architecture_Report/               D1 report LaTeX sources, figures and evidence log
├── *.docx / *.pdf (root)                 proposal, D1 report, published paper (D3), final report
├── secret/                               (gitignored) testnet credentials
├── .venv/                                (ignored) Python 3.12 environment
└── pyproject.toml, requirements.txt, README.md, CLAUDE.md, .gitignore, .gitattributes
```

## 2. Git history and recovery points

| Item | Value |
|---|---|
| Unified repository | `E:\Quant_Project\.git` (both former repositories imported with full history) |
| Pre-consolidation tags | `quantcards-pre-consolidation-20261204`, `pattcards-pre-consolidation-20261204` |
| Legacy branches | `legacy/quantcards/{main,paper-trading}`, `legacy/pattcards/{main,cleanup/paper-structure}` |
| Old `.git` folders (backup) | `E:\Quant_Project_legacy_git_backup\{05_QUANTCARDS.git,06_PATTCARDS.git}` |
| Consolidation commits | import QuantCards → import PattCards → track deliverables → pure moves + deletions → path / foundation refactor |

Every deleted file can be restored with `git show <tag>:<old path>` or `git checkout <tag> -- <old path>`.

## 3. Moves (old → new)

| Old location | New location |
|---|---|
| `05_QUANTCARDS/crypto_universe/` | `shared/data/crypto_universe/` |
| `05_QUANTCARDS/feature_engineering/` | `shared/features/` |
| `05_QUANTCARDS/quantcard/data/` | `shared/data/` |
| `05_QUANTCARDS/quantcard/evaluation/metrics.py` | `shared/evaluation/metrics.py` |
| `05_QUANTCARDS/quantcard/operators/`, `autoalpha/` | `quantcards/operators/`, `quantcards/autoalpha/` |
| `05_QUANTCARDS/quantcard/evaluation/{filters,pool_aggregator}.py` | `quantcards/qualification/` |
| `05_QUANTCARDS/quantcard/evaluation/mvo.py` | `quantcards/allocation/mvo.py` |
| `05_QUANTCARDS/quantcard/evaluation/{backtest,costs}.py` | `quantcards/backtest/{engine,costs}.py` |
| `05_QUANTCARDS/quantcard/live/` | `paper_trading/` |
| `05_QUANTCARDS/deploy/` | `paper_trading/deploy/` |
| `05_QUANTCARDS/scripts/*.py` | `scripts/{data,quantcards,quantcards/reporting,paper_trading}/` |
| `05_QUANTCARDS/tests/`, `tests/live/` | `tests/quantcards/`, `tests/paper_trading/` |
| `05_QUANTCARDS/alpha_pool/` | `artifacts/quantcards/alpha_pool/` |
| `05_QUANTCARDS/storage/runs_multi_universe/` | `artifacts/quantcards/autoalpha_runs/` |
| `05_QUANTCARDS/reports/multi_universe/cost_evaluation{,_6bps}/` | `artifacts/quantcards/qualification/cost_evaluation{,_6bps}/` |
| `05_QUANTCARDS/experiments/alpha_level_mvo{,_6bps}/` | `artifacts/quantcards/allocation/alpha_level_mvo{,_6bps}/` |
| `05_QUANTCARDS/experiments/{realistic_costs,metrics_audit}/` | `artifacts/quantcards/{realistic_costs,metrics_audit}/` |
| `05_QUANTCARDS/data/` | `research_data/` |
| `05_QUANTCARDS/paper_trading/` (runtime) | `artifacts/paper_trading/` |
| `05_QUANTCARDS/papers/v3_stage3_submission/` | `docs/research/papers/quantcards_paper/` |
| `05_QUANTCARDS/docs/*`, `reports/` | `docs/specs/`, `docs/research/quantcards/` (dated reports and references removed 2026-12-22) |
| `06_PATTCARDS/{head_shoulders,rolling_window}.py`, `LICENSE` | `pattcards/detector/upstream/` (unchanged) |
| `06_PATTCARDS/test_hs_patterns.py`, `BTCUSDT3600.csv` | `scripts/pattcards/detector_demo.py`, `research_data/samples/` |
| `06_PATTCARDS/experiments/hns_baseline_1h/adapter.py` | `pattcards/detector/adapter.py` |
| `06_PATTCARDS/experiments/hns_remediation/run_all_universes_backtest.py` | `pattcards/simulator/trade_simulator.py` |
| `06_PATTCARDS/experiments/cnn_research/shared/*` | `pattcards/{market_data.py, dataset/, evaluation/metrics.py}`, `scripts/pattcards/build_dataset.py` |
| `06_PATTCARDS/experiments/cnn_research/branch_a_detector_cnn/src/{model,inference}.py` | `pattcards/cnn/` |
| `06_PATTCARDS/experiments/cnn_research/branch_a_v2/src/*` | `pattcards/cnn/trainer.py`, `scripts/pattcards/{train_cnn,select_threshold,evaluate_holdout}.py` |
| `.../branch_a_v2/{configs,checkpoints,logs}/` | `configs/pattcards/`, `artifacts/pattcards/cnn/{checkpoints,logs}/` |
| `.../branch_a_detector_cnn/{datasets,manifests}/` | `artifacts/pattcards/dataset/` |
| `.../hns_remediation/all_universes/data/universe20_*.parquet` | `artifacts/pattcards/detector/` |
| `06_PATTCARDS/analysis/{scripts,results,charts}/` | `scripts/pattcards/analysis/`, `artifacts/pattcards/analysis/` |
| `06_PATTCARDS/paper/` | `docs/research/papers/pattcards_paper/` (removed 2026-12-22) |

All artifact moves were pure renames (`git` reports them as 100 % similar); no artifact content
was edited (`git diff` on `artifacts/` after the refactor commit is empty).

## 4. Removed Out-of-Scope Components

| Component (old path) | What it was | Reason | Verification before deletion |
|---|---|---|---|
| `quantcard/evaluation/arw1.py`, `arw1_smoothing.py`, `scripts/evaluate_arw1*.py`, `tests/test_arw1*.py` | ARW-1 adaptive alpha re-weighting | out of scope (not in the published paper or Section 15) | import search: used only by its own script and tests |
| `quantcard/evaluation/arw2.py`, `scripts/evaluate_arw2.py`, `tests/test_arw2.py` | ARW-2 | out of scope | same |
| `quantcard/evaluation/turnover_aware_mvo.py`, `scripts/evaluate_turnover_aware_mvo.py`, `tests/test_turnover_aware_mvo.py`, `experiments/turnover_aware_mvo/` | turnover-penalised MVO variant | out of scope; published MVO is the plain walk-forward MVO | the only other reference (`scripts/quantcards/recompute_metrics.py` table entry) was removed |
| `quantcard/risk/` | Barra-style factor risk model | out of scope | not imported by any kept module |
| `docs/references/barra_risk_model_{learning_guide,rag}.md` | Barra notes | out of scope | — |
| PattCards `branch_a_detector_cnn/src/trainer.py`, `tests/test_branch_a.py` | Branch A v1 trainer + tests | rejected variant; v2 has its own trainer | v2 imports only `model.py` and `inference.py` from that folder |
| `build_branch_b_dataset` (dataset builder) and Branch B sections of `run_dataset_generation.py` | Branch B (CNN discovery) | rejected variant | function removed; Branch A builder untouched; dataset regression bit-identical |
| `06_PATTCARDS/archive/` (205 files, 154 MB) | Branch B, Branch A v1 reports/models, Universe50/80/100 runs, pre-Variant-b reports, superseded drafts, unused upstream pattern modules | curated as superseded by the PattCards team on 2026-11-30 (its README: "none of these files feed the paper", "can be deleted once you no longer need the history") | nothing outside `archive/` imported it |

The removed test files account exactly for the change in test counts:
QuantCards 997 → 968 (−29 = ARW-1, ARW-1 smoothing, ARW-2, turnover-aware MVO tests, counted at the
pre-deletion commit), PattCards 27 → 22 (−5 = `test_branch_a.py`).

Other deletions (obsolete, not scope-related): `scripts/adhoc/` (one-off diagnostics), `hs_cnn_research/`
(unused stub), `papers/v1_initial_draft`, `papers/v2_iccit_revision`, `papers/templates`
(superseded drafts), `docs/BACKTEST_SYSTEM_DESIGN*.md`, `docs/Software_Architecture_Document_v1.md`,
`PROJECT_INFRASTRUCTURE_BRIEF.md`, `REFACTOR_REPORT.md` (superseded architecture documents, some
presenting ARW/Barra as components), `note.ipynb`, `.venv-1/`, `.pytest_cache/`.

Removed dependencies: none of the removed modules required a package that is not used elsewhere,
so `requirements.txt` lost nothing; `torch` and `scikit-learn` were added for PattCards.

## 5. Merges and deduplication (code moved verbatim, logic unchanged)

| What | From | To | Check |
|---|---|---|---|
| `validate_matrix` | `quantcard/operators/utils.py` | `shared/data/validation.py` (re-exported from the old module) | operator tests |
| `bar_returns_from_close` | `quantcard/evaluation/backtest.py` | `shared/data/returns.py` (re-exported from `quantcards.backtest`) | backtest tests, parity |
| `build_ensemble_weights` (EW) | `scripts/evaluate_alpha_pool.py` | `quantcards/allocation/equal_weight.py` | AST-identical source; re-exported by the script |
| `load_alpha_pool` | `scripts/evaluate_alpha_pool.py` | `quantcards/qualification/pool_io.py` | AST-identical source; re-exported by the script |
| hard-coded paths (`E:/Quant_Project/...`, CWD-relative `data/`, `alpha_pool/`, `experiments/`, …) | 40+ files | `shared/paths.py` constants | `tests/test_project_layout.py`, scripts run from another CWD |

Not merged on purpose: `pattcards/market_data.py` vs `MatrixStore`, and
`pattcards/evaluation/metrics.py` vs `shared/evaluation/metrics.py`: the published PattCards
numbers come from these code paths (see `docs/modules/shared_metrics.md`).

## 6. Layering rules (checked)

| Rule | Check |
|---|---|
| `shared` imports no product package | `tests/test_project_layout.py::test_shared_does_not_depend_on_products` |
| No library imports `scripts` | `test_libraries_never_import_scripts` (previously `paper_trading/signals.py` and the data layer violated this) |
| `quantcards` and `pattcards` are independent; neither imports `paper_trading` | `test_branches_are_independent` |
| No machine-specific absolute paths in code | `test_no_machine_specific_paths_in_code` |
| Removed modules stay removed | `test_out_of_scope_modules_absent` |
| Upstream H&S detector unchanged | git blob hashes of `head_shoulders.py`, `rolling_window.py`, `LICENSE` equal to the originals |

## 7. Validation performed

| Check | Before | After | Result |
|---|---|---|---|
| pytest | 997 QuantCards + 27 PattCards passed | 1001 passed (968 + 22 + 11 new layout tests) | PASS, differences fully explained by §4 |
| Paper-trading signal parity (stored test-period weights) | Universe20 4/4, max diff 0.0 | 16/16 books (4 universes), max diff 0.0 | PASS |
| PattCards chain (BTC/ETH/SOL/XRP detector + simulator, CNN scores on IS-val and holdout, τ* filter, trade/portfolio metrics) | baseline pickle | re-run with the new layout | PASS, all 10 outputs bit-identical |
| `evaluate_mvo` Universe20, 6 bps | baseline run | re-run from another CWD | PASS, all data files byte-identical (report differs only by timestamp) |
| `evaluate_alpha_pool` Universe20 (qualification funnel, 87 → 15 alphas) | baseline run, = committed artifacts | re-run from another CWD (762 s) | PASS, `qualified_alphas.csv`, `comparison_metrics.csv`, `qualification_summary.json` byte-identical; first two also identical to `artifacts/quantcards/alpha_pool/Universe20_pool/` |
| CLI `--help` of 20 argparse entry points | — | from another CWD | PASS |
| Project imports of all 41 scripts | — | 148 imports resolved | PASS |

Not executed: AutoAlpha search, CNN training, full data download, live / testnet paper-trading
cycles, server deployment (expensive, external, or would place orders).

## 8. Known remaining issues

- The D1 Word report and the paper build scripts cite pre-consolidation paths (content still valid).
- Text artifacts are stored with LF in git and CRLF in the Windows working tree (inherited
  `core.autocrlf=true`); a fresh clone on Linux yields LF files whose bytes differ from the
  originals although the content is identical.
- `scripts/pattcards/evaluate_holdout.py` emits a pre-existing `SyntaxWarning` (invalid escape in
  a report template); output unaffected.
- `pattcards/evaluation/metrics.py` reports percent drawdown, unlike the shared library (by design, §5).
- The running paper-trading instance on the `ml` server still uses the old layout until it is
  redeployed following `paper_trading/deploy/README.md` (runtime folder must be moved first).
- Pipeline scripts write into the published artifact folders by default; use `--out-dir` or the
  `QUANT_ARTIFACTS_DIR` / `QUANT_CONFIG_DIR` overrides for re-runs.
