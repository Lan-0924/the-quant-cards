"""Run alpha search template across all 4 universes with the same seed and all aggregations.

Universes:
- Universe20_2021-2026
- Universe50_2021-2026
- Universe80_2021-2026
- Universe100_2021-2026

Aggregations: last, mean, max, min, sum, std.
"""
from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

_REPO_ROOT = Path(__file__).resolve().parents[2]  # project root
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from shared.paths import AUTOALPHA_RUNS_DIR  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("multi_universe")

UNIVERSES = [
    "Universe20_2021-2026",
    "Universe50_2021-2026",
    "Universe80_2021-2026",
    "Universe100_2021-2026",
]

DEFAULT_AGGREGATIONS = ["last", "mean", "max", "min", "sum", "std"]
DEFAULT_FEATURES = ["close", "volume", "dollar_volume", "taker_buy_ratio"]


def run_universe(
    universe: str,
    seed: int,
    features: list[str],
    aggregations: list[str],
    max_depth: int,
    population: int,
    generations: int,
    out_dir: Path,
    depth1_limit: int,
    train_start: str,
    train_end: str,
    test_start: str,
    test_end: str,
    max_genes_per_family: int = 10,
    evaluate: bool = False,
) -> dict[str, object]:
    logger.info("=" * 70)
    logger.info("STARTING ALPHA SEARCH FOR UNIVERSE: %s (Seed: %d)", universe, seed)
    logger.info("=" * 70)

    run_path = out_dir / f"seed{seed}_{universe}"
    funnel_path = run_path / "funnel.json"
    pool_path = run_path / "alpha_pool.csv"
    alphas_path = run_path / "qualified_alphas.csv"

    funnel = {}
    if funnel_path.exists():
        try:
            funnel = json.loads(funnel_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    if funnel_path.exists():
        logger.info("Universe %s search already completed! Loading existing run...", universe)
        if evaluate and (run_path / "alpha_pool.json").exists() and not (run_path / "comparison_metrics.csv").exists():
            logger.info("Running evaluation on existing Alpha Pool for %s...", universe)
            eval_proc = subprocess.run([
                sys.executable,
                "-u",
                str(_REPO_ROOT / "scripts" / "quantcards" / "evaluate_alpha_pool.py"),
                "--run-dir", str(run_path),
            ], capture_output=True, text=True)
            print(eval_proc.stdout)
            if eval_proc.stderr:
                print(eval_proc.stderr, file=sys.stderr)

        n_pool = funnel.get("accepted", 0)
        if pool_path.exists():
            try:
                n_pool = len(pd.read_csv(pool_path))
            except Exception:
                pass

        n_qualified = 0
        top_expr = "None"
        mean_is_sharpe = float("nan")
        mean_oos_sharpe = float("nan")
        if alphas_path.exists():
            df = pd.read_csv(alphas_path)
            n_qualified = len(df)
            if not df.empty:
                top_expr = df.iloc[0]["expression"]
                mean_is_sharpe = round(df["is_sharpe"].mean(), 2)
                mean_oos_sharpe = round(df["oos_sharpe"].mean(), 2)

        pool_oos_sharpe = float("nan")
        pool_oos_cagr = float("nan")
        pool_oos_max_dd = float("nan")
        comp_path = run_path / "comparison_metrics.csv"
        if comp_path.exists():
            try:
                comp_df = pd.read_csv(comp_path).set_index("metric")
                if "alpha_pool_portfolio_oos" in comp_df.columns:
                    col = comp_df["alpha_pool_portfolio_oos"]
                    pool_oos_sharpe = round(float(col.get("oos_sharpe", float("nan"))), 3)
                    pool_oos_cagr = round(float(col.get("oos_cagr", float("nan"))), 3)
                    pool_oos_max_dd = round(float(col.get("oos_max_drawdown", float("nan"))), 3)
            except Exception:
                pass

        runtime = 0.0
        log_file = out_dir / f"seed{seed}_{universe}.log"
        if log_file.exists():
            import re
            m = re.findall(r"total\s+(\d+(?:\.\d+)?)s", log_file.read_text(encoding="utf-8", errors="replace"))
            if m:
                runtime = float(m[-1])

        return {
            "universe": universe,
            "status": "SUCCESS",
            "runtime_s": round(runtime, 1),
            "proposed": funnel.get("proposed", 0),
            "evaluated": funnel.get("evaluated", 0),
            "pool_size": n_pool,
            "qualified": n_qualified if alphas_path.exists() else "N/A",
            "pool_oos_sharpe": pool_oos_sharpe,
            "pool_oos_cagr": pool_oos_cagr,
            "pool_oos_max_dd": pool_oos_max_dd,
            "mean_is_sharpe": mean_is_sharpe,
            "mean_oos_sharpe": mean_oos_sharpe,
            "top_alpha": top_expr,
        }

    t0 = time.perf_counter()

    cmd = [
        sys.executable,
        "-u",
        str(_REPO_ROOT / "scripts" / "quantcards" / "run_alpha_search.py"),
        "--universe", universe,
        "--seed", str(seed),
        "--features", *features,
        "--aggregations", *aggregations,
        "--max-depth", str(max_depth),
        "--population", str(population),
        "--generations", str(generations),
        "--depth1-limit", str(depth1_limit),
        "--max-genes-per-family", str(max_genes_per_family),
        "--train-start", train_start,
        "--train-end", train_end,
        "--test-start", test_start,
        "--test-end", test_end,
        "--out", str(out_dir),
    ]

    log_file = out_dir / f"seed{seed}_{universe}.log"
    logger.info("Universe %s running -> logging to %s", universe, log_file)
    with open(log_file, "w", encoding="utf-8") as lf:
        proc = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT, text=True)
    runtime = time.perf_counter() - t0

    if proc.returncode != 0:
        logger.error("Universe %s failed with code %d. See %s", universe, proc.returncode, log_file)
        if log_file.exists():
            print(f"--- TAIL OF {log_file.name} ---")
            lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
            print("\n".join(lines[-25:]))
        return {
            "universe": universe,
            "status": f"FAILED (code {proc.returncode})",
            "runtime_s": round(runtime, 1),
            "accepted": 0,
            "qualified": 0,
        }

    logger.info("Universe %s search completed in %.1fs", universe, runtime)

    run_path = out_dir / f"seed{seed}_{universe}"
    funnel_path = run_path / "funnel.json"
    pool_path = run_path / "alpha_pool.csv"
    alphas_path = run_path / "qualified_alphas.csv"

    if evaluate and (run_path / "alpha_pool.json").exists():
        logger.info("Running evaluation on Alpha Pool for %s...", universe)
        with open(log_file, "a", encoding="utf-8") as lf:
            eval_proc = subprocess.run([
                sys.executable,
                "-u",
                str(_REPO_ROOT / "scripts" / "quantcards" / "evaluate_alpha_pool.py"),
                "--run-dir", str(run_path),
            ], stdout=lf, stderr=subprocess.STDOUT, text=True)
        if eval_proc.returncode != 0:
            logger.error("Evaluation for %s failed with code %d", universe, eval_proc.returncode)
        else:
            logger.info("Evaluation for %s completed successfully", universe)

    funnel = {}
    if funnel_path.exists():
        funnel = json.loads(funnel_path.read_text(encoding="utf-8"))

    n_pool = funnel.get("accepted", 0)
    if pool_path.exists():
        try:
            n_pool = len(pd.read_csv(pool_path))
        except Exception:
            pass

    n_qualified = 0
    top_expr = "None"
    mean_is_sharpe = float("nan")
    mean_oos_sharpe = float("nan")

    if alphas_path.exists():
        df = pd.read_csv(alphas_path)
        n_qualified = len(df)
        if not df.empty:
            top_expr = df.iloc[0]["expression"]
            mean_is_sharpe = round(df["is_sharpe"].mean(), 2)
            mean_oos_sharpe = round(df["oos_sharpe"].mean(), 2)

    pool_oos_sharpe = float("nan")
    pool_oos_cagr = float("nan")
    pool_oos_max_dd = float("nan")
    comp_path = run_path / "comparison_metrics.csv"
    if comp_path.exists():
        try:
            comp_df = pd.read_csv(comp_path).set_index("metric")
            if "alpha_pool_portfolio_oos" in comp_df.columns:
                col = comp_df["alpha_pool_portfolio_oos"]
                pool_oos_sharpe = round(float(col.get("oos_sharpe", float("nan"))), 3)
                pool_oos_cagr = round(float(col.get("oos_cagr", float("nan"))), 3)
                pool_oos_max_dd = round(float(col.get("oos_max_drawdown", float("nan"))), 3)
        except Exception:
            pass

    return {
        "universe": universe,
        "status": "SUCCESS",
        "runtime_s": round(runtime, 1),
        "proposed": funnel.get("proposed", 0),
        "evaluated": funnel.get("evaluated", 0),
        "pool_size": n_pool,
        "qualified": n_qualified if alphas_path.exists() else "N/A",
        "pool_oos_sharpe": pool_oos_sharpe,
        "pool_oos_cagr": pool_oos_cagr,
        "pool_oos_max_dd": pool_oos_max_dd,
        "mean_is_sharpe": mean_is_sharpe,
        "mean_oos_sharpe": mean_oos_sharpe,
        "top_alpha": top_expr,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42, help="Random seed for all searches")
    parser.add_argument("--features", nargs="+", default=DEFAULT_FEATURES)
    parser.add_argument("--aggregations", nargs="+", default=DEFAULT_AGGREGATIONS)
    parser.add_argument("--max-depth", type=int, default=2)
    parser.add_argument("--population", type=int, default=20)
    parser.add_argument("--generations", type=int, default=4)
    parser.add_argument("--depth1-limit", type=int, default=6000)
    parser.add_argument("--train-start", default="2022-01-01")
    parser.add_argument("--train-end", default="2026-03-31")
    parser.add_argument("--test-start", default="2026-04-01")
    parser.add_argument("--test-end", default="2026-09-29")
    parser.add_argument("--out", default=str(AUTOALPHA_RUNS_DIR))
    parser.add_argument("--evaluate", action="store_true", help="Run downstream evaluation on each Alpha Pool")
    parser.add_argument("--max-genes-per-family", type=int, default=10, help="Maximum genes per feature family in gene pool")
    parser.add_argument("--jobs", type=int, default=1, help="Concurrent universes to run in parallel")
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    results = []
    total_start = time.perf_counter()

    if args.jobs > 1:
        from concurrent.futures import ThreadPoolExecutor
        logger.info("Executing alpha search across %d universes with %d parallel workers...", len(UNIVERSES), args.jobs)
        with ThreadPoolExecutor(max_workers=args.jobs) as executor:
            futures = [
                executor.submit(
                    run_universe,
                    universe=u,
                    seed=args.seed,
                    features=args.features,
                    aggregations=args.aggregations,
                    max_depth=args.max_depth,
                    population=args.population,
                    generations=args.generations,
                    out_dir=out_dir,
                    depth1_limit=args.depth1_limit,
                    train_start=args.train_start,
                    train_end=args.train_end,
                    test_start=args.test_start,
                    test_end=args.test_end,
                    max_genes_per_family=args.max_genes_per_family,
                    evaluate=args.evaluate,
                )
                for u in UNIVERSES
            ]
            results = [f.result() for f in futures]
    else:
        for universe in UNIVERSES:
            res = run_universe(
                universe=universe,
                seed=args.seed,
                features=args.features,
                aggregations=args.aggregations,
                max_depth=args.max_depth,
                population=args.population,
                generations=args.generations,
                out_dir=out_dir,
                depth1_limit=args.depth1_limit,
                train_start=args.train_start,
                train_end=args.train_end,
                test_start=args.test_start,
                test_end=args.test_end,
                max_genes_per_family=args.max_genes_per_family,
                evaluate=args.evaluate,
            )
            results.append(res)

    total_runtime = time.perf_counter() - total_start
    summary_df = pd.DataFrame(results)

    print("\n" + "=" * 80)
    print(f"MULTI-UNIVERSE SEARCH COMPLETE (Total Time: {total_runtime:.1f}s)")
    print("=" * 80)
    print(summary_df.to_string(index=False))
    print("=" * 80)

    summary_df.to_csv(out_dir / f"summary_seed{args.seed}.csv", index=False)
    logger.info("Summary saved -> %s", out_dir / f"summary_seed{args.seed}.csv")


if __name__ == "__main__":
    main()
