"""Tests for architectural separation of AutoAlpha mining and downstream evaluation.

Verifies:
1. Alpha Pool serialization and deserialization via AST node_from_dict.
2. Separation of mining (run_alpha_search) from evaluation (evaluate_alpha_pool).
3. Qualified Alphas are a strict subset of Alpha Pool (Qualified Alpha ⊂ Alpha Pool).
4. Comparative metrics and ensemble portfolio generation.
5. Deterministic regression of AutoAlpha mining logic under identical seed.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd
import pytest

from quantcards.autoalpha import (
    AutoAlpha,
    AutoAlphaConfig,
    Candidate,
    ConstantNode,
    Executor,
    FeatureNode,
    OperatorNode,
    SearchSpace,
    node_from_dict,
)
from shared.data import forward_returns
from quantcards.backtest import BacktestConfig, bar_returns_from_close
from quantcards.qualification import ICFilterConfig, MetricFilterConfig
from scripts.quantcards.evaluate_alpha_pool import (
    build_ensemble_weights,
    evaluate_pool,
    load_alpha_pool,
)


def _synthetic_matrices(
    n_bars: int = 120, n_symbols: int = 5, seed: int = 42
) -> dict[str, pd.DataFrame]:
    """Generate minimal synthetic matrices for fast testing."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2024-01-01", periods=n_bars, freq="1h")
    symbols = [f"SYM{i}" for i in range(n_symbols)]

    # Random walk prices
    log_returns = rng.normal(0.0005, 0.02, size=(n_bars, n_symbols))
    prices = 100.0 * np.exp(np.cumsum(log_returns, axis=0))
    close = pd.DataFrame(prices, index=dates, columns=symbols)

    volume = pd.DataFrame(
        rng.uniform(1000, 5000, size=(n_bars, n_symbols)),
        index=dates,
        columns=symbols,
    )
    dollar_volume = close * volume
    taker_buy_ratio = pd.DataFrame(
        rng.uniform(0.3, 0.7, size=(n_bars, n_symbols)),
        index=dates,
        columns=symbols,
    )

    return {
        "close": close,
        "volume": volume,
        "dollar_volume": dollar_volume,
        "taker_buy_ratio": taker_buy_ratio,
    }


def test_ast_node_serialization_round_trip():
    """Verify AST nodes serialize to dict and reconstruct losslessly."""
    # Build tree: ts_corr(close, volume, 10)
    leaf1 = FeatureNode("close", "last")
    leaf2 = FeatureNode("volume", "sum")
    tree = OperatorNode("ts_corr", (leaf1, leaf2), (("window", 10),))

    serialized = tree.to_dict()
    assert serialized["type"] == "operator"
    assert serialized["op"] == "ts_corr"
    assert len(serialized["operands"]) == 2

    reconstructed = node_from_dict(serialized)
    assert reconstructed.to_string() == tree.to_string()
    assert reconstructed.alpha_id() == tree.alpha_id()
    assert reconstructed.depth == tree.depth
    assert reconstructed.lookback == tree.lookback
    assert reconstructed.features() == tree.features()


def test_load_alpha_pool_json(tmp_path: Path):
    """Verify load_alpha_pool correctly reconstructs Candidates from alpha_pool.json."""
    leaf = FeatureNode("close", "last")
    op = OperatorNode("ts_delta", (leaf,), (("window", 5),))

    pool_data = {
        "universe": "TestUniverse",
        "seed": 42,
        "train_start": "2024-01-01",
        "train_end": "2024-01-03",
        "test_start": "2024-01-04",
        "test_end": "2024-01-05",
        "count": 1,
        "alphas": [
            {
                "alpha_id": op.alpha_id(),
                "expression": op.to_string(),
                "sign": -1.0,
                "depth": op.depth,
                "fitness": 0.085,
                "ic": -0.085,
                "ic_ir": 1.25,
                "t_stat": 3.45,
                "observations": 100,
                "node": op.to_dict(),
            }
        ],
    }

    pool_file = tmp_path / "alpha_pool.json"
    pool_file.write_text(json.dumps(pool_data), encoding="utf-8")

    meta, candidates = load_alpha_pool(pool_file)
    assert meta["universe"] == "TestUniverse"
    assert len(candidates) == 1

    cand = candidates[0]
    assert cand.alpha_id == op.alpha_id()
    assert cand.expression == op.to_string()
    assert cand.sign == -1.0
    assert cand.fitness == 0.085
    assert cand.ic == -0.085
    assert cand.node.to_string() == op.to_string()


def test_build_ensemble_weights():
    """Verify ensemble weights are dollar-neutral with unit gross exposure."""
    matrices = _synthetic_matrices(n_bars=30, n_symbols=4, seed=123)
    p1 = matrices["close"]
    p2 = matrices["volume"]

    weights = build_ensemble_weights([p1, p2])
    assert weights is not None
    assert weights.shape == (30, 4)

    # Unit gross exposure (sum of absolute weights ~ 1.0)
    gross = weights.abs().sum(axis=1)
    np.testing.assert_allclose(gross, 1.0, atol=1e-5)

    # Dollar neutrality (sum of weights ~ 0.0)
    net = weights.sum(axis=1)
    np.testing.assert_allclose(net, 0.0, atol=1e-5)

    # Empty list returns None
    assert build_ensemble_weights([]) is None


