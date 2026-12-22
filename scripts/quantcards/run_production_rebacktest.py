"""Re-backtest all previously mined/saved alphas on the rebuilt production dataset (HIGH-05).

Evaluates every alpha in the 16 multi-universe alpha pools under the exact production
backtest contract (raw continuous returns, dynamic universe feature masking,
HIGH-02 missing-bar semantics, HIGH-03 transaction-cost semantics, and HIGH-01 numerical stability).
"""

from __future__ import annotations

import argparse
import gc
import json
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

# Allow `python scripts/<name>.py` from the repo root without an editable install.
import sys as _sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_REPO_ROOT))

from shared.paths import AUTOALPHA_RUNS_DIR, DATA_RESULTS_DIR  # noqa: E402
from quantcards.autoalpha import Executor, node_from_dict
from quantcards.autoalpha.ast_nodes import FeatureNode
from shared.data import MatrixStore, forward_returns
from quantcards.backtest import BacktestConfig, backtest_alpha, bar_returns_from_close

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s - %(message)s",
)
logger = logging.getLogger("rebacktest_pool")


def load_pool_inventory() -> list[dict[str, Any]]:
    """Scan artifacts/quantcards/autoalpha_runs and inventory all 641 alphas."""
    multi_dir = AUTOALPHA_RUNS_DIR
    pool_files = sorted(multi_dir.glob("seed*/alpha_pool.json"))
    logger.info("Found %d alpha_pool.json files in %s", len(pool_files), multi_dir)

    inventory: list[dict[str, Any]] = []

    for pool_path in pool_files:
        run_dir = pool_path.parent
        data = json.loads(pool_path.read_text(encoding="utf-8"))

        universe = data.get("universe")
        seed = data.get("seed")
        train_start = data.get("train_start", "2022-01-01")
        train_end = data.get("train_end", "2026-03-31")
        test_start = data.get("test_start", "2026-04-01")
        test_end = data.get("test_end", "2026-09-29")

        # Load qualified alphas CSV if present
        qual_path = run_dir / "qualified_alphas.csv"
        qual_map: dict[str, dict[str, Any]] = {}
        if qual_path.exists():
            try:
                df_q = pd.read_csv(qual_path)
                for _, row in df_q.iterrows():
                    qual_map[str(row["alpha_id"])] = row.to_dict()
            except Exception:
                pass

        # Load alpha_pool.csv if present
        pool_csv_path = run_dir / "alpha_pool.csv"
        pool_csv_map: dict[str, dict[str, Any]] = {}
        if pool_csv_path.exists():
            try:
                df_p = pd.read_csv(pool_csv_path)
                for _, row in df_p.iterrows():
                    pool_csv_map[str(row["alpha_id"])] = row.to_dict()
            except Exception:
                pass

        alphas = data.get("alphas", [])
        for a in alphas:
            alpha_id = str(a["alpha_id"])
            q_info = qual_map.get(alpha_id, {})
            p_info = pool_csv_map.get(alpha_id, {})

            old_is_qualified = alpha_id in qual_map
            old_is_sharpe = float(q_info.get("is_sharpe", float("nan")))
            old_oos_sharpe = float(q_info.get("oos_sharpe", float("nan")))
            old_oos_ic = float(q_info.get("oos_ic", float("nan")))
            old_turnover = float(q_info.get("turnover", float("nan")))
            old_max_drawdown = float(q_info.get("max_drawdown", float("nan")))

            inventory.append({
                "alpha_id": alpha_id,
                "source_pool": run_dir.name,
                "seed": seed,
                "universe": universe,
                "timeframe": "1h",
                "train_start": train_start,
                "train_end": train_end,
                "test_start": test_start,
                "test_end": test_end,
                "expression": a["expression"],
                "depth": int(a.get("depth", 1)),
                "sign": float(a.get("sign", 1.0)),
                "node_dict": a["node"],
                "features": a.get("features", []),
                # Historical metrics
                "old_is_ic": float(a.get("ic", p_info.get("ic", float("nan")))),
                "old_is_fitness": float(a.get("fitness", p_info.get("fitness", float("nan")))),
                "old_observations": int(a.get("observations", p_info.get("observations", 0))),
                "old_is_sharpe": old_is_sharpe,
                "old_oos_sharpe": old_oos_sharpe,
                "old_oos_ic": old_oos_ic,
                "old_turnover": old_turnover,
                "old_max_drawdown": old_max_drawdown,
                "old_is_qualified": old_is_qualified,
            })

    logger.info("Total alpha inventory loaded: %d alphas across %d pools", len(inventory), len(pool_files))
    return inventory


