# QuantCard data integration

How the studio backend reads QuantCard's cryptocurrency data and engine without changing them. The
facts behind each rule are in [EXISTING_SYSTEM_AUDIT.md](EXISTING_SYSTEM_AUDIT.md).

## Principles

1. **Import, never copy or edit.** The backend imports `quantcards` and `shared` unchanged. Only the package
   `backend/studio/quantcard/` may import them; a test enforces this.
2. **Read-only data.** Nothing under `research_data/` or `artifacts/` is written, built, moved or copied.
3. **One data source.** QuantCard's Binance USDT-M dataset. There is no external or substitute data. If data is
   missing, the request fails with a clear error and nothing is fabricated.
4. **Reproducibility.** Every simulation records a data fingerprint and the repository commit.

## Making the repository code importable

| Question | Answer |
| --- | --- |
| What is reused? | `quantcards.operators`, `quantcards.autoalpha` (AST, `Executor`), `quantcards.backtest` (`backtest_alpha`, `BacktestConfig`), `shared.data` (`MatrixStore`, `bar_returns_from_close`), `shared.evaluation.metrics`. |
| Can it be used without modification? | Yes. All of it is imported and called with its public signatures. |
| How are dependencies isolated? | The backend has its own venv (`backend/.venv`) and `pyproject.toml`, pinning pandas 3.0.5, numpy 2.5.1 and pyarrow 25.0.0 to match the root `.venv` (audit L5). `studio/quantcard/bootstrap.py` adds `QUANTCARD_REPO_ROOT` to `sys.path` and sets `sys.dont_write_bytecode = True` before the first import (L9, L10). Nothing is installed into the root environment, and no egg-info is created at the root. |
| How is correctness checked? | Parity tests (below), plus a test that the import guard holds. |

## The read-only data provider (`studio/quantcard/data.py`)

The provider wraps `shared.data.matrix.MatrixStore` and enforces audit item L1.

- **Existence check first**: before `load_matrix(feature, freq="1h", method=agg)` is called, `<cache_dir>/<feature>__1h__<agg>.parquet` must already exist. With that file present, `MatrixStore` only reads (the `cache_path.exists()` branch).
- **Missing files fail**: if the file is absent, the provider raises `DataUnavailable` and `_build_matrix` is never reached. The same check applies to `membership__<universe>.parquet` before `load_universe_mask`.
- **Catalogue**: the list of datafields is the set of cached `(feature, agg)` pairs. Dataset metadata (coverage, symbol counts, monthly universe sizes) is computed once from the cached files and kept in memory. It is never written to `research_data/`.
- **No path exposure**: filesystem paths never appear in API responses. Errors name only the feature or universe.
- **Write guard test**: a data-dependent test runs real simulations while patching `DataFrame.to_parquet` and `Path.mkdir`. It fails if either is called with a path under the data directory.

### Loading recipe (identical to the published in-sample evaluation)

For a request (expression, universe `UniverseN`, start, end, cost):

1. **Leaves**: the expression's leaves are its set of `(feature, agg)` pairs. `("close", "last")` is always added.
2. **Masked features**: each leaf is loaded with `MatrixStore.load_universe_matrix(feature, "UniverseN_2021-2026", freq="1h", method=agg, start, end)`. The result is masked to the universe, and symbols never in the universe during the window are dropped.
3. **Aligned columns**: all leaves are reindexed to the columns of the masked `close:last`.
4. **Raw close**: `MatrixStore.load_matrix("close", method="last", start, end)` is **unmasked**, reindexed to the same columns, then passed to `bar_returns_from_close`. Masking it would turn universe exits into missing prices.
5. **Evaluation**: `Executor(matrices, validate=False).evaluate(node)`. The matrices were already validated by `load_universe_matrix`.
6. **Backtest**: `backtest_alpha(panel, bar_returns, config=BacktestConfig(periods_per_year=8760, execution_lag=1, cost_bps=cost, min_names=3))`.
   - No `universe_mask` is passed, because the features are already masked. This matches the parity recipe.
   - No extra shift is added: the only execution lag stays in `_pnl_from_weights`.

The worker keeps a memory cache of loaded full-range matrices, bounded in bytes (`STUDIO_MATRIX_CACHE_BYTES`). The masking and windowing steps are cheap and run per request.

## Data versioning

Each simulation stores:
- **`data_fingerprint`**: sha256 over the sorted `(file name, size, mtime_ns)` of every cache file it read (the features, `close`, and the membership file).
- **`code_commit`**: the repository `HEAD`, read from the `.git` directory (read-only), plus a dirty flag.
- **`studio_version`**: the backend package version.

The same expression, settings and fingerprint give bit-identical results; a test checks this.

## Parity verification

| Check | Method | Tolerance |
| --- | --- | --- |
| Parser equivalence | For all 479 alphas in the four `alpha_pool.json` files: `parse(expression)` → canonical string equals `expression`, and the repo node built from it satisfies `to_dict() == node`. | Exact |
| Random-tree equivalence | Trees from `quantcards.autoalpha.search_space` → `to_string()` → studio parse → equal `to_dict()`. | Exact |
| Engine parity | A sample of pool alphas per universe, run with the train window, cost 0 and `neg(...)` wrapped around them when `sign = −1`, must reproduce the stored `is_sharpe`. | Absolute 1e-3. The stored values are rounded to 3–4 decimals. |
| Metric provenance | The four metrics the studio reports are read directly from `BacktestResult.metrics`. No formula is reimplemented. | Exact |
| Determinism | The same request run twice gives identical metrics and equity arrays. | Exact |

`neg(x)` multiplies by −1 element-wise. Since `to_positions` is linear in the alpha, `neg(expr)` equals `sign × expr` with `sign = −1`.

## What the studio does not do

- It does not run `scripts/`, the feature pipeline, the universe pipeline or the AutoAlpha search.
- It does not read `artifacts/` at runtime. The pool files are read only by the parity tests.
- It does not expose raw prices or feature matrices through the API. Only dataset metadata and simulation results are exposed.
