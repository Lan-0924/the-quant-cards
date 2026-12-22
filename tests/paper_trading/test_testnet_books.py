"""Testnet universes, neutral rescaling, data-completeness gate and skip reasons."""

from __future__ import annotations

from decimal import Decimal

import numpy as np
import pandas as pd

from paper_trading import config as live_config
from paper_trading.config import PaperConfig, base_universe, is_testnet_universe
from paper_trading.cycle import incomplete_members, pending_symbols
from paper_trading.execution import SymbolRule, coverage, neutralize_tradeable, plan_orders
from paper_trading.risk import pre_trade_violations, pre_trade_warnings
from paper_trading.universe import build_membership

RULE = SymbolRule(step=Decimal("0.001"), min_qty=Decimal("0.001"), max_qty=Decimal("1000"), min_notional=5.0)


def test_universe_names_and_default_executed_book(tmp_path):
    cfg = PaperConfig(root=tmp_path)
    assert live_config.testnet_universe("Universe50") == "Universe50_testnet"
    assert base_universe("Universe50_testnet") == base_universe("Universe50") == "Universe50"
    assert is_testnet_universe("Universe50_testnet") and not is_testnet_universe("Universe50")
    assert cfg.universe_names()[:4] == list(cfg.universes) and len(cfg.universe_names()) == 8
    assert len(cfg.book_keys()) == 32 and set(cfg.executed_books) <= set(cfg.book_keys())
    assert all(is_testnet_universe(u) for u in cfg.executed_universes) and len(cfg.executed_universes) == 4
    assert cfg.total_capital_usdt == 4 * cfg.capital_usdt


def test_neutralize_drops_untradeable_and_keeps_both_sides_at_half_gross():
    target = pd.Series({"A": 0.30, "B": 0.20, "C": -0.10, "D": -0.25, "GONE": -0.15, "NAN": np.nan})
    out, dropped = neutralize_tradeable(target, {"A", "B", "C", "D"})
    assert "GONE" not in out.index and "NAN" not in out.index
    assert abs(dropped - 0.15) < 1e-12
    assert abs(out.sum()) < 1e-12 and abs(out.abs().sum() - 1.0) < 1e-12
    assert abs(out[out > 0].sum() - 0.5) < 1e-12
    # relative weights within each side are preserved
    assert abs(out["A"] / out["B"] - 1.5) < 1e-12 and abs(out["D"] / out["C"] - 2.5) < 1e-12


def test_neutralize_is_identity_when_everything_trades_and_empty_when_one_sided():
    target = pd.Series({"A": 0.5, "B": -0.2, "C": -0.3})
    out, dropped = neutralize_tradeable(target, {"A", "B", "C"})
    pd.testing.assert_series_equal(out, target, atol=1e-15, rtol=0)
    assert dropped == 0.0
    one_sided, dropped = neutralize_tradeable(target, {"B", "C"})
    assert one_sided.empty and abs(dropped - 0.5) < 1e-12


def test_small_adjustment_is_not_counted_as_untradeable():
    target = pd.Series({"HELD": 0.5, "TINY": 0.0002, "X": -0.4998})
    positions = {"HELD": Decimal("49.99"), "X": Decimal("-49.98")}
    prices = {"HELD": 100.0, "TINY": 100.0, "X": 100.0}
    orders, skipped = plan_orders(target, positions, prices, {s: RULE for s in prices}, capital=10_000)
    reasons = {r["symbol"]: r["reason"] for r in skipped}
    assert orders == []
    assert reasons == {"HELD": "delta_below_min_notional", "TINY": "below_min_notional"}
    share = coverage(target, skipped)
    assert set(share) == {"below_min_notional"} and abs(share["below_min_notional"] - 0.0002) < 1e-9


def test_concentration_warns_but_does_not_block(tmp_path):
    cfg = PaperConfig(root=tmp_path)
    bar = pd.Timestamp("2026-11-17 05:00", tz="UTC")
    heavy = pd.Series({"A": 0.30, "B": 0.20, "C": -0.25, "D": -0.25})
    blocking = pre_trade_violations(
        cfg, heavy, target_bar=bar, expected_bar=bar, coverage=1.0, margin_balance=5_000.0, peak_margin_balance=5_000.0
    )
    assert blocking == []
    (warning,) = pre_trade_warnings(cfg, heavy)
    assert "A" in warning and "30.0%" in warning
    assert pre_trade_warnings(cfg, heavy * 0.5) == []


def _frames(last: dict[str, str]) -> dict[str, pd.DataFrame]:
    return {s: pd.DataFrame({"timestamp": [pd.Timestamp(t, tz="UTC")]}) for s, t in last.items()}


def test_pending_symbols_separates_failed_downloads_from_halted_symbols():
    asof = pd.Timestamp("2026-11-17 06:00", tz="UTC")
    klines = _frames({"OK": "2026-11-17 05:55", "LATE": "2026-11-17 04:55", "HALTED": "2026-11-16 20:00"})
    pending = pending_symbols(klines, ["OK", "LATE", "HALTED", "NO_FILE"], asof, hours=6.0)
    assert pending == {"LATE"}


def test_incomplete_members_only_flags_current_members():
    months = pd.DatetimeIndex([pd.Timestamp("2026-10-01", tz="UTC"), pd.Timestamp("2026-11-01", tz="UTC")], name="month")
    table = pd.DataFrame({"A": [True, True], "B": [True, False], "C": [False, True]}, index=months)
    data = {"asof": pd.Timestamp("2026-11-17 06:00", tz="UTC"), "membership": {"U": table}, "pending": {"B", "C"}}
    assert incomplete_members(data, "U") == {"C"}
    data["pending"] = {"B"}
    assert incomplete_members(data, "U") == set()


def test_membership_restricted_to_listed_symbols():
    """A venue-restricted universe ranks only listed symbols, with the same rule."""
    days = pd.date_range("2025-01-01", "2026-03-31", freq="D", tz="UTC")
    symbols = [f"S{i:02d}USDT" for i in range(40)]
    volume = pd.DataFrame({s: float(1000 - 10 * i) for i, s in enumerate(symbols)}, index=days)
    now = pd.Timestamp("2026-03-15", tz="UTC")
    full = build_membership(volume, now)
    listed = set(symbols) - {"S00USDT", "S05USDT"}
    restricted = build_membership(volume, now, allowed=listed, suffix="_testnet")

    assert set(restricted) == {name + "_testnet" for name in full}
    last_full = full["Universe20"].iloc[-1]
    last_restricted = restricted["Universe20_testnet"].iloc[-1]
    members = set(last_restricted.index[last_restricted])
    assert set(last_full.index[last_full]) == set(symbols[:20])
    assert not members & {"S00USDT", "S05USDT"}
    # the two missing names are replaced by the next two by volume
    assert members == set(symbols[:22]) - {"S00USDT", "S05USDT"}
