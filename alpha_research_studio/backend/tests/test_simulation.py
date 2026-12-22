"""Simulation runner: hand-computed metrics, engine equivalence, determinism, series storage,
read-only data access and parity with QuantCard's stored pool results."""

from __future__ import annotations

import json
import math
import random
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from studio.errors import DataUnavailable
from studio.expression.validator import ValidationContext
from studio.quantcard.operators import operator_catalog
from studio.quantcard.provider import UNIVERSES, LoadedData
from studio.registry.service import declared_aggregations, validation_context
from studio.simulation import series
from studio.simulation.runner import SimulationError, run_simulation
from studio.simulation.settings import SimulationSettingsIn, period_bounds
from studio.simulation.synthetic import SyntheticProvider

from .conftest import data_available

REPO_ROOT = Path(__file__).resolve().parents[3]
needs_data = pytest.mark.skipif(not data_available(), reason="QuantCard dataset not available")


@pytest.fixture(scope="module")
def ctx() -> ValidationContext:
    declared = declared_aggregations()
    return ValidationContext(operators=operator_catalog(), fields=declared, declared=declared)


class TinyProvider:
    """Four assets, five hourly bars, hand-checkable."""

    name = "tiny"

    def __init__(self, signal: list[list[float]], returns: list[list[float]]):
        idx = pd.date_range("2024-01-01", periods=len(signal), freq="1h", tz="UTC")
        cols = pd.Index(["A", "B", "C", "D"])
        self.signal = pd.DataFrame(signal, index=idx, columns=cols, dtype="float64")
        self.returns = pd.DataFrame(returns, index=idx, columns=cols, dtype="float64")

    def load(self, leaves, universe, start, end):
        feats = {"close:last": self.signal * 0 + 1.0}
        for f, a in leaves:
            feats[f"{f}:{a}"] = self.signal
        return LoadedData(features=feats, bar_returns=self.returns, files=[])

    def fingerprint(self, files):
        return "tiny"


def test_hand_computed_metrics(ctx):
    # Signal ranks A<B<C<D every bar -> demeaned weights [-3,-1,1,3]/8 (unit gross).
    sig = [[1, 2, 3, 4]] * 5
    rets = [
        [0.00, 0.00, 0.00, 0.00],
        [-0.01, 0.00, 0.01, 0.02],
        [0.01, 0.00, 0.00, -0.01],
        [0.00, 0.01, 0.00, 0.03],
        [0.02, -0.02, 0.01, 0.00],
    ]
    p = TinyProvider(sig, rets)
    r = run_simulation("volume", universe="U20", start=None, end=None, cost_bps=0, provider=p, ctx=ctx)
    w = np.array([-3, -1, 1, 3]) / 8
    # Bar 0: no held position (lag 1) -> 0; bars 1..4 hold w.
    pnl = np.array([0.0] + [float(np.dot(w, rets[i])) for i in range(1, 5)])
    assert r.periods == 5
    assert r.sharpe == pytest.approx(pnl.mean() / pnl.std(ddof=1) * math.sqrt(8760))
    # Turnover: entry of sum|w| = 1 on bar 1, then 0 -> mean over 5 bars = 0.2
    assert r.turnover == pytest.approx(0.2)
    total = pnl.sum()
    assert r.fitness == pytest.approx(r.sharpe * math.sqrt(abs(total) / 0.2))
    eq = 1 + np.cumsum(pnl)
    assert list(r.equity.to_numpy()) == pytest.approx(list(eq))
    assert r.max_drawdown == pytest.approx(float((np.maximum.accumulate(eq) - eq).max()))

    # Costs: one entry leg of turnover 1 at 20 bps round trip costs 1 * 20/2e4 on bar 1.
    rc = run_simulation("volume", universe="U20", start=None, end=None, cost_bps=20, provider=p, ctx=ctx)
    assert rc.equity.iloc[-1] == pytest.approx(r.equity.iloc[-1] - 20 / 2e4)


