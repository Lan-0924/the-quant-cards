"""End-to-end AutoAlpha research run.

Wires the whole pipeline together::

    Feature Store -> wide matrices -> universe mask
        -> AutoAlpha hierarchical search (fitness = IC)
        -> IC filter -> single-alpha backtest -> metric filter
        -> qualified alphas + funnel report

Usage::

    python scripts/quantcards/run_alpha_search.py
    python scripts/quantcards/run_alpha_search.py --universe Universe50_2021-2026 --max-depth 3
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path

import numpy as np
import pandas as pd

# Allow `python scripts/<name>.py` from the repo root without an editable install.
import sys as _sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_REPO_ROOT))

from shared.paths import QUANTCARDS_ARTIFACTS  # noqa: E402
from quantcards.autoalpha import (
    DEFAULT_FEATURE_FAMILIES,
    AutoAlpha,
    AutoAlphaConfig,
    Executor,
    SearchSpace,
    true_similarity,
)
from shared.data import MatrixStore, forward_returns
from quantcards.backtest import BacktestConfig, backtest_alpha, bar_returns_from_close
from quantcards.qualification import (
    ICFilterConfig,
    MetricFilterConfig,
    ic_filter,
    metric_filter,
)

logger = logging.getLogger("alpha_search")

#: Expanded default features spanning multiple market dimensions:
#: price, volume, liquidity, trade activity, flow, microstructure, and volatility.
DEFAULT_FEATURES: tuple[str, ...] = (
    # Price
    "close",
    "high",
    # Volume / Liquidity
    "volume",
    "dollar_volume",
    # Trade activity
    "num_trades",
    # Flow / Taker
    "taker_buy_ratio",
    # Microstructure
    "order_imbalance",
    # Volatility / Range
    "true_range",
)

FEATURES: tuple[str, ...] = DEFAULT_FEATURES


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--universe", default="Universe50_2021-2026")
    parser.add_argument("--freq", default="1h")
    parser.add_argument("--train-start", default="2022-01-01")
    parser.add_argument("--train-end", default="2026-03-31")
    parser.add_argument("--test-start", default="2026-04-01")
    parser.add_argument("--test-end", default="2026-09-29")
    parser.add_argument("--max-depth", type=int, default=3)
    parser.add_argument("--population", type=int, default=30)
    parser.add_argument("--generations", type=int, default=8)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--top", type=int, default=15)
    parser.add_argument("--out", default=str(QUANTCARDS_ARTIFACTS / "autoalpha_single_runs"))
    parser.add_argument(
        "--features",
        nargs="+",
        default=list(DEFAULT_FEATURES),
        help="Features to include in search space",
    )
    parser.add_argument(
        "--aggregations",
        nargs="+",
        default=["last", "mean"],
        help="Aggregation methods for feature leaves",
    )
    parser.add_argument(
        "--max-genes-per-family",
        type=int,
        default=10,
        help="Maximum genes per feature family in gene pool (0 disables)",
    )
    parser.add_argument(
        "--depth1-limit",
        type=int,
        default=6000,
        help="Cap on depth-1 enumeration",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    started = time.perf_counter()
    store = MatrixStore()

    features = tuple(args.features)
    aggregations = tuple(args.aggregations)

    # Diagnostic logging: Feature vocabulary breakdown by family
    family_map = DEFAULT_FEATURE_FAMILIES
    vocab_by_family: dict[str, list[str]] = {}
    for f in features:
        fam = family_map.get(f, "other")
        vocab_by_family.setdefault(fam, []).append(f)

    logger.info("=" * 60)
    logger.info(
        "FEATURE VOCABULARY (%d features across %d families):",
        len(features),
        len(vocab_by_family),
    )
    for fam, feats in sorted(vocab_by_family.items()):
        logger.info("  %-15s: %s", fam, feats)
    logger.info("AGGREGATIONS: %s", list(aggregations))
    logger.info("=" * 60)

    # -- load train / test matrices ------------------------------------
    logger.info("loading features for %s", args.universe)
    train: dict[str, pd.DataFrame] = {}
    test: dict[str, pd.DataFrame] = {}
    for feature in features:
        for agg in aggregations:
            key = f"{feature}:{agg}"
            train[key] = store.load_universe_matrix(
                feature, args.universe, freq=args.freq, method=agg,
                start=args.train_start, end=args.train_end,
            )
            test[key] = store.load_universe_matrix(
                feature, args.universe, freq=args.freq, method=agg,
                start=args.test_start, end=args.test_end,
            )

    # Align feature matrices internally within each split (no cross-split intersection)
    ref_key = "close:last" if "close:last" in train else next(iter(train))
    train_cols = train[ref_key].columns
    train = {k: v.reindex(columns=train_cols) for k, v in train.items()}

    test_ref_key = "close:last" if "close:last" in test else next(iter(test))
    test_cols = test[test_ref_key].columns
    test = {k: v.reindex(columns=test_cols) for k, v in test.items()}

    logger.info("train %s, test %s", train[ref_key].shape, test[test_ref_key].shape)

    # Base price series for forward returns and bar returns.
    # Load raw continuous close prices so universe transitions do not create artificial
    # missing returns, multi-month gap jumps, or erased price continuity.
    if hasattr(store, "load_matrix"):
        raw_close_train = store.load_matrix(
            "close", freq=args.freq, method="last",
            start=args.train_start, end=args.train_end,
        ).reindex(columns=train_cols)
        raw_close_test = store.load_matrix(
            "close", freq=args.freq, method="last",
            start=args.test_start, end=args.test_end,
        ).reindex(columns=test_cols)
    else:
        raw_close_train = train["close:last"] if "close:last" in train else train[ref_key]
        raw_close_test = test["close:last"] if "close:last" in test else test[test_ref_key]

    train_forward = forward_returns(raw_close_train, 1)
    test_forward = forward_returns(raw_close_test, 1)
    test_bar_returns = bar_returns_from_close(raw_close_test)
    train_bar_returns = bar_returns_from_close(raw_close_train)

    # -- search --------------------------------------------------------
    space = SearchSpace.default(
        features, aggregations=aggregations, max_depth=args.max_depth
    )
    logger.info("=" * 60)
    logger.info("SEARCH SPACE:")
    logger.info("  features: %d", len(space.features))
    logger.info("  aggregations: %d %s", len(space.aggregations), space.aggregations)
    logger.info(
        "  operators: %d (%d unary, %d binary)",
        len(space.operators),
        len(space.unary_operators()),
        len(space.binary_operators()),
    )
    logger.info("=" * 60)

    max_family = args.max_genes_per_family if args.max_genes_per_family > 0 else None
    config = AutoAlphaConfig(
        max_depth=args.max_depth,
        population_size=args.population,
        generations=args.generations,
        seed=args.seed,
        min_fitness=0.005,
        min_observations=500,
        depth1_limit=args.depth1_limit,
        max_genes_per_family=max_family,
    )
    engine = AutoAlpha(
        Executor(train),
        train_forward,
        space,
        config,
        coverage_reference=train[ref_key],
    )
    accepted = engine.run()

    logger.info(
        "search done in %.0fs: %s",
        time.perf_counter() - started,
        json.dumps(engine.report.to_dict()),
    )
    out_dir = Path(args.out) / f"seed{args.seed}_{args.universe}"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "funnel.json").write_text(
        json.dumps(engine.report.to_dict(), indent=2), encoding="utf-8"
    )

    if not accepted:
        logger.warning("no alphas accepted; loosen thresholds or widen the space")
        pd.DataFrame().to_csv(out_dir / "alpha_pool.csv", index=False)
        (out_dir / "alpha_pool.json").write_text(
            json.dumps({"universe": args.universe, "seed": args.seed, "count": 0, "alphas": []}, indent=2),
            encoding="utf-8",
        )
        return

    # -- persist Alpha Pool --------------------------------------------

    pool_records = [
        {
            "alpha_id": candidate.alpha_id,
            "expression": candidate.expression,
            "sign": candidate.sign,
            "depth": candidate.node.depth,
            "fitness": round(candidate.fitness, 5),
            "ic": round(candidate.ic, 5),
            "ic_ir": round(candidate.ic_ir, 3) if np.isfinite(candidate.ic_ir) else float("nan"),
            "t_stat": round(candidate.t_stat, 2) if np.isfinite(candidate.t_stat) else float("nan"),
            "observations": candidate.observations,
            "features": list(candidate.node.features()),
        }
        for candidate in accepted
    ]
    pool_df = pd.DataFrame(pool_records)
    if not pool_df.empty:
        pool_df.to_csv(out_dir / "alpha_pool.csv", index=False)

    pool_json_data = {
        "universe": args.universe,
        "seed": args.seed,
        "train_start": args.train_start,
        "train_end": args.train_end,
        "test_start": args.test_start,
        "test_end": args.test_end,
        "count": len(accepted),
        "by_depth": dict(engine.report.by_depth),
        "alphas": [
            {
                **rec,
                "node": candidate.node.to_dict(),
            }
            for rec, candidate in zip(pool_records, accepted)
        ],
    }
    (out_dir / "alpha_pool.json").write_text(
        json.dumps(pool_json_data, indent=2), encoding="utf-8"
    )

    (out_dir / "funnel.json").write_text(
        json.dumps(engine.report.to_dict(), indent=2), encoding="utf-8"
    )

    print(f"\n=== ALPHA POOL ({len(accepted)} accepted alphas) ===")
    if not pool_df.empty:
        display_cols = ["depth", "fitness", "ic", "ic_ir", "t_stat", "expression"]
        print(pool_df[display_cols].head(min(20, len(pool_df))).to_string(index=False))
        if len(pool_df) > 20:
            print(f"... and {len(pool_df) - 20} more accepted alphas in Alpha Pool")
        print(
            f"\nMean fitness: {pool_df['fitness'].mean():.4f}  |  "
            f"Mean |IC|: {pool_df['ic'].abs().mean():.4f}"
        )
        print(f"Alphas by depth: {dict(engine.report.by_depth)}")

    print(f"\nfunnel: {json.dumps(engine.report.to_dict())}")
    print(f"Alpha Pool saved -> {out_dir / 'alpha_pool.csv'} and {out_dir / 'alpha_pool.json'}")
    print(f"artifacts -> {out_dir}")
    print(f"total {time.perf_counter() - started:.0f}s")


if __name__ == "__main__":
    main()

