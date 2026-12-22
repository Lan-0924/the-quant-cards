"""Re-cost the published portfolios under an execution-realistic cost model.

For each universe this script rebuilds the same 4 portfolios the paper reports
(Alpha Pool / Qualified Alphas x Equal Weight / MVO) over the same test window.
Equal-weight target weights are rebuilt with the same functions
``scripts/quantcards/evaluate_mvo.py`` uses. MVO target weights are loaded unchanged from
``artifacts/quantcards/allocation/alpha_level_mvo_6bps/`` (the MVO optimiser does not use cost, so
those weights are cost-independent). Each portfolio is then backtested under:

* ``paper_6bps``: the published flat 6 bps round-trip model (reproduction check)
* ``taker_fee``: Binance VIP0 taker fee, 5 bps per side
* ``taker_fee_spread``: + estimated half-spread
* ``taker_fee_spread_impact``: + square-root market impact at the given capital
* ``realistic_taker``: + funding (headline scenario)
* ``realistic_taker_low_impact``: as above with impact coefficient Y=0.5
* ``maker_bound``: 2 bps maker fee + funding, no spread or impact (optimistic bound)
* ``stress``: taker fee, 2x spread, impact Y=1.5, funding

``realistic_taker`` is also swept over capital. Before any scenario runs, the
script asserts that the 0 and 6 bps flat results match
``artifacts/quantcards/allocation/alpha_level_mvo_6bps/consolidated_comparison_metrics.csv``.

Usage::

    python scripts/quantcards/evaluate_realistic_costs.py
    python scripts/quantcards/evaluate_realistic_costs.py --universes Universe50 --capital 1e6
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from shared.paths import ALPHA_POOL_DIR, RAW_DIR, MVO_6BPS_DIR, REALISTIC_COSTS_DIR  # noqa: E402
from quantcards.autoalpha import Executor  # noqa: E402
from quantcards.autoalpha.ast_nodes import FeatureNode  # noqa: E402
from shared.data import MatrixStore  # noqa: E402
from quantcards.backtest import BacktestConfig, backtest_portfolio, bar_returns_from_close  # noqa: E402
from quantcards.backtest.costs import CostModelConfig, funding_matrix, realistic_backtest  # noqa: E402
from scripts.quantcards.evaluate_alpha_pool import build_ensemble_weights, load_alpha_pool  # noqa: E402

logger = logging.getLogger("evaluate_realistic_costs")

UNIVERSES = ["Universe20", "Universe50", "Universe80", "Universe100"]
WARMUP_START = "2026-03-01"
TEST_START = "2026-04-01"
TEST_END = "2026-09-29"
POOL_DIR = ALPHA_POOL_DIR
MVO_DIR = MVO_6BPS_DIR
FUNDING_FILE = RAW_DIR / "funding_rates_2026-03-01_2026-09-30.parquet"

FEE_ONLY = dict(include_spread=False, include_impact=False, include_funding=False)


def scenarios(capital: float) -> dict[str, CostModelConfig]:
    base = CostModelConfig(capital_usd=capital)
    return {
        "paper_6bps": base.with_(fee_bps_per_side=3.0, **FEE_ONLY),
        "taker_fee": base.with_(fee_bps_per_side=5.0, **FEE_ONLY),
        "taker_fee_spread": base.with_(fee_bps_per_side=5.0, include_impact=False, include_funding=False),
        "taker_fee_spread_impact": base.with_(fee_bps_per_side=5.0, include_funding=False),
        "realistic_taker": base.with_(fee_bps_per_side=5.0),
        "realistic_taker_low_impact": base.with_(fee_bps_per_side=5.0, impact_coef=0.5),
        "maker_bound": base.with_(fee_bps_per_side=2.0, include_spread=False, include_impact=False),
        "stress": base.with_(fee_bps_per_side=5.0, spread_multiplier=2.0, impact_coef=1.5),
    }


def build_portfolios(universe: str, store: MatrixStore) -> tuple[dict[str, pd.DataFrame], pd.Index, str]:
    """Rebuild EW weights (same steps as evaluate_mvo.py) and load saved MVO weights."""
    pool_file = POOL_DIR / f"{universe}_pool" / "alpha_pool.json"
    qual_file = POOL_DIR / f"{universe}_pool" / "qualified_alphas.csv"
    pool_meta, pool_candidates = load_alpha_pool(pool_file)
    matrix_universe = pool_meta.get("universe") or f"{universe}_2021-2026"
    qual_ids = list(pd.read_csv(qual_file)["alpha_id"])
    cand_map = {c.alpha_id: c for c in pool_candidates}
    qual_candidates = [cand_map[a] for a in qual_ids]

    leaves: set[tuple[str, str]] = {("close", "last")}
    for c in pool_candidates:
        for n in c.node.walk():
            if isinstance(n, FeatureNode):
                leaves.add((n.name, n.aggregation))
    test_matrices = {
        f"{feat}:{agg}": store.load_universe_matrix(
            feat, matrix_universe, freq="1h", method=agg, start=TEST_START, end=TEST_END
        )
        for feat, agg in sorted(leaves)
    }
    ref_key = "close:last" if "close:last" in test_matrices else next(iter(test_matrices))
    test_cols = test_matrices[ref_key].columns
    test_matrices = {k: v.reindex(columns=test_cols) for k, v in test_matrices.items()}

    executor = Executor(test_matrices, validate=False)
    pool_panels, pool_ids = [], []
    for c in pool_candidates:
        try:
            pool_panels.append(executor.evaluate(c.node) * c.sign)
            pool_ids.append(c.alpha_id)
        except Exception as exc:  # mirrors evaluate_mvo.py
            logger.warning("Panel evaluation failed for %s: %s", c.expression, exc)
    qual_panels = [executor.evaluate(c.node) * c.sign for c in qual_candidates if c.alpha_id in pool_ids]

    weights = {
        "Alpha Pool|Equal Weight": build_ensemble_weights(pool_panels),
        "Qualified Alphas|Equal Weight": build_ensemble_weights(qual_panels),
        "Alpha Pool|MVO": pd.read_parquet(MVO_DIR / universe / "portfolio_target_weights_pool.parquet"),
        "Qualified Alphas|MVO": pd.read_parquet(MVO_DIR / universe / "portfolio_target_weights_qual.parquet"),
    }
    counts = {"Alpha Pool": len(pool_ids), "Qualified Alphas": len(qual_panels)}
    logger.info("%s: pool=%d qual=%d alphas, %d symbols", universe, counts["Alpha Pool"], counts["Qualified Alphas"], len(test_cols))
    return weights, test_cols, json.dumps(counts)


def market_inputs(store: MatrixStore, cols: pd.Index, funding_raw: pd.DataFrame):
    close_test = store.load_matrix("close", freq="1h", method="last", start=TEST_START, end=TEST_END).reindex(columns=cols)
    close_warm = store.load_matrix("close", freq="1h", method="last", start=WARMUP_START, end=TEST_START).reindex(columns=cols)
    test_returns = bar_returns_from_close(close_test)
    full_returns = bar_returns_from_close(pd.concat([close_warm.iloc[:-1], close_test]))
    qv = store.load_matrix("quote_volume", freq="1h", method="sum", start=WARMUP_START, end=TEST_END).reindex(columns=cols)
    fund = funding_matrix(funding_raw, test_returns.index, cols)
    return test_returns, full_returns, qv, fund


def check_reproduction(universe: str, key: str, weights: pd.DataFrame, rets: pd.DataFrame, ref: pd.DataFrame) -> dict:
    alpha_set, method = key.split("|")
    out = {}
    for cost in (0.0, 6.0):
        res = backtest_portfolio(weights, rets, config=BacktestConfig(cost_bps=cost))
        row = ref[(ref["Universe"] == universe) & (ref["Alpha Set"] == alpha_set) & (ref["Method"] == method) & (ref["Cost (bps)"] == cost)]
        assert len(row) == 1, (universe, key, cost)
        exp_sharpe, exp_ret = float(row["Net Sharpe"].iloc[0]), float(row["Net Return"].iloc[0])
        ok = abs(res.metrics.sharpe - exp_sharpe) < 1.5e-3 and abs(res.metrics.total_return - exp_ret) < 1.5e-4
        out[f"{cost:g}bps"] = {"sharpe": res.metrics.sharpe, "expected_sharpe": exp_sharpe, "net_return": res.metrics.total_return, "expected_return": exp_ret, "match": ok}
        if not ok:
            raise AssertionError(f"Reproduction failed for {universe} {key} @ {cost} bps: {out[f'{cost:g}bps']}")
    return out


def run(universes: list[str], capital: float, capital_sweep: list[float], out_dir: Path) -> pd.DataFrame:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "weights").mkdir(exist_ok=True)
    store = MatrixStore()
    ref = pd.read_csv(MVO_DIR / "consolidated_comparison_metrics.csv")
    funding_raw = pd.read_parquet(FUNDING_FILE).dropna(subset=["funding_time"])
    funded_symbols = set(funding_raw["symbol"].unique())

    rows, repro = [], {}
    for universe in universes:
        t0 = time.perf_counter()
        weights, cols, counts = build_portfolios(universe, store)
        rets, full_rets, qv, fund = market_inputs(store, cols, funding_raw)
        n_alphas = json.loads(counts)
        for key, w in weights.items():
            alpha_set, method = key.split("|")
            if method == "Equal Weight":
                w.to_parquet(out_dir / "weights" / f"{universe}_{alpha_set.replace(' ', '_')}_EW.parquet")
            repro[f"{universe}|{key}"] = check_reproduction(universe, key, w, rets, ref)

            held_symbols = [s for s in w.columns if (w[s].abs() > 1e-12).any()]
            unfunded = sorted(set(held_symbols) - funded_symbols)

            def record(scn: str, cfg: CostModelConfig) -> None:
                r = realistic_backtest(
                    w, rets, cost_config=cfg, quote_volume_1h=qv, funding_rates=fund, returns_history=full_rets
                )
                m, d = r.metrics, r.diagnostics
                rows.append({
                    "Universe": universe, "Alpha Set": alpha_set, "Method": method,
                    "Alpha Count": n_alphas[alpha_set], "Scenario": scn, "Capital (USD)": cfg.capital_usd,
                    "Fee (bps/side)": cfg.fee_bps_per_side,
                    "Net Sharpe": m.sharpe, "Net Return": m.total_return, "MaxDD": m.max_drawdown,
                    "Annual Vol": m.volatility, "Hourly Turnover": m.turnover,
                    "Gross Return": d["gross_return"], "Fee Cost": d["fee_total"], "Spread Cost": d["spread_total"],
                    "Impact Cost": d["impact_total"], "Funding PnL": d["funding_total"],
                    "Breakeven Fee (bps/side)": d["breakeven_fee_bps_per_side"],
                    "Participation Median": d.get("participation_median", np.nan),
                    "Participation P99": d.get("participation_p99", np.nan),
                    "Participation Max": d.get("participation_max", np.nan),
                    "Held Symbols Without Funding Data": len(unfunded),
                })

            for scn, cfg in scenarios(capital).items():
                record(scn, cfg)
            for cap in capital_sweep:
                if cap != capital:
                    record("realistic_taker", scenarios(cap)["realistic_taker"])
        logger.info("%s done in %.1fs", universe, time.perf_counter() - t0)

    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "realistic_cost_results.csv", index=False)
    (out_dir / "reproduction_check.json").write_text(json.dumps(repro, indent=2), encoding="utf-8")
    return df


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--universes", nargs="+", default=UNIVERSES)
    parser.add_argument("--capital", type=float, default=1_000_000.0, help="Book size for impact (USD).")
    parser.add_argument("--capital-sweep", type=float, nargs="*", default=[1e5, 1e6, 1e7, 5e7])
    parser.add_argument("--out-dir", default=str(REALISTIC_COSTS_DIR))
    args = parser.parse_args()
    df = run(args.universes, args.capital, args.capital_sweep, Path(args.out_dir))
    head = df[(df["Scenario"] == "realistic_taker") & (df["Capital (USD)"] == args.capital)]
    print(head[["Universe", "Alpha Set", "Method", "Net Sharpe", "Net Return", "Breakeven Fee (bps/side)"]].to_string(index=False))


if __name__ == "__main__":
    main()