def test_autoalpha_mining_logic_regression_unchanged():
    """Verify AutoAlpha mining generates identical candidates with unchanged logic."""
    matrices = _synthetic_matrices(n_bars=80, n_symbols=4, seed=999)
    forward = forward_returns(matrices["close"], horizon=1)
    space = SearchSpace(
        features=("close", "volume"),
        aggregations=("last",),
        operators=("ts_delta", "ts_mean"),
    )

    config = AutoAlphaConfig(
        max_depth=1,
        population_size=10,
        generations=2,
        seed=42,
        min_observations=20,
    )

    executor1 = Executor(matrices, validate=False)
    engine1 = AutoAlpha(executor1, forward, space=space, config=config)
    accepted1 = engine1.run()

    executor2 = Executor(matrices, validate=False)
    engine2 = AutoAlpha(executor2, forward, space=space, config=config)
    accepted2 = engine2.run()

    assert len(accepted1) == len(accepted2)
    for c1, c2 in zip(accepted1, accepted2):
        assert c1.alpha_id == c2.alpha_id
        assert c1.expression == c2.expression
        assert np.isclose(c1.fitness, c2.fitness)
        assert c1.sign == c2.sign


def test_qualified_subset_of_alpha_pool(tmp_path: Path, monkeypatch):
    """Verify Qualified Alphas is a strict subset of Alpha Pool (Qualified ⊂ Pool)."""
    matrices = _synthetic_matrices(n_bars=100, n_symbols=4, seed=777)

    # Mock MatrixStore to return our synthetic matrices
    class MockMatrixStore:
        def __init__(self, config=None):
            pass

        def load_universe_matrix(self, feat, universe, freq="1h", method="last", start=None, end=None):
            key = feat if feat in matrices else "close"
            return matrices[key]

    import scripts.quantcards.evaluate_alpha_pool as eval_mod

    monkeypatch.setattr(eval_mod, "MatrixStore", MockMatrixStore)

    # Create 3 candidates
    leaf1 = FeatureNode("close", "last")
    leaf2 = FeatureNode("volume", "last")
    cand1 = OperatorNode("ts_delta", (leaf1,), (("window", 3),))
    cand2 = OperatorNode("ts_mean", (leaf1,), (("window", 5),))
    cand3 = OperatorNode("ts_corr", (leaf1, leaf2), (("window", 5),))

    pool_data = {
        "universe": "MockUniverse",
        "seed": 42,
        "train_start": "2024-01-01",
        "train_end": "2024-01-03",
        "test_start": "2024-01-04",
        "test_end": "2024-01-05",
        "count": 3,
        "alphas": [
            {
                "alpha_id": c.alpha_id(),
                "expression": c.to_string(),
                "sign": 1.0,
                "depth": c.depth,
                "fitness": 0.05 + 0.02 * i,
                "ic": 0.05 + 0.02 * i,
                "ic_ir": 1.0,
                "t_stat": 2.5,
                "observations": 80,
                "node": c.to_dict(),
            }
            for i, c in enumerate([cand1, cand2, cand3])
        ],
    }

    pool_file = tmp_path / "alpha_pool.json"
    pool_file.write_text(json.dumps(pool_data), encoding="utf-8")

    out_dir = tmp_path / "eval_out"
    eval_result = evaluate_pool(
        pool_path=pool_file,
        out_dir=out_dir,
        min_abs_ic=0.001,
        min_observations=10,
        min_sharpe=0.1,
        max_turnover=10.0,
        min_fitness=0.01,
        max_drawdown=1.0,
        top=10,
        skip_plot=False,
    )

    assert eval_result["pool_count"] == 3
    assert (out_dir / "qualified_alphas.csv").exists()
    assert (out_dir / "qualification_summary.json").exists()
    assert (out_dir / "comparison_metrics.csv").exists()
    assert (out_dir / "comparison_equity.png").exists()

    qual_df = pd.read_csv(out_dir / "qualified_alphas.csv")
    pool_ids = {c["alpha_id"] for c in pool_data["alphas"]}

    # INVARIANT: Qualified Alphas ⊂ Alpha Pool
    for qual_id in qual_df["alpha_id"]:
        assert qual_id in pool_ids

    # Comparison metrics table contains required comparison fields
    comp_df = pd.read_csv(out_dir / "comparison_metrics.csv")
    assert "metric" in comp_df.columns
    assert "alpha_pool_mean" in comp_df.columns
    assert "qualified_mean" in comp_df.columns
    assert "alpha_pool_portfolio_oos" in comp_df.columns
    assert "qualified_portfolio_oos" in comp_df.columns
