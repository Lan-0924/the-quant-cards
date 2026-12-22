# System Architecture

This document describes the consolidated research system as implemented (December 2026).
File-level detail per module is in `docs/modules/`; the mapping to committed products is in
`product_traceability_matrix.md`.

## 1. High-level architecture

```mermaid
flowchart TB
    subgraph EXT[External]
        BIN[Binance USDT-M public REST<br/>klines, exchangeInfo, funding]
        TN[Binance USDS-M Futures testnet]
    end

    subgraph SH[shared/ — data foundation]
        CU[data/crypto_universe<br/>download · clean · universes]
        FE[features/price_volume<br/>5m features per symbol]
        MS[data/matrix.MatrixStore<br/>long→wide · 1h resample · universe mask · cache]
        VAL[data/validation · data/returns]
        MET[evaluation/metrics<br/>the metric library]
        PATHS[paths<br/>project-root resolution]
    end

    subgraph RD[research_data/ — research dataset]
        RAW[raw/ 5m klines Universe20/50/80/100<br/>funding rates]
        FS[feature_store/price_volume/]
        MC[cache/matrix/ wide 1h matrices<br/>membership__Universe*.parquet]
    end

    subgraph QC[quantcards/ — Data Mining]
        OPS[operators<br/>52 typed operators]
        AA[autoalpha<br/>AST · executor · GA + PCA-QD]
        QUAL[qualification<br/>IC filter → backtest → metric filter<br/>pool aggregation]
        ALLOC[allocation<br/>Equal Weight · walk-forward MVO]
        BT[backtest<br/>engine · flat + realistic costs]
    end

    subgraph PC[pattcards/ — H&S + CNN, Branch A v2]
        DET[detector<br/>upstream H&S + adapter]
        SIM[simulator<br/>OHLC trade simulator]
        DS[dataset<br/>64-bar windows · splits]
        CNN[cnn<br/>model · trainer · inference]
        PEV[evaluation<br/>trade · portfolio · ML metrics]
    end

    subgraph PT[paper_trading/]
        PMD[market_data · universe]
        PSIG[signals · shadow]
        PEX[execution · broker · ledger]
        PMON[state · risk · dashboard · report]
    end

    BIN --> CU --> RAW --> FE --> FS --> MS --> MC
    MC --> AA
    OPS --> AA --> QUAL --> ALLOC --> BT
    MC --> DET --> SIM --> DS --> CNN --> PEV
    MET --> BT
    MET --> QUAL
    MET --> SIM
    MET --> PSIG
    BIN --> PMD --> PSIG --> PEX --> TN
    QUAL -. alpha pool artifacts .-> PSIG
    ALLOC --> PSIG
    PEX --> PMON
```

## 2. Module boundaries and dependency rules

| Layer | Package | May import | Must not import |
|---|---|---|---|
| Shared foundation | `shared` | numpy, pandas, requests | `quantcards`, `pattcards`, `paper_trading` |
| QuantCards | `quantcards` | `shared` | `pattcards`, `paper_trading` |
| PattCards | `pattcards` | `shared` (metrics, paths), torch, scikit-learn | `quantcards`, `paper_trading` |
| Paper trading | `paper_trading` | `shared`, `quantcards` | `pattcards` |
| Entry points | `scripts/*` | any package | — (libraries never import scripts) |

These rules are satisfied by the current code (checked with `grep` during the consolidation, see
`final_inventory.md` §6). Two layering defects of the previous layout were fixed:

1. the data layer imported `validate_matrix` from the operator library and `bar_returns_from_close`
   from the backtest engine; both now live in `shared/data/` and are re-exported where they were;
2. the paper-trading library imported the Equal Weight combiner and the pool loader from a pipeline
   script; both now live in `quantcards/allocation/equal_weight.py` and
   `quantcards/qualification/pool_io.py`.

```mermaid
flowchart LR
    shared --> quantcards
    shared --> pattcards
    shared --> paper_trading
    quantcards --> paper_trading
    scripts --> shared & quantcards & pattcards & paper_trading
```

## 3. Data flow (shared foundation)

```mermaid
flowchart LR
    A[Binance /fapi/v1/klines 5m] -->|Downloader: retries, de-dup, schema| B[research_data/cache/klines per symbol]
    B -->|universe.build_monthly_universes:<br/>trailing ADV rank, monthly, point in time| C[raw/Universe*_2021-2026.parquet<br/>+ membership]
    C -->|price_volume.generate_price_volume_features| D[feature_store/price_volume/SYMBOL.parquet]
    D -->|MatrixStore: pivot, 5m→1h closed=left label=left,<br/>validate_matrix, universe mask| E[cache/matrix/feature__1h__agg.parquet]
```

- Cleaning and validation: duplicate/sort handling and schema enforcement in the downloader, the
  matrix data contract (`shared/data/validation.py`: unique increasing UTC index, unique symbols),
  NaN = unknown or out of universe (never zero/forward filled).
- Normalisation: long → wide matrices, 5m → 1h resampling without look-ahead, float64.
- Universe management: dynamic Universe20/50/80/100 rebuilt monthly from trailing dollar volume,
  including delisted symbols (no survivorship bias).

