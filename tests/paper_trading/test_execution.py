"""Order planning: sizing, rounding, venue rules and skip reasons."""

from __future__ import annotations

from decimal import Decimal

import numpy as np
import pandas as pd

from paper_trading.execution import SymbolRule, client_order_id, coverage, plan_orders, round_to_step

RULE = SymbolRule(step=Decimal("0.001"), min_qty=Decimal("0.001"), max_qty=Decimal("1000"), min_notional=5.0)


def test_round_to_step_rounds_toward_zero():
    assert round_to_step(1.23456, Decimal("0.001")) == Decimal("1.234")
    assert round_to_step(-1.23456, Decimal("0.001")) == Decimal("-1.234")
    assert round_to_step(0.0004, Decimal("0.001")) == Decimal("0")
    assert round_to_step(float("nan"), Decimal("0.001")) == Decimal("0")
    assert round_to_step(17.9, Decimal("1")) == Decimal("17")


def test_opens_long_and_short_from_flat():
    target = pd.Series({"A": 0.5, "B": -0.5})
    orders, skipped = plan_orders(target, {}, {"A": 100.0, "B": 50.0}, {"A": RULE, "B": RULE}, capital=10_000)
    by = {o.symbol: o for o in orders}
    assert not skipped
    assert (by["A"].side, by["A"].quantity, by["A"].reduce_only) == ("BUY", Decimal("50.000"), False)
    assert (by["B"].side, by["B"].quantity, by["B"].reduce_only) == ("SELL", Decimal("100.000"), False)


def test_trades_only_the_difference_and_marks_reductions():
    target = pd.Series({"A": 0.2})
    orders, _ = plan_orders(target, {"A": Decimal("50")}, {"A": 100.0}, {"A": RULE}, capital=10_000)
    (order,) = orders
    assert (order.side, order.quantity, order.reduce_only) == ("SELL", Decimal("30.000"), True)


def test_flip_is_not_reduce_only():
    target = pd.Series({"A": -0.2})
    orders, _ = plan_orders(target, {"A": Decimal("5")}, {"A": 100.0}, {"A": RULE}, capital=10_000)
    (order,) = orders
    assert (order.side, order.quantity, order.reduce_only) == ("SELL", Decimal("25.000"), False)


def test_position_without_target_is_closed_even_below_min_notional():
    orders, skipped = plan_orders(
        pd.Series({"A": np.nan}), {"A": Decimal("0.010")}, {"A": 100.0}, {"A": RULE}, capital=10_000, band_usdt=50.0
    )
    (order,) = orders
    assert not skipped
    assert (order.side, order.quantity, order.reduce_only) == ("SELL", Decimal("0.010"), True)


def test_skip_reasons():
    target = pd.Series({"SMALL": 0.0001, "GONE": 0.3, "NOPX": 0.3, "BAND": 0.3})
    rules = {"SMALL": RULE, "NOPX": RULE, "BAND": RULE}
    positions = {"BAND": Decimal("29.9")}
    orders, skipped = plan_orders(
        target, positions, {"SMALL": 100.0, "BAND": 100.0}, rules, capital=10_000, band_usdt=20.0
    )
    assert orders == []
    assert {r["symbol"]: r["reason"] for r in skipped} == {
        "SMALL": "below_min_notional",
        "GONE": "not_listed_on_venue",
        "NOPX": "no_price",
        "BAND": "inside_band",
    }
    share = coverage(target, skipped)
    assert abs(share["not_listed_on_venue"] - 0.3 / 0.9001) < 1e-9
    assert "inside_band" not in share


def test_large_order_is_clipped():
    orders, _ = plan_orders(
        pd.Series({"A": 1.0}), {}, {"A": 100.0}, {"A": RULE}, capital=10_000, max_order_notional=2_500
    )
    (order,) = orders
    assert order.clipped and order.quantity == Decimal("25.000")


def test_no_order_when_already_at_target():
    orders, skipped = plan_orders(pd.Series({"A": 0.5}), {"A": Decimal("50")}, {"A": 100.0}, {"A": RULE}, capital=10_000)
    assert orders == [] and skipped == []


def test_client_order_id_is_deterministic_per_bar_and_symbol():
    bar = pd.Timestamp("2026-11-16 13:00", tz="UTC")
    a = client_order_id(bar, "BTCUSDT")
    assert a == client_order_id(bar, "BTCUSDT") == "qc26111613BTCUSDT"
    assert a != client_order_id(bar + pd.Timedelta(hours=1), "BTCUSDT")
    assert len(client_order_id(bar, "X" * 60)) <= 36