def evaluate_universe_batch(
    universe: str,
    alphas: list[dict[str, Any]],
    store: MatrixStore,
    cost_bps: float = 0.0,
) -> list[dict[str, Any]]:
    """Evaluate all alphas belonging to a universe in one batch, loading market matrices once."""
    if not alphas:
        return []

    train_start = alphas[0]["train_start"]
    train_end = alphas[0]["train_end"]
    test_start = alphas[0]["test_start"]
    test_end = alphas[0]["test_end"]

    logger.info("======================================================================")
    logger.info("PROCESSING UNIVERSE: %s (%d alphas)", universe, len(alphas))
    logger.info("IS: %s -> %s | Test Period: %s -> %s", train_start, train_end, test_start, test_end)
    logger.info("======================================================================")

    # 1. Discover all required (feature, aggregation) leaves for this universe
    leaves: set[tuple[str, str]] = {("close", "last")}
    reconstructed_nodes: list[tuple[dict[str, Any], Any]] = []

    for item in alphas:
        try:
            node = node_from_dict(item["node_dict"])
            reconstructed_nodes.append((item, node))
            for n in node.walk():
                if isinstance(n, FeatureNode):
                    leaves.add((n.name, n.aggregation))
        except Exception as exc:
            logger.error("Failed to reconstruct AST for %s: %s", item["alpha_id"], exc)
            item["evaluation_status"] = "FAILED"
            item["failure_reason"] = f"AST reconstruction error: {exc}"

    logger.info("Universe %s requires %d feature matrix leaves: %s", universe, len(leaves), sorted(leaves))

    # 2. Load universe-masked matrices for signal calculation
    t_load = time.perf_counter()
    train_matrices: dict[str, pd.DataFrame] = {}
    test_matrices: dict[str, pd.DataFrame] = {}

    for feat, agg in sorted(leaves):
        key = f"{feat}:{agg}"
        train_matrices[key] = store.load_universe_matrix(
            feat, universe, freq="1h", method=agg,
            start=train_start, end=train_end,
        )
        test_matrices[key] = store.load_universe_matrix(
            feat, universe, freq="1h", method=agg,
            start=test_start, end=test_end,
        )

    ref_key = "close:last" if "close:last" in train_matrices else next(iter(train_matrices))
    train_cols = train_matrices[ref_key].columns
    train_matrices = {k: v.reindex(columns=train_cols) for k, v in train_matrices.items()}

    test_ref_key = "close:last" if "close:last" in test_matrices else next(iter(test_matrices))
    test_cols = test_matrices[test_ref_key].columns
    test_matrices = {k: v.reindex(columns=test_cols) for k, v in test_matrices.items()}

    # 3. Load raw continuous close prices for market returns & forward returns (Universe / Return Separation)
    raw_close_train = store.load_matrix(
        "close", freq="1h", method="last",
        start=train_start, end=train_end,
    ).reindex(columns=train_cols)
    raw_close_test = store.load_matrix(
        "close", freq="1h", method="last",
        start=test_start, end=test_end,
    ).reindex(columns=test_cols)

    train_forward = forward_returns(raw_close_train, horizon=1)
    test_forward = forward_returns(raw_close_test, horizon=1)
    train_bar_returns = bar_returns_from_close(raw_close_train)
    test_bar_returns = bar_returns_from_close(raw_close_test)

    logger.info(
        "Loaded market matrices for %s in %.2fs. Train cols: %d, Test cols: %d",
        universe, time.perf_counter() - t_load, len(train_cols), len(test_cols),
    )

    is_executor = Executor(train_matrices, validate=False)
    oos_executor = Executor(test_matrices, validate=False)
    backtest_config = BacktestConfig(cost_bps=cost_bps)

    delisted_symbols = {"FTMUSDT", "MKRUSDT", "WAVESUSDT"}

    results: list[dict[str, Any]] = []

    t_eval_start = time.perf_counter()
    for i, (item, node) in enumerate(reconstructed_nodes, 1):
        alpha_id = item["alpha_id"]
        sign = item["sign"]
        expr = item["expression"]

        row = dict(item)
        # Drop raw node_dict from output row for clean serialization
        row.pop("node_dict", None)

        try:
            # Evaluate IS
            is_panel = is_executor.evaluate(node) * sign
            is_res = backtest_alpha(
                is_panel, train_bar_returns,
                config=backtest_config, forward_return=train_forward,
            )

            # Evaluate OOS
            oos_panel = oos_executor.evaluate(node) * sign
            oos_res = backtest_alpha(
                oos_panel, test_bar_returns,
                config=backtest_config, forward_return=test_forward,
            )

            # Extract IS metrics
            is_m = is_res.metrics
            row["new_is_sharpe"] = round(float(is_m.sharpe), 3) if np.isfinite(is_m.sharpe) else float("nan")
            row["new_is_ic"] = round(float(is_m.ic), 5) if np.isfinite(is_m.ic) else float("nan")
            row["new_is_ir"] = round(float(is_m.ir), 4) if np.isfinite(is_m.ir) else float("nan")
            row["new_is_cagr"] = round(float(is_m.cagr), 4) if np.isfinite(is_m.cagr) else float("nan")
            row["new_is_total_return"] = round(float(is_m.total_return), 4) if np.isfinite(is_m.total_return) else float("nan")
            row["new_is_turnover"] = round(float(is_m.turnover), 4) if np.isfinite(is_m.turnover) else float("nan")
            row["new_is_max_drawdown"] = round(float(is_m.max_drawdown), 4) if np.isfinite(is_m.max_drawdown) else float("nan")
            row["new_is_margin"] = round(float(is_m.margin), 2) if np.isfinite(is_m.margin) else float("nan")
            row["new_is_fitness"] = round(float(is_m.fitness), 3) if np.isfinite(is_m.fitness) else float("nan")
            row["new_is_volatility"] = round(float(is_m.volatility), 4) if np.isfinite(is_m.volatility) else float("nan")
            row["new_is_periods"] = int(is_m.periods)
            row["new_is_breadth"] = round(float(is_m.long_count + is_m.short_count), 2) if np.isfinite(is_m.long_count) else float("nan")

            # Extract OOS metrics
            oos_m = oos_res.metrics
            row["new_oos_sharpe"] = round(float(oos_m.sharpe), 3) if np.isfinite(oos_m.sharpe) else float("nan")
            row["new_oos_ic"] = round(float(oos_m.ic), 5) if np.isfinite(oos_m.ic) else float("nan")
            row["new_oos_ir"] = round(float(oos_m.ir), 4) if np.isfinite(oos_m.ir) else float("nan")
            row["new_oos_cagr"] = round(float(oos_m.cagr), 4) if np.isfinite(oos_m.cagr) else float("nan")
            row["new_oos_total_return"] = round(float(oos_m.total_return), 4) if np.isfinite(oos_m.total_return) else float("nan")
            row["new_oos_turnover"] = round(float(oos_m.turnover), 4) if np.isfinite(oos_m.turnover) else float("nan")
            row["new_oos_max_drawdown"] = round(float(oos_m.max_drawdown), 4) if np.isfinite(oos_m.max_drawdown) else float("nan")
            row["new_oos_margin"] = round(float(oos_m.margin), 2) if np.isfinite(oos_m.margin) else float("nan")
            row["new_oos_fitness"] = round(float(oos_m.fitness), 3) if np.isfinite(oos_m.fitness) else float("nan")
            row["new_oos_volatility"] = round(float(oos_m.volatility), 4) if np.isfinite(oos_m.volatility) else float("nan")
            row["new_oos_periods"] = int(oos_m.periods)
            row["new_oos_breadth"] = round(float(oos_m.long_count + oos_m.short_count), 2) if np.isfinite(oos_m.long_count) else float("nan")

            # Production Qualification Hurdle Checks:
            # 1. IC Filter: abs(IC) >= 0.01 and periods >= 500
            passed_ic = (abs(row["new_is_ic"]) >= 0.01) and (row["new_is_periods"] >= 500)
            # 2. Metric Filter: Sharpe >= 1.0, Turnover <= 2.0, Fitness >= 0.3, Max DD <= 0.50
            passed_metric = (
                (row["new_is_sharpe"] >= 1.0)
                and (row["new_is_turnover"] <= 2.0)
                and (row["new_is_fitness"] >= 0.3)
                and (row["new_is_max_drawdown"] <= 0.50)
            )
            new_is_qualified = bool(passed_ic and passed_metric)

            row["new_passed_ic_filter"] = passed_ic
            row["new_passed_metric_filter"] = passed_metric
            row["new_is_qualified"] = new_is_qualified

            # Qualification Transition
            old_q = bool(row["old_is_qualified"])
            if old_q and new_is_qualified:
                row["qualification_change"] = "PASS -> PASS"
            elif old_q and not new_is_qualified:
                row["qualification_change"] = "PASS -> FAIL"
            elif not old_q and new_is_qualified:
                row["qualification_change"] = "FAIL -> PASS"
            else:
                row["qualification_change"] = "FAIL -> FAIL"

            # Deltas
            row["delta_is_ic"] = round(row["new_is_ic"] - row["old_is_ic"], 5) if np.isfinite(row["old_is_ic"]) else float("nan")
            row["delta_is_fitness"] = round(row["new_is_fitness"] - row["old_is_fitness"], 3) if np.isfinite(row["old_is_fitness"]) else float("nan")
            row["delta_is_sharpe"] = round(row["new_is_sharpe"] - row["old_is_sharpe"], 3) if np.isfinite(row["old_is_sharpe"]) else float("nan")
            row["delta_oos_sharpe"] = round(row["new_oos_sharpe"] - row["old_oos_sharpe"], 3) if np.isfinite(row["old_oos_sharpe"]) else float("nan")
            row["delta_oos_ic"] = round(row["new_oos_ic"] - row["old_oos_ic"], 5) if np.isfinite(row["old_oos_ic"]) else float("nan")
            row["delta_turnover"] = round(row["new_oos_turnover"] - row["old_turnover"], 4) if np.isfinite(row["old_turnover"]) else float("nan")
            row["delta_max_drawdown"] = round(row["new_oos_max_drawdown"] - row["old_max_drawdown"], 4) if np.isfinite(row["old_max_drawdown"]) else float("nan")

            # Check sensitivity to delisted assets
            active_delisted_cols = [s for s in delisted_symbols if s in is_res.weights.columns]
            if active_delisted_cols:
                delisted_w = is_res.weights[active_delisted_cols].abs()
                max_w = float(delisted_w.max().max())
                traded_delisted = bool((delisted_w > 1e-6).any().any())
            else:
                max_w = 0.0
                traded_delisted = False

            row["traded_delisted_assets"] = traded_delisted
            row["max_delisted_abs_weight"] = round(max_w, 4)
            row["evaluation_status"] = "SUCCESS"
            row["failure_reason"] = ""

        except Exception as exc:
            logger.warning("[%d/%d] Evaluation failed for %s (%s): %s", i, len(reconstructed_nodes), alpha_id, expr, exc)
            row["evaluation_status"] = "FAILED"
            row["failure_reason"] = str(exc)
            row["new_is_sharpe"] = float("nan")
            row["new_oos_sharpe"] = float("nan")
            row["new_is_qualified"] = False
            row["qualification_change"] = "PASS -> FAIL" if row["old_is_qualified"] else "FAIL -> FAIL"

        results.append(row)
        if i % 25 == 0 or i == len(reconstructed_nodes):
            logger.info("[%s] Processed %d/%d alphas (%.1fs elapsed)", universe, i, len(reconstructed_nodes), time.perf_counter() - t_eval_start)

    del train_matrices, test_matrices, raw_close_train, raw_close_test
    gc.collect()
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cost-bps", type=float, default=0.0, help="Round-trip transaction costs in basis points.")
    args = parser.parse_args()

    t_all_start = time.perf_counter()
    logger.info("Starting Full Re-Backtest of Existing Alpha Pools...")

    inventory = load_pool_inventory()
    if not inventory:
        logger.error("No alphas found in inventory!")
        sys.exit(1)

    # Group inventory by universe
    by_universe: dict[str, list[dict[str, Any]]] = {}
    for item in inventory:
        u = item["universe"]
        by_universe.setdefault(u, []).append(item)

    store = MatrixStore()
    all_evaluated_rows: list[dict[str, Any]] = []

    universe_order = [
        "Universe20_2021-2026",
        "Universe50_2021-2026",
        "Universe80_2021-2026",
        "Universe100_2021-2026",
    ]

    for u in universe_order:
        if u not in by_universe:
            continue
        u_alphas = by_universe[u]
        u_results = evaluate_universe_batch(u, u_alphas, store, cost_bps=args.cost_bps)
        all_evaluated_rows.extend(u_results)

    df_all = pd.DataFrame(all_evaluated_rows)
    logger.info("Completed re-backtest of %d alphas in %.1fs", len(df_all), time.perf_counter() - t_all_start)

    # Persist results
    results_dir = DATA_RESULTS_DIR
    results_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    parquet_path = results_dir / f"rebacktest_existing_alpha_pool_{ts}.parquet"
    csv_path = results_dir / f"rebacktest_existing_alpha_pool_{ts}.csv"

    # Convert complex object columns (e.g. features list) to string for parquet serialization
    df_save = df_all.copy()
    if "features" in df_save.columns:
        df_save["features"] = df_save["features"].astype(str)

    df_save.to_parquet(parquet_path, index=False, compression="zstd")
    df_save.to_csv(csv_path, index=False)
    logger.info("Saved complete re-backtest results to:")
    logger.info("  Parquet: %s", parquet_path)
    logger.info("  CSV:     %s", csv_path)

    # Summary prints
    print("\n" + "=" * 70)
    print("RE-BACKTEST SUMMARY")
    print("=" * 70)
    print(f"Total Alphas Evaluated: {len(df_all)}")
    success_count = (df_all["evaluation_status"] == "SUCCESS").sum()
    failed_count = (df_all["evaluation_status"] == "FAILED").sum()
    print(f"Success: {success_count} | Failed: {failed_count}")
    print("\nQualification Transition Breakdown:")
    print(df_all["qualification_change"].value_counts().to_string())
    print("\nPerformance by Universe (Test Period Sharpe):")
    for u, grp in df_all.groupby("universe"):
        succ = grp[grp["evaluation_status"] == "SUCCESS"]
        print(f"  {u:22s} | N={len(grp)} | Mean Test Period Sharpe: {succ['new_oos_sharpe'].mean():.3f} | Median: {succ['new_oos_sharpe'].median():.3f} | Qualified: {succ['new_is_qualified'].sum()}")

    print("=" * 70)


if __name__ == "__main__":
    main()