## 4. QuantCards execution flow

```mermaid
sequenceDiagram
    participant S as scripts/quantcards
    participant M as MatrixStore
    participant A as autoalpha
    participant Q as qualification
    participant L as allocation
    participant B as backtest
    S->>M: load 1h matrices (train 2022-01→2026-03)
    S->>A: run_multi_universe_search (16 seeds × 4 universes)
    A-->>S: artifacts/quantcards/autoalpha_runs/seed*_Universe*/
    S->>Q: pool_aggregate (dedup, corr ≤ 0.7, Sharpe-improvement rule)
    Q-->>S: artifacts/quantcards/alpha_pool/Universe*_pool/alpha_pool.json
    S->>Q: evaluate_alpha_pool (IC filter → zero-cost backtest → metric filter)
    Q-->>S: qualified_alphas.csv, qualification/cost_evaluation*/
    S->>L: Equal Weight / walk-forward MVO (720 h lookback, weekly rebalance)
    L->>B: backtest_portfolio (flat bps) / realistic_backtest
    B-->>S: allocation/alpha_level_mvo*/, realistic_costs/, metrics_audit/
```

Conventions (enforced by tests): positions demeaned and unit-gross; one `shift(1)` execution lag
in `quantcards/backtest/engine.py::_pnl_from_weights`; additive PnL; annualisation 8760;
`cost_bps` is round trip; costs only at portfolio level.

## 5. PattCards Branch A v2 execution flow

```mermaid
flowchart LR
    MC[cache/matrix 1h OHLCV<br/>Universe20 membership] --> D[detector/adapter<br/>find_hs_patterns order=6]
    D --> S[simulator/trade_simulator<br/>entry open t_break+1, SL/TP/timeout,<br/>OHLC adverse rule, 6 bps]
    S --> P[(artifacts/pattcards/detector<br/>universe20_patterns / trades)]
    P --> DS[dataset/builder<br/>64-bar normalised OHLCV, 7 channels,<br/>train/val/holdout + embargo]
    DS --> N[(artifacts/pattcards/dataset<br/>branch_a_universe20.npz)]
    N --> T[cnn/trainer<br/>train_cnn.py]
    T --> C[(checkpoints)]
    C --> TH[select_threshold.py<br/>τ* on validation only]
    TH --> L[(configs/pattcards/locked_filter_config.json)]
    L --> H[evaluate_holdout.py<br/>accept score ≥ τ*]
    H --> E[evaluation/metrics<br/>trade + portfolio metrics]
    E --> R[(analysis/results, charts, paper tables)]
```

## 6. Paper-trading execution flow

```mermaid
sequenceDiagram
    participant T as timer (minute 01 UTC)
    participant C as paper_trading.cycle
    participant MD as market_data
    participant SG as signals
    participant SH as shadow
    participant EX as execution + broker
    participant LG as ledger / state
    T->>C: run_cycle(live)
    C->>MD: download closed 5m klines (mainnet public, weight budget)
    MD-->>C: hourly matrices up to last closed bar
    C->>SG: build_universe_books (same functions as evaluate_mvo.py; EW + MVO)
    SG-->>C: target weights (append-only, frozen)
    C->>SH: mark 32 shadow books with research backtest + cost code
    C->>EX: net targets of executed books → plan orders → testnet market orders
    EX-->>LG: fills, fees, funding split per book; house reconciliation
    C->>LG: state, logs, book_equity.csv
    T->>C: report + dashboard (PnL, volatility, drawdown, turnover)
```

The connection to QuantCards is direct: `paper_trading.signals` loads the published alpha pools
(`artifacts/quantcards/alpha_pool/`) and calls `quantcards.allocation.build_ensemble_weights` and
`build_mvo_ensemble_weights`; `paper_trading.shadow` uses `quantcards.backtest` and its cost
models. `paper_trade.py parity` proves that the live code reproduces the stored research
weights exactly.

## 7. Shared vs product-specific components

| Concern | Shared | QuantCards | PattCards | Paper trading |
|---|---|---|---|---|
| Market data download | `shared/data/crypto_universe` | — | — | `paper_trading/market_data.py` (live, reuses the shared client) |
| Matrix cache | `shared/data/matrix.py` | via `MatrixStore` | `pattcards/market_data.py` reads the same cache files | `LiveMatrixStore` subclass |
| Features | `shared/features/price_volume.py` | operators on features | 64-bar OHLCV windows (`pattcards/dataset/features.py`) | live feature recomputation |
| Metrics | `shared/evaluation/metrics.py` | all reports | baseline simulator uses shared; holdout evaluation keeps `pattcards/evaluation/metrics.py` (see `docs/modules/shared_metrics.md`) | shadow books, report |
| Costs | — | `quantcards/backtest/costs.py` | flat 6 bps in `pattcards/evaluation/metrics.py` | reuses QuantCards costs |
| Paths | `shared/paths.py` | ✓ | ✓ | ✓ |

PattCards keeps its own lightweight matrix loader (`pattcards/market_data.py`) rather than
`MatrixStore`: it reads the same files but aligns membership differently, and replacing it would
change the published numbers' code path. Both read `shared.paths.MATRIX_CACHE_DIR`.
