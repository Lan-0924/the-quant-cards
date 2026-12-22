"""Tests for the execution-realistic cost model (quantcards.backtest.costs)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantcards.backtest import BacktestConfig, backtest_portfolio
from quantcards.backtest.engine import to_positions
from quantcards.backtest.costs import (
    CostModelConfig,
    funding_matrix,
    half_spread_bps,
    realistic_backtest,
    trailing_daily_dollar_volume,
)

FEE_ONLY = dict(include_spread=False, include_impact=False, include_funding=False)


@pytest.fixture
def panel():
    rng = np.random.default_rng(7)
    idx = pd.date_range("2026-01-01", periods=400, freq="h", tz="UTC")
    cols = [f"S{i}" for i in range(8)]
    rets = pd.DataFrame(rng.normal(0, 0.01, (len(idx), len(cols))), index=idx, columns=cols)
    weights = to_positions(pd.DataFrame(rng.normal(size=(len(idx), len(cols))), index=idx, columns=cols))
    qv = pd.DataFrame(rng.uniform(1e6, 5e7, (len(idx), len(cols))), index=idx, columns=cols)
    return weights, rets, qv


@pytest.mark.parametrize("cost_bps", [0.0, 3.0, 6.0, 10.0])
def test_fee_only_reproduces_flat_backtest(panel, cost_bps):
    weights, rets, _ = panel
    ref = backtest_portfolio(weights, rets, config=BacktestConfig(cost_bps=cost_bps))
    res = realistic_backtest(
        weights, rets, cost_config=CostModelConfig(fee_bps_per_side=cost_bps / 2, **FEE_ONLY)
    )
    pd.testing.assert_series_equal(res.components["net"], ref.returns, check_names=False, atol=1e-15, rtol=0)
    assert res.metrics.sharpe == pytest.approx(ref.metrics.sharpe, abs=1e-12)
    assert res.metrics.turnover == pytest.approx(ref.metrics.turnover, abs=1e-15)


def test_components_sum_to_net(panel):
    weights, rets, qv = panel
    funding = pd.DataFrame(0.0001, index=rets.index, columns=rets.columns)
    res = realistic_backtest(weights, rets, cost_config=CostModelConfig(), quote_volume_1h=qv, funding_rates=funding)
    c = res.components.dropna()
    recon = c["gross"] - c["fee"] - c["spread"] - c["impact"] + c["funding"]
    np.testing.assert_allclose(recon, c["net"], atol=1e-15)
    assert (c[["fee", "spread", "impact"]] >= 0).all().all()


def test_spread_tiers():
    v = pd.DataFrame({"a": [2e9, 5e8, 1e8, 2e7, 1e6, np.nan]})
    hs = half_spread_bps(v, CostModelConfig())
    assert hs["a"].tolist() == [0.25, 0.75, 1.5, 3.0, 6.0, 6.0]
    hs2 = half_spread_bps(v, CostModelConfig(spread_multiplier=2.0))
    assert hs2["a"].tolist() == [0.5, 1.5, 3.0, 6.0, 12.0, 12.0]


def test_invalid_tiers_rejected():
    with pytest.raises(ValueError):
        CostModelConfig(spread_tiers=((0.0, 1.0), (1e9, 0.5)))


def test_trailing_volume_has_no_lookahead():
    idx = pd.date_range("2026-01-01", periods=48, freq="h", tz="UTC")
    qv = pd.DataFrame({"a": np.arange(48, dtype=float)}, index=idx)
    daily = trailing_daily_dollar_volume(qv, 24)
    # Value at bar t uses bars t-24..t-1 only.
    assert daily["a"].iloc[30] == pytest.approx(qv["a"].iloc[6:30].sum())
    # Changing the current bar's volume must not change its own estimate.
    qv2 = qv.copy()
    qv2.iloc[30] = 1e12
    assert trailing_daily_dollar_volume(qv2, 24)["a"].iloc[30] == daily["a"].iloc[30]


def test_impact_scales_with_sqrt_capital(panel):
    weights, rets, qv = panel
    base = dict(fee_bps_per_side=0.0, include_spread=False, include_funding=False)
    r1 = realistic_backtest(weights, rets, cost_config=CostModelConfig(capital_usd=1e6, **base), quote_volume_1h=qv)
    r4 = realistic_backtest(weights, rets, cost_config=CostModelConfig(capital_usd=4e6, **base), quote_volume_1h=qv)
    assert r1.diagnostics["impact_total"] > 0
    assert r4.diagnostics["impact_total"] == pytest.approx(2.0 * r1.diagnostics["impact_total"], rel=1e-9)


def test_funding_sign_and_timing():
    idx = pd.date_range("2026-01-01 00:00", periods=12, freq="h", tz="UTC")
    cols = ["L", "S", "X", "Y"]
    # Constant book: long L, short S (unit gross); X, Y flat.
    w = pd.DataFrame({"L": 0.5, "S": -0.5, "X": 0.0, "Y": 0.0}, index=idx)
    rets = pd.DataFrame(0.0, index=idx, columns=cols)
    raw = pd.DataFrame(
        {
            "symbol": ["L", "S"],
            "funding_time": pd.to_datetime(["2026-01-01 08:00:00.004", "2026-01-01 08:00:00.004"], utc=True),
            "funding_rate": [0.001, 0.001],
        }
    )
    fm = funding_matrix(raw, idx, pd.Index(cols))
    # Settlement at 08:00 lands on the bar opening at 07:00.
    assert fm.loc[pd.Timestamp("2026-01-01 07:00", tz="UTC"), "L"] == 0.001
    assert fm.drop(pd.Timestamp("2026-01-01 07:00", tz="UTC")).abs().to_numpy().sum() == 0
    res = realistic_backtest(
        w, rets, cost_config=CostModelConfig(fee_bps_per_side=0.0, include_spread=False, include_impact=False),
        funding_rates=fm, backtest_config=BacktestConfig(min_names=2),
    )
    f = res.components["funding"]
    # Long pays 0.5*0.001, short receives 0.5*0.001: net zero for a symmetric rate.
    assert f.sum() == pytest.approx(0.0, abs=1e-15)
    # Only the long leg: pays.
    fm_long_only = fm.copy()
    fm_long_only["S"] = 0.0
    res2 = realistic_backtest(
        w, rets, cost_config=CostModelConfig(fee_bps_per_side=0.0, include_spread=False, include_impact=False),
        funding_rates=fm_long_only, backtest_config=BacktestConfig(min_names=2),
    )
    assert res2.components["funding"].sum() == pytest.approx(-0.0005)


def test_breakeven_fee_zeroes_net_return(panel):
    weights, rets, qv = panel
    rets = rets + 0.003 * np.sign(weights.shift(1).fillna(0.0))  # give the book an edge
    cfg = CostModelConfig(include_funding=False)
    res = realistic_backtest(weights, rets, cost_config=cfg, quote_volume_1h=qv)
    be = res.diagnostics["breakeven_fee_bps_per_side"]
    assert be > 0
    res_be = realistic_backtest(weights, rets, cost_config=cfg.with_(fee_bps_per_side=be), quote_volume_1h=qv)
    assert res_be.diagnostics["net_return"] == pytest.approx(0.0, abs=1e-10)


def test_missing_inputs_raise(panel):
    weights, rets, _ = panel
    with pytest.raises(ValueError):
        realistic_backtest(weights, rets, cost_config=CostModelConfig(include_funding=False))
    with pytest.raises(ValueError):
        realistic_backtest(weights, rets, cost_config=CostModelConfig(include_spread=False, include_impact=False))
