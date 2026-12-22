# The Quant Cards: do mined crypto alphas survive trading costs?

An end-to-end quantitative research system for **Binance USDT-M perpetual futures**. It collects
market data from 2021 to 2026, discovers trading signals automatically, builds portfolios from them,
charges realistic trading costs, and then runs the result live on a testnet.

**The short answer: mostly no.** Signals that look excellent in a frictionless backtest lose money
at a 6 basis-point round-trip cost. Of the 16 portfolio configurations tested at that cost, only
one kept a positive Sharpe ratio, and it was one of the simplest.

[Paper (PDF)](<Formulaic Alpha Mining and Transaction-Cost Evaluation in Cryptocurrency Markets.pdf>) ·
[Dataset](https://huggingface.co/datasets/Klein0924/crypto-alpha-research-data) ·
[Web studio](https://quant-cards-we-i-tech-innovators-20.vercel.app/) ·
[Final report (Vietnamese)](Bao_cao_tong_ket_de_tai.docx)

> **Tóm tắt tiếng Việt.** Đề tài sinh viên nghiên cứu khoa học của Trường Đại học Ngoại thương
> (chương trình We, i-Tech Innovators 2026). Hệ thống tự động khai phá tín hiệu giao dịch trên thị
> trường tiền mã hóa, phân bổ vốn, backtest có tính chi phí và giao dịch mô phỏng trên testnet. Kết
> luận chính: chi phí giao dịch quyết định kết quả nhiều hơn độ phức tạp của mô hình.

> **Research code, not investment advice.** Orders are only ever sent to the Binance *testnet*.
> Past or simulated performance says nothing certain about future returns.

## What the project does

The project studies two ways of generating trading signals, on shared data and over the same
six-month out-of-sample period (2026-04-01 to 2026-09-29).

| | Approach | Question |
|---|---|---|
| **QuantCards** | An evolutionary search writes thousands of formulas ("alphas") that rank coins by expected return. The survivors are combined into a portfolio. | Do automatically mined alphas survive transaction costs? |
| **PattCards** | An algorithm finds Head & Shoulders chart patterns, and a small neural network (1-D CNN) decides which ones to trade. | Does the CNN improve a classic chart-pattern rule? |

```mermaid
flowchart LR
    A[Binance<br/>5-minute candles] --> B[Clean data<br/>and point-in-time universes]
    B --> C[QuantCards<br/>evolutionary alpha search]
    B --> D[PattCards<br/>pattern detector + CNN filter]
    C --> E[Portfolio<br/>equal weight or MVO]
    E --> F[Backtest<br/>with trading costs]
    D --> G[Trade simulator<br/>with trading costs]
    F --> H[Paper trading<br/>on testnet]
```

The repository also contains the **Alpha Research Studio**, a web app for writing an alpha formula
and simulating it on the same engine.

## Results

### Mined alphas: costs reverse the ranking

64 searches accepted 1,992 candidate formulas. Removing duplicates and highly correlated formulas
left 479 across four coin universes (the top 20, 50, 80 and 100 coins by trading volume). The table shows the
out-of-sample Sharpe ratio with no costs and with a 6 bps round-trip cost:

| Universe | Alphas used | Equal weight<br/>0 bps | Equal weight<br/>6 bps | MVO<br/>0 bps | MVO<br/>6 bps |
|---|---|---:|---:|---:|---:|
| Top 20 | Full pool | 1.06 | −1.12 | 1.45 | −2.64 |
| Top 20 | Best 15 | 1.62 | −3.33 | 1.10 | −4.82 |
| **Top 50** | **Full pool** | 4.67 | **1.98** | 5.66 | −1.31 |
| Top 50 | Best 15 | 8.35 | −1.52 | 8.44 | −2.65 |
| Top 80 | Full pool | 2.43 | −0.18 | 5.40 | −3.57 |
| Top 80 | Best 15 | 7.37 | −4.07 | 8.40 | −5.01 |
| Top 100 | Full pool | 2.84 | −0.00 | 7.42 | −2.53 |
| Top 100 | Best 15 | 8.65 | −6.18 | 10.38 | −6.27 |

*"Best 15" is the subset that passed the in-sample quality screens. MVO is walk-forward
mean-variance optimisation. Source: `artifacts/quantcards/metrics_audit/standard_metrics.csv`.*

- **Broad beats selective.** After costs, the full pool beats the "best 15" in every comparison.
- **Simple beats optimised.** After costs, equal weighting beats MVO in every comparison.

![Universe50 equity and drawdown with and without costs](docs/research/papers/quantcards_paper/figures/mvo_equity_drawdown_u50_revised.png)

### Chart patterns: promising, not proven

The CNN filter raised the net Sharpe ratio at 6 bps from −0.47 to 0.85, but the improvement is **not
statistically significant** (p = 0.105 against random filtering). It also failed to repeat in four
of five training seeds.

### Paper trading: consistent with the backtest, higher fees

The equal-weight portfolios ran on the Binance testnet for 208 hours. As in the
backtest at 6 bps, only the Top 50 portfolio made money (+7.3%); the four together lost 7.1%. A
drawdown guard halted most trading for the last part of the run. Actual fees were 4.40 bps per side, above the 3 bps
assumed in the backtest.

### Known limitations

- There is a single six-month test period, and no multiple-testing correction across configurations.
- **PattCards data issue:** open, high, low and volume were loaded from the last 5-minute candle of
  each hour instead of the whole hour. Correcting the entry price alone lowers the CNN Sharpe ratio
  from 0.85 to 0.35, so treat all PattCards results as provisional. QuantCards is not affected.
- The flat-cost model ignores market impact, slippage, margin and liquidation.

The paper and section 3.7 of the final report discuss these in full.

## Quick start

You need Python 3.11 or newer (developed on 3.12, Windows 11). The commands below are for
PowerShell; on Linux or macOS, activate with `source .venv/bin/activate`.

```powershell
git clone https://github.com/Lan-0924/the-quant-cards.git
cd the-quant-cards
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -e . --no-deps
```

**Without the dataset** you can read the stored results in `artifacts/` and run the tests. One test
needs the full dataset, so skip it:

```powershell
python -m pytest -k "not test_g_production_universe50"
```

**With the dataset** you can rerun the research. Download it into `research_data/` (about 48 GB), then
build the matrix cache that the research code reads:

```powershell
pip install huggingface_hub
hf download Klein0924/crypto-alpha-research-data --repo-type dataset --local-dir research_data --exclude README.md
python scripts/data/build_matrix_cache.py --all --freq 1h
python scripts/data/cache_aggregations.py
```

For example, this compares equal weighting with MVO at 6 bps on the Top 20 universe:

```powershell
python scripts/quantcards/evaluate_mvo.py --universe Universe20 --cost-bps 6 --out-dir ../quantcards_scratch/mvo
```

> Many scripts write to `artifacts/` by default and would overwrite the published results. Pass
> `--out-dir`, or set `QUANT_ARTIFACTS_DIR` to a copy. The
> [execution guide](docs/usage/execution_guide.md) covers every command.

## Repository layout

| Folder | Contents |
|---|---|
| `shared/` | Data download and cleaning, coin universes, features, performance metrics |
| `quantcards/` | Formula operators, evolutionary search, alpha screening, portfolio allocation, backtest |
| `pattcards/` | Head & Shoulders detector, trade simulator, CNN model and evaluation |
| `paper_trading/` | Hourly paper-trading service (testnet only) |
| `alpha_research_studio/` | Web app: Next.js frontend and FastAPI backend ([README](alpha_research_studio/README.md)) |
| `scripts/` | Command-line entry points for every step |
| `artifacts/` | Published results: alpha pools, search runs, CNN checkpoints, cost evaluations |
| `configs/`, `tests/` | Run configurations and the test suite |
| `docs/` | Architecture, module guides, specifications and paper sources |

## Learn more

- [System architecture](docs/architecture/system_architecture.md)
- Module guides: [data](docs/modules/shared_data_foundation.md) ·
  [QuantCards](docs/modules/quantcards.md) · [PattCards](docs/modules/pattcards_branch_a_v2.md) ·
  [paper trading](docs/modules/paper_trading.md) · [metrics](docs/modules/shared_metrics.md)
- Specifications: [the 52 formula operators](docs/specs/operator_library_spec.md) ·
  [metric definitions](docs/specs/metrics_definitions_and_methodology.md)
- [Where each project deliverable lives](docs/architecture/product_traceability_matrix.md)

## Team and citation

A student research project at Foreign Trade University, Hanoi (We, i-Tech Innovators 2026), by
Nguyen Anh Dung (lead), Nguyen Sy Bach, Dang Cong Minh and Vu Duc Hoc, with Tran Hoang Phi
(WorldQuant) and Nguyen Van Tang (Foreign Trade University) as co-authors of the paper.

> Nguyen Anh Dung, Nguyen Sy Bach, Dang Cong Minh, Vu Duc Hoc, Tran Hoang Phi, Nguyen Van Tang.
> *Formulaic Alpha Mining and Transaction-Cost Evaluation in Cryptocurrency Markets.*
> Accepted at the BUV ICCIT International Conference 2026.

## Credits and licence

- The alpha search adapts the hierarchical evolutionary method of
  [AutoAlpha](https://arxiv.org/abs/2002.08245) (Zhang et al., 2020).
- The Head & Shoulders detector in `pattcards/detector/upstream/` comes unchanged from
  [neurotrader888/TechnicalAnalysisAutomation](https://github.com/neurotrader888/TechnicalAnalysisAutomation)
  under the MIT licence.
- The project's own code does not have a licence yet. Contact the authors before reusing it.
