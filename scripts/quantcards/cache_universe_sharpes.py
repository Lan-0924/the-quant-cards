"""Precompute and cache IS Sharpe ratios for Universe80 and Universe100 using multithreading."""

from __future__ import annotations

import json
import logging
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

repo_root = Path(__file__).resolve().parents[2]
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

import numpy as np

from shared.paths import ALPHA_POOL_DIR, AUTOALPHA_RUNS_DIR  # noqa: E402
from quantcards.autoalpha.ast_nodes import FeatureNode, node_from_dict
from scripts.quantcards.pool_aggregate import (
    UniverseEvaluator,
    canonical_universe_name,
    discover_mined_alphas,
    short_universe_name,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("cache_sharpes")


def precompute_sharpe(
    short_uni: str,
    raw_alphas: list[dict[str, Any]],
    cache_dir: Path,
    max_workers: int = 4,
    train_start: str = "2022-01-01",
    train_end: str = "2026-03-31",
) -> None:
    canonical_uni = canonical_universe_name(short_uni)
    cache_file = cache_dir / f"is_sharpe_{short_uni}.json"
    cache_dir.mkdir(parents=True, exist_ok=True)

    sharpe_cache: dict[str, float] = {}
    if cache_file.exists():
        try:
            sharpe_cache = json.loads(cache_file.read_text(encoding="utf-8"))
            logger.info("Loaded %d cached entries for %s", len(sharpe_cache), short_uni)
        except Exception:
            sharpe_cache = {}

    seen: set[str] = set()
    unique_raw: list[dict[str, Any]] = []
    for a in raw_alphas:
        key = a.get("expression") or a.get("alpha_id")
        if key not in seen:
            seen.add(key)
            unique_raw.append(a)

    leaves: set[tuple[str, str]] = {("close", "last")}
    valid_raw: list[dict[str, Any]] = []
    for a in unique_raw:
        if "node" not in a:
            continue
        try:
            node = node_from_dict(a["node"])
            for n in node.walk():
                if isinstance(n, FeatureNode):
                    leaves.add((n.name, n.aggregation))
            valid_raw.append(a)
        except Exception:
            pass

    to_eval = [a for a in valid_raw if str(a["alpha_id"]) not in sharpe_cache]
    logger.info(
        "%s: %d total valid candidates, %d already cached, %d to compute",
        short_uni,
        len(valid_raw),
        len(valid_raw) - len(to_eval),
        len(to_eval),
    )

    if not to_eval:
        logger.info("All candidates already cached for %s", short_uni)
        return

    evaluator = UniverseEvaluator(
        canonical_universe=canonical_uni,
        train_start=train_start,
        train_end=train_end,
    )
    evaluator.load_features(leaves)

    def _eval(a: dict[str, Any]) -> tuple[str, float]:
        alpha_id = str(a["alpha_id"])
        sign = float(a.get("sign", 1.0))
        try:
            sh, _ = evaluator.evaluate_candidate(a["node"], sign=sign)
            return alpha_id, round(float(sh), 4) if np.isfinite(sh) else float("nan")
        except Exception:
            return alpha_id, float("nan")

    t0 = time.perf_counter()
    logger.info("Starting multithreaded Sharpe evaluation (%d workers) for %s...", max_workers, short_uni)

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        for idx, (alpha_id, sh) in enumerate(pool.map(_eval, to_eval), 1):
            sharpe_cache[alpha_id] = sh
            if idx % 50 == 0 or idx == len(to_eval):
                logger.info(
                    "%s: Evaluated %d / %d candidates (%.1fs elapsed)...",
                    short_uni,
                    idx,
                    len(to_eval),
                    time.perf_counter() - t0,
                )
                cache_file.write_text(json.dumps(sharpe_cache, indent=2), encoding="utf-8")

    logger.info("%s: Precomputation finished in %.1fs", short_uni, time.perf_counter() - t0)


def main() -> None:
    cache_dir = ALPHA_POOL_DIR / "cache"
    discovered = discover_mined_alphas([AUTOALPHA_RUNS_DIR])

    for uni in ["Universe80", "Universe100"]:
        short_uni = short_universe_name(uni)
        if short_uni in discovered:
            precompute_sharpe(short_uni, discovered[short_uni], cache_dir, max_workers=4)


if __name__ == "__main__":
    main()
