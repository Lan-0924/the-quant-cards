"""Independent invariant verification script for QuantCard alpha pools.

Verifies the mathematical invariant that no pair of retained alphas in a final
alpha pool has absolute pairwise correlation >= 0.70:
    max_{i < j} |rho(alpha_i, alpha_j)| < 0.70

Usage:
    python scripts/quantcards/verify_pool_invariant.py --universe Universe20
    python scripts/quantcards/verify_pool_invariant.py --all
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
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

from shared.paths import ALPHA_POOL_DIR  # noqa: E402
from quantcards.autoalpha import Executor, node_from_dict
from quantcards.autoalpha.ast_nodes import FeatureNode
from shared.data import MatrixStore
from quantcards.qualification.pool_aggregator import (
    DEFAULT_CORRELATION_THRESHOLD,
    fast_true_similarity,
)

UNIVERSE_MAPPING = {
    "Universe20": "Universe20_2021-2026",
    "Universe50": "Universe50_2021-2026",
    "Universe80": "Universe80_2021-2026",
    "Universe100": "Universe100_2021-2026",
}

def canonical_universe_name(u: str) -> str:
    return UNIVERSE_MAPPING.get(u, u)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("verify_invariant")


def verify_pool(
    short_uni: str,
    pool_dir: Path,
    threshold: float = DEFAULT_CORRELATION_THRESHOLD,
    train_start: str = "2022-01-01",
    train_end: str = "2026-03-31",
) -> dict[str, Any]:
    """Verify correlation invariant on a single universe alpha pool."""
    canonical_uni = canonical_universe_name(short_uni)
    pool_file = pool_dir / f"{short_uni}_pool" / "alpha_pool.json"

    if not pool_file.exists():
        logger.error("Pool file not found: %s", pool_file)
        return {"universe": short_uni, "status": "FILE_NOT_FOUND", "violations": -1}

    pool_data = json.loads(pool_file.read_text(encoding="utf-8"))
    retained_alphas = pool_data.get("alphas", [])
    n_alphas = len(retained_alphas)
    logger.info("Verifying %s: %d retained alphas in pool", short_uni, n_alphas)

    if n_alphas < 2:
        logger.info("%s: Trivial pool (count < 2), 0 pairs to check", short_uni)
        return {
            "universe": short_uni,
            "status": "PASS",
            "n_alphas": n_alphas,
            "n_pairs": 0,
            "max_abs_corr": 0.0,
            "violations": 0,
        }

    # Collect all needed features by walking AST nodes
    leaves: set[tuple[str, str]] = {("close", "last")}
    for a in retained_alphas:
        if "node" in a:
            try:
                node = node_from_dict(a["node"])
                for n in node.walk():
                    if isinstance(n, FeatureNode):
                        leaves.add((n.name, n.aggregation))
            except Exception as exc:
                logger.warning("Could not walk node for %s: %s", a.get("alpha_id"), exc)

    # Load matrices
    store = MatrixStore()
    matrices: dict[str, pd.DataFrame] = {}
    t0 = time.perf_counter()
    for feat, agg in leaves:
        key = f"{feat}:{agg}"
        matrices[key] = store.load_universe_matrix(
            feat, canonical_uni, freq="1h", method=agg, start=train_start, end=train_end
        )
    ref_key = "close:last" if "close:last" in matrices else next(iter(matrices))
    cols = matrices[ref_key].columns
    matrices = {k: v.reindex(columns=cols) for k, v in matrices.items()}
    logger.info("Loaded %d matrices for %s in %.2fs", len(matrices), short_uni, time.perf_counter() - t0)

    executor = Executor(matrices, validate=False)

    # Generate panels (multithreaded)
    from concurrent.futures import ThreadPoolExecutor

    t_eval = time.perf_counter()
    def eval_single(a: dict[str, Any]) -> tuple[str, np.ndarray]:
        node = node_from_dict(a["node"])
        sign = float(a.get("sign", 1.0))
        p = executor.evaluate(node) * sign
        return a["alpha_id"], p.to_numpy(dtype=np.float64)

    with ThreadPoolExecutor(max_workers=4) as p_pool:
        eval_results = list(p_pool.map(eval_single, retained_alphas))

    alpha_ids = [res[0] for res in eval_results]
    panels = [res[1] for res in eval_results]
    logger.info("Evaluated %d alpha panels in %.2fs", len(panels), time.perf_counter() - t_eval)

    # Recompute all pairwise correlations independently
    n_pairs = n_alphas * (n_alphas - 1) // 2
    logger.info("Computing all %d pairwise correlations (multithreaded)...", n_pairs)
    correlations: list[float] = []
    violations: list[dict[str, Any]] = []

    from concurrent.futures import ThreadPoolExecutor

    def compute_row(i: int) -> tuple[list[float], list[dict[str, Any]]]:
        row_corrs: list[float] = []
        row_viols: list[dict[str, Any]] = []
        for j in range(i + 1, n_alphas):
            rho = fast_true_similarity(panels[i], panels[j])
            row_corrs.append(rho)
            if abs(rho) >= threshold:
                row_viols.append({
                    "alpha_1": alpha_ids[i],
                    "alpha_2": alpha_ids[j],
                    "abs_corr": abs(rho),
                    "raw_corr": rho,
                })
        return row_corrs, row_viols

    t_corr = time.perf_counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(compute_row, range(n_alphas)))

    for row_corrs, row_viols in results:
        correlations.extend(row_corrs)
        violations.extend(row_viols)

    corr_arr = np.array(correlations)
    abs_corr = np.abs(corr_arr)
    max_abs_corr = float(np.max(abs_corr)) if len(abs_corr) > 0 else 0.0
    mean_abs_corr = float(np.mean(abs_corr)) if len(abs_corr) > 0 else 0.0
    median_abs_corr = float(np.median(abs_corr)) if len(abs_corr) > 0 else 0.0

    logger.info(
        "%s Pairwise Stats: Pairs=%d | Max |rho|=%.4f | Mean |rho|=%.4f | Median |rho|=%.4f | Violations=%d in %.2fs",
        short_uni,
        n_pairs,
        max_abs_corr,
        mean_abs_corr,
        median_abs_corr,
        len(violations),
        time.perf_counter() - t_corr,
    )

    status = "PASS" if len(violations) == 0 else "FAIL"
    return {
        "universe": short_uni,
        "status": status,
        "n_alphas": n_alphas,
        "n_pairs": n_pairs,
        "max_abs_corr": max_abs_corr,
        "mean_abs_corr": mean_abs_corr,
        "median_abs_corr": median_abs_corr,
        "violations_count": len(violations),
        "violations": violations,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify Alpha Pool Correlation Invariant")
    parser.add_argument("--universe", type=str, default="", help="Universe to verify (e.g. Universe20)")
    parser.add_argument("--all", action="store_true", help="Verify all 4 universes")
    parser.add_argument("--pool-dir", type=Path, default=ALPHA_POOL_DIR, help="Alpha pool root directory")
    parser.add_argument("--threshold", type=float, default=DEFAULT_CORRELATION_THRESHOLD, help="Max correlation threshold")
    args = parser.parse_args()

    universes = ["Universe20", "Universe50", "Universe80", "Universe100"] if args.all else [args.universe]
    results = {}
    any_failed = False

    for u in universes:
        if not u:
            continue
        res = verify_pool(u, args.pool_dir, threshold=args.threshold)
        results[u] = res
        if res.get("status") != "PASS":
            any_failed = True

    print("\n" + "=" * 60)
    print("INVARIANT VERIFICATION SUMMARY")
    print("=" * 60)
    for u, res in results.items():
        status = res.get("status", "UNKNOWN")
        max_c = res.get("max_abs_corr", 0.0)
        viols = res.get("violations_count", 0)
        pairs = res.get("n_pairs", 0)
        print(f"[{status}] {u:12s}: {res.get('n_alphas', 0)} alphas, {pairs} pairs, Max |rho|={max_c:.4f}, Violations={viols}")

    if any_failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
