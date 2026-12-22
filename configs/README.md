# configs/

Configuration files that are read by code. Paths inside these files are **relative to the
project root** and are resolved with `shared.paths.project_path()`.

| File | Read by | Purpose |
|---|---|---|
| `pattcards/train_config_lr3e-4.json` | `scripts/pattcards/train_cnn.py` | Branch A v2 training run "Model A2" (selected model, seed 42) |
| `pattcards/train_config_lr1e-4.json` | `scripts/pattcards/train_cnn.py` | Branch A v2 training run "Model A1" (compared, not selected) |
| `pattcards/locked_filter_config.json` | `scripts/pattcards/evaluate_holdout.py` | locked CNN filter: checkpoint + τ* = 0.525939 chosen on validation only (locked 2026-10-17) |
| `paper_trading/config.example.json` | — (template) | copy to `<paper-trading runtime>/config.json` to override `paper_trading.config.PaperConfig` fields |

QuantCards pipeline settings (train/test split, filter thresholds, MVO parameters, cost bps) are
command-line arguments of the scripts in `scripts/quantcards/` with the published values as
defaults; see `docs/usage/execution_guide.md`. Universe definitions are in
`shared/data/crypto_universe/config.py`.
