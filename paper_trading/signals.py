"""Target weights for every book, built with the research portfolio code.

This mirrors ``scripts/quantcards/evaluate_mvo.py::evaluate_single_universe`` and
``scripts/quantcards/evaluate_realistic_costs.py::build_portfolios``. No execution lag is
applied here: the last weight row is the target for the next bar, and the single
``shift(1)`` stays in ``evaluation/backtest.py::_pnl_from_weights``.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from quantcards.autoalpha import Executor
from quantcards.autoalpha.ast_nodes import FeatureNode
from shared.data import MatrixStore
from quantcards.backtest import bar_returns_from_close
from quantcards.allocation.mvo import MVOConfig, build_mvo_ensemble_weights
from .config import book_key

logger = logging.getLogger(__name__)


def _pool_helpers():
    from quantcards.allocation.equal_weight import build_ensemble_weights
    from quantcards.qualification.pool_io import load_alpha_pool

    return build_ensemble_weights, load_alpha_pool


def pool_files(pool_dir: Path, universe: str) -> tuple[Path, Path]:
    folder = pool_dir / f"{universe}_pool"
    return folder / "alpha_pool.json", folder / "qualified_alphas.csv"


def pool_fingerprint(pool_dir: Path, universes: tuple[str, ...]) -> dict[str, str]:
    """SHA-256 of every pool file the books depend on."""
    out: dict[str, str] = {}
    for universe in universes:
        for path in pool_files(pool_dir, universe):
            out[f"{universe}/{path.name}"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


@dataclass
class UniversePool:
    universe: str
    matrix_universe: str
    candidates: list
    qualified_ids: list[str]
    leaves: set[tuple[str, str]]


def load_pool(pool_dir: Path, universe: str) -> UniversePool:
    _, load_alpha_pool = _pool_helpers()
    pool_file, qual_file = pool_files(pool_dir, universe)
    meta, candidates = load_alpha_pool(pool_file)
    qualified_ids = list(pd.read_csv(qual_file)["alpha_id"])
    leaves: set[tuple[str, str]] = {("close", "last")}
    for c in candidates:
        for node in c.node.walk():
            if isinstance(node, FeatureNode):
                leaves.add((node.name, node.aggregation))
    return UniversePool(
        universe=universe,
        matrix_universe=meta.get("universe") or f"{universe}_2021-2026",
        candidates=candidates,
        qualified_ids=qualified_ids,
        leaves=leaves,
    )


def required_leaves(pools: list[UniversePool]) -> set[tuple[str, str]]:
    """Every ``(feature, aggregation)`` any book or the cost model needs."""
    leaves: set[tuple[str, str]] = {("close", "last"), ("quote_volume", "sum")}
    for pool in pools:
        leaves |= pool.leaves
    return leaves


def _matrices(store: MatrixStore, pool: UniversePool, matrix_universe: str, start, end) -> dict[str, pd.DataFrame]:
    return {
        f"{feat}:{agg}": store.load_universe_matrix(feat, matrix_universe, freq="1h", method=agg, start=start, end=end)
        for feat, agg in sorted(pool.leaves)
    }


def build_universe_books(
    store: MatrixStore,
    pool: UniversePool,
    *,
    warmup_start: str | pd.Timestamp,
    eval_start: str | pd.Timestamp,
    end: str | pd.Timestamp | None,
    mvo_config: MVOConfig,
    matrix_universe: str | None = None,
    split_at_eval_start: bool = False,
    label: str | None = None,
) -> dict[str, pd.DataFrame]:
    """Target weights for the four books of one universe, indexed from ``eval_start``.

    Args:
        store: Matrix source (research ``MatrixStore`` or ``LiveMatrixStore``).
        pool: Loaded alpha pool for the universe.
        warmup_start: First bar of data. Operators and the MVO lookback warm up
            between this and ``eval_start``.
        eval_start: First bar for which weights are returned. Also anchors the
            MVO rebalance schedule.
        end: Last bar (inclusive), or ``None`` for all available data.
        mvo_config: MVO parameters.
        matrix_universe: Membership name; defaults to the pool's research name.
        label: Universe name used in the book keys; defaults to the pool's
            universe. Lets one alpha pool drive a differently-masked universe.
        split_at_eval_start: Reproduce the research protocol, where alphas are
            evaluated separately on the warm-up and evaluation windows so
            rolling operators restart at ``eval_start``. Live trading uses
            ``False``: one continuous window.
    """
    build_ensemble_weights, _ = _pool_helpers()
    label = label or pool.universe
    matrix_universe = matrix_universe or pool.matrix_universe
    by_id = {c.alpha_id: c for c in pool.candidates}
    qualified = [by_id[a] for a in pool.qualified_ids]

    if split_at_eval_start:
        eval_m = _matrices(store, pool, matrix_universe, eval_start, end)
        warm_m = _matrices(store, pool, matrix_universe, warmup_start, eval_start)
        cols = eval_m["close:last"].columns
        eval_m = {k: v.reindex(columns=cols) for k, v in eval_m.items()}
        warm_m = {k: v.reindex(columns=cols) for k, v in warm_m.items()}
        eval_exec, warm_exec = Executor(eval_m, validate=False), Executor(warm_m, validate=False)

        def panels_for(candidate) -> tuple[pd.DataFrame, pd.DataFrame]:
            oos = eval_exec.evaluate(candidate.node) * candidate.sign
            warm = warm_exec.evaluate(candidate.node) * candidate.sign
            return oos, pd.concat([warm.iloc[:-1], oos])

        close_eval = store.load_matrix("close", freq="1h", method="last", start=eval_start, end=end).reindex(columns=cols)
        close_warm = store.load_matrix("close", freq="1h", method="last", start=warmup_start, end=eval_start).reindex(columns=cols)
        full_returns = bar_returns_from_close(pd.concat([close_warm.iloc[:-1], close_eval]))
    else:
        full_m = _matrices(store, pool, matrix_universe, warmup_start, end)
        cols = full_m["close:last"].columns
        full_m = {k: v.reindex(columns=cols) for k, v in full_m.items()}
        full_exec = Executor(full_m, validate=False)
        tz = full_m["close:last"].index.tz
        eval_ts = pd.Timestamp(eval_start)
        eval_ts = eval_ts.tz_localize(tz) if eval_ts.tz is None and tz is not None else eval_ts

        def panels_for(candidate) -> tuple[pd.DataFrame, pd.DataFrame]:
            full = full_exec.evaluate(candidate.node) * candidate.sign
            return full.loc[full.index >= eval_ts], full

        close_full = store.load_matrix("close", freq="1h", method="last", start=warmup_start, end=end).reindex(columns=cols)
        full_returns = bar_returns_from_close(close_full)

    pool_eval, pool_full, pool_ids = [], [], []
    for c in pool.candidates:
        try:
            oos, full = panels_for(c)
        except Exception as exc:  # mirrors evaluate_mvo.py: a failing alpha is dropped
            logger.warning("panel evaluation failed for %s: %s", c.expression, exc)
            continue
        pool_eval.append(oos)
        pool_full.append(full)
        pool_ids.append(c.alpha_id)

    kept = set(pool_ids)
    qual_ids = [c.alpha_id for c in qualified if c.alpha_id in kept]
    position = {a: i for i, a in enumerate(pool_ids)}
    qual_eval = [pool_eval[position[a]] for a in qual_ids]
    qual_full = [pool_full[position[a]] for a in qual_ids]

    # Strings are passed through unchanged so slicing matches the research scripts.
    eval_start_str = eval_start if isinstance(eval_start, str) else str(eval_start)
    eval_end_str = end if end is None or isinstance(end, str) else str(end)
    books: dict[str, pd.DataFrame] = {}
    for alpha_set, eval_panels, full_panels, ids in (
        ("Alpha Pool", pool_eval, pool_full, pool_ids),
        ("Qualified Alphas", qual_eval, qual_full, qual_ids),
    ):
        ew = build_ensemble_weights(eval_panels)
        if ew is None:
            raise RuntimeError(f"{pool.universe} {alpha_set}: no alpha panels")
        books[book_key(label, alpha_set, "Equal Weight")] = ew
        mvo, _, _ = build_mvo_ensemble_weights(
            panels=full_panels,
            alpha_ids=ids,
            bar_returns=full_returns,
            config=mvo_config,
            eval_start=eval_start_str,
            eval_end=eval_end_str,
        )
        books[book_key(label, alpha_set, "MVO")] = mvo
    return books