def test_too_few_assets_or_invalid_expression(ctx):
    p = TinyProvider([[1, 2, 3, 4]] * 3, [[0, 0, 0, 0]] * 3)
    p.load_orig = p.load

    def narrow(leaves, universe, start, end):
        d = p.load_orig(leaves, universe, start, end)
        return LoadedData({k: v.iloc[:, :2] for k, v in d.features.items()}, d.bar_returns, [])

    p.load = narrow
    with pytest.raises(SimulationError) as exc:
        run_simulation("volume", universe="U20", start=None, end=None, cost_bps=0, provider=p, ctx=ctx)
    assert exc.value.code == "empty_universe"
    with pytest.raises(SimulationError) as exc:
        run_simulation("rank(", universe="U20", start=None, end=None, cost_bps=0, provider=SyntheticProvider(0), ctx=ctx)
    assert exc.value.code == "invalid_expression"


def test_runner_equals_direct_engine_call_and_is_deterministic(ctx):
    from quantcards.autoalpha.executor import Executor
    from quantcards.backtest.engine import BacktestConfig, backtest_alpha

    from studio.expression.validator import validate
    from studio.quantcard.nodes import to_quantcard

    lo, hi = period_bounds(date(2024, 1, 1), date(2024, 2, 29))
    prov = SyntheticProvider(0)
    expr = "ts_zscore(sub(rank(volume:sum), rank(close)), window=24)"
    r1 = run_simulation(expr, universe="U50", start=lo, end=hi, cost_bps=7.5, provider=prov, ctx=ctx)
    r2 = run_simulation(expr, universe="U50", start=lo, end=hi, cost_bps=7.5, provider=prov, ctx=ctx)
    assert (r1.sharpe, r1.turnover, r1.fitness, r1.max_drawdown) == (r2.sharpe, r2.turnover, r2.fitness, r2.max_drawdown)
    assert r1.equity.equals(r2.equity)

    node = to_quantcard(validate(expr, ctx).ast)
    data = prov.load({("volume", "sum")}, "U50", lo, hi)
    panel = Executor(data.features, validate=False).evaluate(node)
    ref = backtest_alpha(panel, data.bar_returns, config=BacktestConfig(periods_per_year=8760, execution_lag=1, cost_bps=7.5, min_names=3))
    assert r1.sharpe == ref.metrics.sharpe
    assert r1.turnover == ref.metrics.turnover
    assert r1.fitness == ref.metrics.fitness
    assert r1.max_drawdown == ref.metrics.max_drawdown


def test_series_round_trip_daily_and_drawdown(ctx):
    lo, hi = period_bounds(date(2024, 1, 1), date(2024, 1, 31))
    r = run_simulation("neg(ts_return(close, window=6))", universe="U20", start=lo, end=hi, cost_bps=0, provider=SyntheticProvider(0), ctx=ctx)
    blob = series.encode(r.equity, ["note"])
    t, v, meta = series.decode(blob)
    assert meta["notes"] == ["note"] and len(t) == len(r.equity) == 31 * 24
    assert t[1] - t[0] == 3600 and t[0] == int(pd.Timestamp("2024-01-01", tz="UTC").timestamp())
    np.testing.assert_allclose(v, r.equity.to_numpy(), rtol=0, atol=1e-6)
    assert series.drawdown(v).max() == pytest.approx(r.max_drawdown, abs=1e-6)
    dt, dv = series.downsample_daily(t, v)
    assert len(dt) == 31 and dv[-1] == v[-1] and (dt % 86400 == 23 * 3600).all()


