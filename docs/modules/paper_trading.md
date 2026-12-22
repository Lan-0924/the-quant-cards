# Module: Paper trading (`paper_trading/`)

## Purpose

Forward-runs the published QuantCards portfolios on live data, with the research code
unchanged, to see whether they behave live as they did in the backtest. Two layers:

- **Shadow books**: every published portfolio marked at live Binance **mainnet public** prices,
  with the same flat and realistic cost scenarios as `scripts/quantcards/evaluate_realistic_costs.py`.
- **Executed books**: a subset whose orders are actually sent to the Binance USDS-M Futures
  **testnet** through one account, with per-book virtual sub-accounts.

No mainnet trading path exists: `paper_trading/broker.py` accepts only the testnet hosts
(`testnet.binancefuture.com`, `demo-fapi.binance.com`) and raises `NotTestnetError` otherwise.

## Books

| | Count | Definition |
|---|---|---|
| Universes | 8 | `Universe20/50/80/100` and their `_testnet` variants (same ranking rule restricted to symbols the testnet lists) |
| Shadow books | 32 | universe × {Alpha Pool, Qualified Alphas} × {Equal Weight, MVO} |
| Executed books (default) | 4 | `Universe{20,50,80,100}_testnet|Alpha Pool|Equal Weight` |

MVO uses the published settings (720 h lookback, 168 h rebalance, 0.25 cap). `live_start`
(2026-11-01) anchors the weekly MVO schedule and must not change once books exist; stored
weights are append-only.

## Files

| File | Responsibility |
|---|---|
| `config.py` | `PaperConfig` (all settings, defaults from `shared.paths`), book naming |
| `market_data.py` | incremental 5m klines from the public futures API, hourly matrices, `LiveMatrixStore` |
| `universe.py` | extends monthly universe membership past the research data (same rule as `shared/data/crypto_universe`) |
| `signals.py` | target weights per book with the research code (`quantcards.allocation`, `quantcards.qualification.load_alpha_pool`) |
| `shadow.py` | shadow-book PnL with the research cost models |
| `execution.py`, `ledger.py` | target → order planning (no network), virtual sub-accounts |
| `risk.py` | pre-trade checks; any violation blocks orders for the cycle |
| `broker.py`, `secrets.py` | testnet-only broker; credentials never logged |
| `cycle.py` | bootstrap, hourly cycle, parity, report, flatten |
| `state.py` | atomic writes, run lock, append-only tables |
| `dashboard.py`, `dashboard.html` | static monitoring page |
| `deploy/` | systemd units and deployment notes (`deploy/README.md`) |

## Entry point

`scripts/paper_trading/paper_trade.py [--root DIR] {bootstrap,parity,run-once,loop,report,dashboard,flatten}`.
Commands with `--live` send testnet orders; without it orders are planned and logged only.
Creating `<runtime>/state/KILL` blocks all order submission.

## Inputs and outputs

| Kind | Location |
|---|---|
| Read-only inputs | `artifacts/quantcards/alpha_pool/`, `research_data/cache/matrix/` (membership, dollar volume), `secret/binance_testnet` |
| Parity references | `artifacts/quantcards/realistic_costs/weights/`, `artifacts/quantcards/allocation/alpha_level_mvo_6bps/` |
| Runtime output | `artifacts/paper_trading/` (`data/`, `state/`, `books/`, `execution/`, `reports/`, `logs/`, `dashboard/`); override with `--root` or `PAPER_TRADING_DIR` |

## Dependencies

`shared` (paths, data, metrics, Binance client), `quantcards` (allocation, qualification,
backtest cost models, AutoAlpha executor), `binance-sdk-derivatives-trading-usds-futures` (official connector). Nothing in `quantcards`
or `pattcards` imports `paper_trading`.

## Verification

```powershell
python -m pytest tests/paper_trading        # execution planning, ledger, rate limit, risk/broker guard, testnet books
python scripts/paper_trading/paper_trade.py --root <scratch dir> parity --universe Universe20
```

`parity` recomputes the test-period target weights with the live code path and compares them
with the stored research weights. After the consolidation it reports 16/16 research books
(4 universes × 2 alpha sets × 2 methods) with `max_abs_diff = 0.0`. It needs no credentials and
sends no orders.
