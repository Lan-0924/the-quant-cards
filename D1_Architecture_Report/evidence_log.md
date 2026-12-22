# D1 evidence log

Every number used in the D1 report, with its source. Collected 2026-11-27. Nothing was re-run except
`pytest --collect-only` (test count) and read-only parquet schema inspection.

| Fact | Value | Source |
|---|---|---|
| Market | Binance USDT-M perpetual futures, 5-min klines | `data/raw/Universe100_2021-2026.parquet` contains futures-only symbols (`1000PEPEUSDT`, `1000BONKUSDT`…); paper §3.1 "Binance futures pairs quoted in USDT" |
| Data period | 2021-01-01 → 2026-09-29 | `crypto_universe/config.py` (`start_date`, `end_date`); paper §3.1 |
| Symbols with feature-store files | 530 | `ls data/feature_store/price_volume | wc -l` |
| Raw kline columns | timestamp, symbol, open, high, low, close, volume, quote_volume, num_trades, taker_buy_base, taker_buy_quote | parquet schema of `data/raw/Universe100_2021-2026.parquet` |
| Cleaning (as built) | typed coercion, dedup on timestamp, sort, trim trailing zero-activity candles after delisting, include inactive/delisted symbols | `crypto_universe/downloader.py::klines_to_dataframe`, `config.py include_inactive=True` |
| 3-MAD spike filter | **Not found in ingestion code** (only in `quantcard/risk/barra.py`) — paper §3.1 claims it. Report describes code only. | grep over repo |
| Universes | U20 (entry 20/exit 25), U50 (50/60), U80 (80/95), U100 (100/120); monthly; listing age ≥ 180 d; ADV30 with min 15 obs | `crypto_universe/config.py`, `universe.py::compute_adv`; paper §3.2 Table 1 |
| Feature store | 51 columns = 2 IDs + 49 feature columns (9 raw kline fields + 40 engineered) | parquet schema of a feature-store file; paper §3.4 says 49 base features |
| Feature families | candle geometry, returns, volume/liquidity (VWAP, ADV), order flow (taker buy/sell, imbalance), trade activity, volatility | `feature_engineering/price_volume.py` |
| Matrix cache | 209 files = 34 features × 6 aggregations (last/mean/max/min/sum/std) at 1h + `open__1h__first` + 4 membership masks | `ls data/cache/matrix`; paper §3.4 "209 cached matrix files" |
| Data volume | raw 5.9 GB, feature store 39 GB, matrix cache 18 GB (~68 GB total with other data) | `du -sh`; CLAUDE.md |
| Split | warm-up 2021; IS 2022-01-01 → 2026-03-31 (37,201 h); test 2026-04-01 → 2026-09-29 (4,345 h) | paper §3.3 |
| Operators | 52 registered (15 math, 8 cross-sectional, 16 time-series, 6 statistical, 7 logical); 41 in default search | `docs/QuantCard_Architecture_and_Usage.md` §1.4, §3.6; paper §4.2 |
| Windows | {2,3,5,8,12,24,48,72,120,240} | paper §4.1 |
| Search fitness | |mean rank IC| ≥ 0.005, ≥ 500 obs; sign flip | paper §4.3 |
| GA | warm start K×N=160 → N=40; same-depth crossover; parent-only replacement; PCA-QD reject at |corr| ≥ 0.90 | paper §4.4 |
| Mining runs | 64 runs (16 seeds × 4 universes); 79,518 proposed; 1,992 accepted; 1,757 unique per universe; 1,477 distinct; 479 retained memberships (87/121/134/137); 439 distinct | paper §5.1 |
| Pool aggregation | descending IS Sharpe, |sim| < 0.70; 29,228 intra-universe pairs checked | paper §5.1–5.2 |
| Qualification | IC ≥ 0.01 (≥500 obs); |SR| ≥ 1.0, |QF| ≥ 0.30, turnover ≤ 2.0, MaxDD ≤ 0.50, corr ≤ 0.70; top-60 prefix cap; 15 per universe → 60 instances (57 distinct) | paper §5.3 |
| Position mapping | demean + unit gross; shift(1) once | paper §6.1; `evaluation/backtest.py::_pnl_from_weights` |
| MVO | max-Sharpe, Σa=1, 0 ≤ a ≤ 0.25, trailing 720 h, Ledoit–Wolf (spherical target), eigen floor 1e-8, rebalance 168 h, EW fallback, SLSQP | paper §6.4; `quantcard/evaluation/mvo.py::MVOConfig` |
| Costs | per-bar cost = turnover × bps / 2e4; 0/3/6 bps; realistic model adds fees, spread, sqrt impact, funding | paper §6.6; `evaluation/costs.py`; CLAUDE.md |
| Metrics | additive equity, Sharpe × √8760, MaxDD in capital units, turnover, N_eff | paper §6.7; `evaluation/metrics.py` |
| Tests (05) | 997 collected | `pytest --collect-only -q` on 2026-11-27 |
| Test files (06) | 12 `test_*.py` | `find` |
| Paper trading | 32 shadow books; 4 executed books (Universe{20,50,80,100}_testnet / Alpha Pool / EW), 3,750 USDT each; live_start 2026-11-01; hourly at minute 01 UTC; dashboard port 8730 tailnet-only | `quantcard/live/config.py`; `deploy/README.md`; CLAUDE.md |
| Pre-trade risk | max_gross 1.05, max order notional 2,500 USDT (clip), max leverage 4×, drawdown halt 25 %, symbol coverage ≥ 90 %, KILL file, testnet-only broker | `quantcard/live/config.py`, `risk.py`, `broker.py` |
| H&S detector origin | `neurotrader888/TechnicalAnalysisAutomation`, MIT 2023, commits 2023-03 → 2023-04 | `06_PATTCARDS/LICENSE`, git log |
| Team commits on 06 | 2026-10-16, 2026-10-18 + untracked `experiments/` | git log; PHASE_0 report |
| Detector | `find_hs_patterns(order=6)`, 5 extrema, neckline, breakout on close; TP in log space | FINAL_RESEARCH_REPORT §3.1; final_validation_report P1-2 |
| Execution rules | entry next bar, stop priority intrabar, gap fills at open, timeout = head width, 6 bps RT; financing 0–15 % APR scenarios | FINAL_RESEARCH_REPORT §3.2; PHASE_5 report |
| Remediation phases | 0 freeze, 1 timing, 2 IS/test split, 3 OHLC intrabar, 4 portfolio accounting, 5 financing | `experiments/hns_remediation/PHASE_*` |
| CNN input | 7 channels × 64 bars ending at breakout bar; normalised to close[t]; clip ±2 price, ±4 volume | FINAL_RESEARCH_REPORT §4.1; final_validation P1-4 |
| CNN architecture (as built) | 3 Conv1d blocks 32→64→128 (k 5,5,3), BN, LeakyReLU(0.1), MaxPool, dropout 0.25, AdaptiveAvgPool, FC 128→32→1 | `branch_a_detector_cnn/src/model.py` (FINAL_RESEARCH_REPORT ASCII diagram is outdated) |
| CNN params | 40,545 trainable (verified by hand from model.py) | model.py; final_validation P1-1 |
| Label | 1 if net return after 6 bps > 0 | `shared/dataset_builder.py:128` |
| Training | AdamW lr 3e-4, wd 1e-4, batch 64, ≤ 40 epochs, patience 15, BCE pos_weight 1.2883, cosine T=30, checkpoint by val PR-AUC with σ ≥ 0.015 and positive separation | `train_config_lr3e-4.json`; FINAL_RESEARCH_REPORT §4.2 |
| Threshold | τ* = 0.5259 (≥ 50 % val coverage), locked 2026-10-17 18:44 UTC | `locked_filter_config.json` |
| CNN splits | train 2022–2024 (1,119), val 2025-01 → 2026-03 (464), holdout 2026-04 → 2026-09 (176); boundary trades purged | FINAL_RESEARCH_REPORT §5 |
| Seeds | 42 + 43–46 checkpoints | `branch_a_v2/checkpoints/` |
| Outcome | Not statistically confirmed; multi-seed unstable. **Numbers differ between reports** (progress report vs FINAL_RESEARCH_REPORT vs final_validation_report) — D1 cites no CNN performance figures, only the conclusion. | listed reports |