def test_settings_validation():
    ok = SimulationSettingsIn(universes=["U100", "U20"], start=date(2022, 1, 1), end=date(2026, 3, 31), cost_bps=5)
    assert ok.universes == ["U20", "U100"]
    for bad in (
        dict(universes=["U30"], start=date(2022, 1, 1), end=date(2022, 3, 1)),
        dict(universes=["U20", "U20"], start=date(2022, 1, 1), end=date(2022, 3, 1)),
        dict(universes=["U20"], start=date(2021, 6, 30), end=date(2022, 3, 1)),
        dict(universes=["U20"], start=date(2022, 1, 1), end=date(2026, 9, 30)),
        dict(universes=["U20"], start=date(2022, 1, 1), end=date(2022, 1, 3)),
        dict(universes=["U20"], start=date(2022, 1, 1), end=date(2022, 3, 1), cost_bps=-1),
        dict(universes=["U20"], start=date(2022, 1, 1), end=date(2022, 3, 1), dataset="wq"),
        dict(universes=[], start=date(2022, 1, 1), end=date(2022, 3, 1)),
    ):
        with pytest.raises(ValueError):
            SimulationSettingsIn(**bad)
    lo, hi = period_bounds(date(2024, 1, 1), date(2024, 1, 2))
    assert (hi - lo).total_seconds() == 47 * 3600


# --------------------------------------------------------------------------------------------
# Real data (QuantCard matrix cache)
# --------------------------------------------------------------------------------------------


def _snapshot(directory: Path) -> dict[str, tuple[int, int]]:
    return {p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in directory.iterdir()}


@pytest.mark.data
@needs_data
def test_provider_is_read_only_and_matches_matrix_store():
    from shared.data.matrix import MatrixStore

    from studio.config import get_settings
    from studio.quantcard.provider import QuantCardProvider

    cache_dir = get_settings().matrix_cache_dir
    before = _snapshot(cache_dir)
    prov = QuantCardProvider()
    lo, hi = "2023-01-01", "2023-03-31"
    data = prov.load({("order_imbalance", "mean")}, "U50", lo, hi)
    original = MatrixStore().load_universe_matrix("order_imbalance", UNIVERSES["U50"], freq="1h", method="mean", start=lo, end=hi)
    assert data.features["order_imbalance:mean"].equals(original.reindex(columns=data.features["close:last"].columns))

    with pytest.raises(DataUnavailable):
        prov.load({("order_imbalance", "median")}, "U50", lo, hi)
    with pytest.raises(DataUnavailable):
        prov.store.monthly_membership("Universe999_2021-2026")
    assert _snapshot(cache_dir) == before, "the data cache directory changed"


def _pool() -> dict[str, list[dict]]:
    out = {}
    for u, stem in UNIVERSES.items():
        path = REPO_ROOT / "artifacts" / "quantcards" / "alpha_pool" / f"{stem.split('_')[0]}_pool" / "alpha_pool.json"
        if path.is_file():
            out[u] = json.loads(path.read_text(encoding="utf-8"))["alphas"]
    return out


@pytest.mark.data
@pytest.mark.slow
@needs_data
@pytest.mark.parametrize("universe", list(UNIVERSES))
def test_parity_with_stored_pool_sharpe(universe):
    """Reproduce QuantCard's stored in-sample Sharpe (pool_aggregate recipe, train window)."""
    from studio.quantcard.provider import QuantCardProvider

    pool = _pool().get(universe)
    if not pool:
        pytest.skip("pool artifact missing")
    rng = random.Random(f"parity-{universe}")
    sample = rng.sample(pool, 4)
    prov = QuantCardProvider()
    ctx = validation_context()
    for alpha in sample:
        expr = alpha["expression"] if alpha["sign"] > 0 else f"neg({alpha['expression']})"
        # Exactly the bounds UniverseEvaluator passes (end "2026-03-31" = up to 00:00 that day).
        r = run_simulation(expr, universe=universe, start="2022-01-01", end="2026-03-31", cost_bps=0, provider=prov, ctx=ctx)
        assert r.sharpe == pytest.approx(alpha["is_sharpe"], abs=1e-3), (universe, alpha["expression"])
