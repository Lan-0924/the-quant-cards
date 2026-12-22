# Simulation methodology

Every simulation runs QuantCard's own backtest engine. The studio adds no formula of its own.
The steps and their sources:

| Step | What happens | Source |
| --- | --- | --- |
| Data | Hourly matrices `feature:agg` (UTC). The bar stamped `t` aggregates the 5-minute klines in `[t, t+1h)` | `shared/features/price_volume.py`, `MatrixStore` |
| Universe | Monthly point-in-time membership masks each matrix: non-members are NaN | `MatrixStore.load_universe_matrix` |
| Alignment | All leaf matrices are reindexed to the columns of the universe-masked `close:last` | same recipe as `scripts/quantcards/pool_aggregate.py::UniverseEvaluator` |
| Returns | `bar_returns_from_close` on the **unmasked** close, reindexed to the same columns | `shared/data/returns.py` |
| Alpha | `Executor(matrices, validate=False).evaluate(node)`; constants broadcast; a bare field name means `:last` | `quantcards/autoalpha/executor.py` |
| Positions | Per bar: demean across assets, scale to unit gross exposure (sum of \|w\| = 1). NaN when fewer than 3 assets have a value | `quantcards/backtest/engine.py::to_positions` |
| Execution | Exactly one bar of lag: weights decided on bar `t` earn the return of bar `t+1` | `_pnl_from_weights` |
| Costs | `turnover × cost_bps / 20 000` per bar (`cost_bps` is round trip; one-way turnover) | `backtest_alpha` |
| PnL | Additive. A bar with an open position and an unknown return is NaN (excluded); a bar with no position is 0 | `_pnl_from_weights` |

## The four metrics

All metrics are computed by `backtest_alpha` → `_summarize` over the net-return series, with NaN
bars removed.

| Metric | Definition | Display |
| --- | --- | --- |
| **Sharpe** | `mean / std(ddof=1) × √8760`, risk-free rate 0 | 2 decimals |
| **Turnover** | Mean over bars of `Σ\|w_t − w_{t−1}\|` of the held weights: one-way, per hour, as a share of gross exposure | percent per hour |
| **Fitness** | `Sharpe × √(\|total net return\| / max(turnover, ε))` | 2 decimals |
| **Max drawdown** | Largest peak-to-trough fall of the additive equity curve, in units of initial capital | percent of initial capital |

The **equity curve** is `1 + cumulative net return` with unknown bars counted as 0
(`equity_curve`). It is additive, not compounded.

"Fitness" here is the backtest fitness of `shared/evaluation/metrics.py::fitness_score`. It is
**not** the AutoAlpha search fitness (|mean rank IC|). The studio reports no IC, Rank IC, ICIR,
Sortino or Calmar.

## What the user chooses

| Setting | Values |
| --- | --- |
| Dataset | `qc_binance_usdm_pv_1h` (the only dataset) |
| Universe | U20, U50, U80, U100, or several at once: one simulation each, grouped as a batch |
| Period | Any start and end date within **2021-07-01 → 2026-09-29**, at least 7 days. Presets: Train 2022-01-01 → 2025-12-31, Test 2026-01-01 → 2026-09-29, Full 2021-07-01 → 2026-09-29 |
| Cost | 0 – 100 bps round trip |

Fixed for every simulation: hourly frequency, 1-bar execution lag, at least 3 assets per bar,
8760 periods per year.

The studio's Train/Test presets are **not** QuantCard's research split (Train 2022-01-01 →
2026-03-31, hold-out 2026-04-01 → 2026-09-29). The studio Test window starts on 2026-01-01, so
it contains three months (2026-01-01 → 2026-03-31) on which QuantCard's published pool alphas
were mined. Results for pool expressions on the studio Test preset are therefore partly
in-sample; use a custom range from 2026-04-01 to see QuantCard's hold-out alone.

## Period boundaries

A period `start → end` covers **every hourly bar of both dates**: `start 00:00 UTC` up to and
including `end 23:00 UTC`.

QuantCard's pool evaluation passed the bare date `end="2026-03-31"` to `MatrixStore`, which stops
at `2026-03-31 00:00`. It therefore drops the last 23 bars of that day. As a result, a studio run
over the same dates (custom range 2022-01-01 → 2026-03-31) is 23 bars longer than the stored pool
run, and its Sharpe differs slightly. (The studio's own Train preset ends on 2025-12-31, so it is
not comparable with the stored pool values at all.)

For example, the canonical example on U50 over 2022-01-01 → 2026-03-31 gives 5.4215 in the studio
and 5.4481 in the pool.
With the pool's exact bounds, the studio reproduces 5.4481. The parity test
(`tests/test_simulation.py::test_parity_with_stored_pool_sharpe`) uses those exact bounds and
matches the stored `is_sharpe` to 1e-3 on a sample of pool alphas in all four universes.

## Warm-up

There is no warm-up. Data before `start` is not loaded, so time-series operators start filling
their windows at the first bar of the period, and the first `window − 1` bars of such an
operator are NaN. This is QuantCard's convention: the published pool was evaluated the same way.
The editor warns when an expression's lookback exceeds 2160 hours (90 days).

## Determinism and provenance

The pipeline contains no randomness: the same expression, settings and data always give
identical metrics and curves (tested). Each simulation stores:

- **expression**: the canonical expression, and its id `sha256(canonical)[:16]` (QuantCard's alpha id)
- **settings**: the frozen settings, including the fixed methodology fields
- **data fingerprint**: sha256 of the name, size and mtime of every data file used, plus the repository commit
- **commit and version**: the repository commit and the studio version

## Notes attached to results

- **Few positions:** if positions exist in fewer than half of the hours (missing data, short
  history or a sparse expression), the result carries a note.
- **No positions:** if the expression never produced positions, the metrics are empty and the
  note says so.