---

## Version 2.0 (2026-12-04) — ISO/IEC/IEEE 42010 rewrite, LaTeX/PDF

Source: `D1_Architecture_Report/latex/D1_System_Architecture_Report_ISO42010.tex` (figures from
`latex/make_figures_42010.py`); output PDF copied to the project root as
`[We iTech-Innovator - The Quant Cards] - D1 System Architecture Report (ISO 42010).pdf`.
Scope limited to section 2.2 "In scope" of v1.0. The rows above cite pre-consolidation paths; the
facts used in v2.0 were re-checked against the consolidated code:

| Fact | Value | Source (consolidated repo) |
|---|---|---|
| Tests | 1,001 collected (912 quantcards, of which 697 operators; 56 paper_trading; 22 pattcards; 11 layout) | `python -m pytest --collect-only -q`, 2026-12-04 |
| MVO settings | 720 h lookback, 168 h rebalance, eigen floor 1e-8, SLSQP maxiter 500, cap 0.25 | `quantcards/allocation/mvo.py::MVOConfig`, `paper_trading/config.py` (`mvo_max_weight`) |
| Paper-trading limits | max_gross 1.05, max_leverage 4.0, order clip 2,500 USDT, DD halt 0.25, coverage 0.9 | `paper_trading/config.py::PaperConfig` |
| Testnet-only broker | `NotTestnetError` for any non-testnet host | `paper_trading/broker.py` |
| Locked CNN | `branch_a_v2_lr3e-4_best.pt`, τ* = 0.525939404964447, locked 2026-10-17 18:44:28 UTC | `configs/pattcards/locked_filter_config.json` |
| CNN layers | Conv1d 7→32 (k5), 32→64 (k5) + maxpool, 64→128 (k3) + GAP, Linear 128→32→1, LeakyReLU, dropout | `pattcards/cnn/model.py` |
| Detector | upstream MIT files kept byte-identical; order 6, `early_find=False` | `pattcards/detector/upstream/`, `pattcards/detector/adapter.py` |
| Simulator | SL first on dual breach, gap fill at open, 6 bps round trip (no financing scenarios in current code) | `pattcards/simulator/trade_simulator.py::evaluate_ohlc_adverse_trades` |
| Package dependency rules | as in report Table 5.2 | `docs/architecture/system_architecture.md` §2, `tests/test_project_layout.py` |
| Split counts | train 1,119 / val 464 / holdout 176 | `docs/modules/pattcards_branch_a_v2.md` (from `artifacts/pattcards/dataset/dataset_manifest.json`) |
| Parity | 16/16 books `max_abs_diff = 0.0` | `docs/architecture/product_traceability_matrix.md` (PT) |
| Other numbers (79,518 / 1,992 / 1,757 / 479 / 60 alphas, data sizes, universes) | unchanged from v1.0 rows above | — |
