# Module: Performance metrics (`shared/evaluation/metrics.py`) — D8

## Purpose

The single place where performance formulas are defined. Every QuantCards script, the
paper-trading layer and the PattCards portfolio simulator import their Sharpe, drawdown,
CAGR, turnover and IC from here, so that a number in one report means the same thing as
the same number in another. The formal definitions and the audit that fixed them are in
[`docs/specs/metrics_definitions_and_methodology.md`](../specs/metrics_definitions_and_methodology.md)
and [`docs/research/quantcards/metrics_audit_report.md`](../research/quantcards/metrics_audit_report.md).

## Conventions (enforced by tests)

| Convention | Value |
|---|---|
| PnL | additive per bar (sum of bar returns, not compounded) |
| Annualisation | `PERIODS_PER_YEAR_1H = 8760` (1h bars); `PERIODS_PER_YEAR_5M` for 5m |
| Max drawdown | in initial-capital units (`MAXDD_UNITS`), from the additive equity curve |
| Cost | `cost_bps` is round trip; cost per bar = turnover × cost_bps / 2 / 10⁴ |
| Division | guarded by an epsilon; no `inf` leaves the module (pytest turns `RuntimeWarning` into errors) |

## Functions

| Group | Functions |
|---|---|
| Return and risk | `sharpe_ratio`, `annualized_return`, `annualized_volatility`, `cagr`, `calmar_ratio`, `equity_curve`, `drawdown_series`, `max_drawdown`, `drawdown_from_equity` |
| Rolling | `rolling_sharpe`, `rolling_volatility` |
| Trading | `turnover_series`, `turnover_from_weights`, `cost_series`, `cumulative_cost` |
| Signal quality | `information_coefficient`, `ic_summary` (the AutoAlpha search fitness is abs(mean rank IC) from these); `fitness_score` (WorldQuant-style `sharpe * sqrt(abs(total_return) / turnover)`, reported only) |
| Tables | `normalize_metric_columns`, `annualized_return_from_metrics`, `calmar_from_metrics` |

PattCards keeps trade-level statistics that have no portfolio analogue (win rate, profit
factor, exit-reason breakdown, ML metrics) in `pattcards/evaluation/metrics.py`. The H&S
baseline simulator (`pattcards/simulator/trade_simulator.py`) uses the shared functions.

**Known divergence (kept on purpose).** `pattcards.evaluation.metrics.compute_portfolio_backtest`,
which produced the published Branch A v2 holdout figures, has its own Sharpe (same 8760
annualisation and epsilon) and reports drawdown as a *percentage of compounded equity*
(`max_pct_dd`), not in initial-capital units. Routing it through the shared library would change
published numbers, which the consolidation was not allowed to do; PattCards tables therefore
label drawdown as percent drawdown.

## Used by

`quantcards/qualification/filters.py`, `quantcards/backtest/{engine,costs}.py`,
`quantcards/autoalpha/engine.py`, `scripts/quantcards/*`, `paper_trading/shadow.py`,
`pattcards/simulator/trade_simulator.py`.

## Verification

```powershell
python -m pytest tests/quantcards/test_metrics_standard.py tests/quantcards/test_audit_verification.py
python scripts/quantcards/recompute_metrics.py --out-dir <scratch dir>   # recompute stored tables from stored returns
```
