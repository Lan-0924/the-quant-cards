"""Several books through one (fake) testnet account: netting, ledger, dashboard data."""

from __future__ import annotations

import itertools
import json
from decimal import Decimal

import pandas as pd
import pytest

from paper_trading import broker as broker_module
from paper_trading.config import PaperConfig
from paper_trading.cycle import _execute
from paper_trading.dashboard import build_data
from paper_trading.execution import SymbolRule
from paper_trading.ledger import HOUSE, Ledger

PRICES = {"XUSDT": 100.0, "YUSDT": 50.0, "ZUSDT": 10.0}
BOOK_A = "Universe20_testnet|Alpha Pool|Equal Weight"
BOOK_B = "Universe50_testnet|Alpha Pool|Equal Weight"


class FakeExchange:
    """Fills every market order in full at the mark price, 5 bps fee."""

    held: dict[str, Decimal] = {}
    orders: list[tuple[str, str, Decimal]] = []
    ids = itertools.count(1)
    fills: dict[int, dict] = {}

    def __init__(self, credentials) -> None:
        pass

    def account(self):
        return {"wallet_balance": 5000.0, "margin_balance": 5000.0, "unrealized_pnl": 0.0, "available_balance": 5000.0}

    def symbol_rules(self):
        return {s: SymbolRule(Decimal("0.001"), Decimal("0.001"), Decimal("100000"), 5.0) for s in PRICES}

    def mark_prices(self):
        return dict(PRICES)

    def positions(self):
        return {s: q for s, q in FakeExchange.held.items() if q != 0}

    def is_one_way_mode(self):
        return True

    def book_tickers(self):
        return {s: (p * 0.9999, p * 1.0001) for s, p in PRICES.items()}

    def funding_income(self, start_ms):
        return []

    def market_order(self, order, client_id):
        sign = Decimal(1) if order.side == "BUY" else Decimal(-1)
        FakeExchange.held[order.symbol] = FakeExchange.held.get(order.symbol, Decimal(0)) + sign * order.quantity
        FakeExchange.orders.append((order.symbol, order.side, order.quantity))
        oid = next(FakeExchange.ids)
        qty = float(order.quantity)
        FakeExchange.fills[oid] = {"executed_qty": qty, "avg_price": PRICES[order.symbol], "fee_usdt": qty * PRICES[order.symbol] * 5e-4, "trades": 1}
        return {"order_id": oid, "status": "FILLED", "executed_qty": qty}

    def order_fills(self, symbol, order_id=None, start_time_ms=None, expected_qty=None):
        return FakeExchange.fills[order_id]


class FakeMarket:
    def book_tickers(self):
        return {s: (p * 0.9999, p * 1.0001) for s, p in PRICES.items()}


def _cycle(cfg, state, bar, weights_a, weights_b):
    asof = bar + pd.Timedelta(hours=1)
    targets = {
        BOOK_A: pd.DataFrame([weights_a], index=pd.DatetimeIndex([bar])),
        BOOK_B: pd.DataFrame([weights_b], index=pd.DatetimeIndex([bar])),
    }
    klines = {s: pd.DataFrame({"timestamp": [asof - pd.Timedelta(minutes=5)]}) for s in PRICES}
    now = asof + pd.Timedelta(minutes=2)
    return _execute(cfg, state, targets, klines, asof, now, FakeMarket(), live=True)


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    FakeExchange.held, FakeExchange.orders, FakeExchange.fills = {}, [], {}
    monkeypatch.setattr(broker_module, "BinanceFuturesTestnetBroker", FakeExchange)
    secret = tmp_path / "secret.json"
    secret.write_text(json.dumps({"key": "k", "secret": "s"}))
    cfg = PaperConfig(root=tmp_path / "pt", secret_file=secret, executed_books=(BOOK_A, BOOK_B), capital_usdt=1000.0)
    cfg.ensure_dirs()
    return cfg


def test_opposite_books_net_out_and_each_book_holds_its_own_target(cfg):
    state: dict = {}
    bar = pd.Timestamp("2026-11-17 10:00", tz="UTC")
    out = _cycle(cfg, state, bar, {"XUSDT": 0.5, "YUSDT": -0.5}, {"XUSDT": -0.5, "ZUSDT": 0.5})
    assert out["violations"] == [] and out["books"] == 2
    # X is wanted +500 by A and -500 by B: matched internally, never sent
    assert {o[0] for o in FakeExchange.orders} == {"YUSDT", "ZUSDT"}

    ledger = Ledger.load(cfg.execution_dir / "ledger.json")
    a, b = ledger.books[BOOK_A], ledger.books[BOOK_B]
    assert a.qty == pytest.approx({"XUSDT": 5.0, "YUSDT": -10.0})
    assert b.qty == pytest.approx({"XUSDT": -5.0, "ZUSDT": 50.0})
    assert ledger.books[HOUSE].qty == {}
    assert a.fees == pytest.approx(500 * 5e-4) and b.fees == pytest.approx(500 * 5e-4)

    # next bar: B leaves X and goes short Y; only B's X buy-back and Y sale trade
    FakeExchange.orders.clear()
    bar2 = bar + pd.Timedelta(hours=1)
    _cycle(cfg, state, bar2, {"XUSDT": 0.5, "YUSDT": -0.5}, {"ZUSDT": 0.5, "YUSDT": -0.5})
    assert sorted(FakeExchange.orders) == [("XUSDT", "BUY", Decimal("5.000")), ("YUSDT", "SELL", Decimal("10.000"))]
    ledger = Ledger.load(cfg.execution_dir / "ledger.json")
    assert ledger.books[BOOK_A].qty == pytest.approx({"XUSDT": 5.0, "YUSDT": -10.0})
    assert ledger.books[BOOK_B].qty == pytest.approx({"YUSDT": -10.0, "ZUSDT": 50.0})
    for symbol, qty in FakeExchange.held.items():
        assert ledger.held(symbol) == pytest.approx(float(qty))
    assert ledger.books[BOOK_A].fees == pytest.approx(500 * 5e-4)  # A traded nothing in bar 2

    perf = pd.read_csv(cfg.execution_dir / "book_equity.csv")
    assert set(perf["book"]) == {BOOK_A, BOOK_B, HOUSE, "account"} and perf["bar"].nunique() == 2


def test_dashboard_shows_each_book(cfg):
    state: dict = {}
    bar = pd.Timestamp("2026-11-17 10:00", tz="UTC")
    _cycle(cfg, state, bar, {"XUSDT": 0.5, "YUSDT": -0.5}, {"XUSDT": -0.5, "ZUSDT": 0.5})
    _cycle(cfg, state, bar + pd.Timedelta(hours=1), {"XUSDT": 0.5, "YUSDT": -0.5}, {"XUSDT": -0.5, "ZUSDT": 0.5})
    data = build_data(cfg)
    assert data["executed_books"] == [BOOK_A, BOOK_B] and data["total_capital_usdt"] == 2000.0
    assert set(data["book_perf"]) >= {BOOK_A, BOOK_B, "account"} and len(data["book_perf_times"]) == 2
    views = data["position_views"]
    assert set(views) == {"account", BOOK_A, BOOK_B}
    held_a = {r["symbol"]: r["held_usdt"] for r in views[BOOK_A]}
    assert held_a == pytest.approx({"XUSDT": 500.0, "YUSDT": -500.0})
    account = {r["symbol"]: (r["held_usdt"], r["target_usdt"]) for r in views["account"]}
    assert "XUSDT" not in account  # fully netted: nothing held, nothing targeted
    assert account["ZUSDT"] == pytest.approx((500.0, 500.0))


def test_dry_run_does_not_touch_the_ledger(cfg):
    bar = pd.Timestamp("2026-11-17 10:00", tz="UTC")
    asof = bar + pd.Timedelta(hours=1)
    targets = {b: pd.DataFrame([{"XUSDT": 0.5, "YUSDT": -0.5}], index=pd.DatetimeIndex([bar])) for b in (BOOK_A, BOOK_B)}
    klines = {s: pd.DataFrame({"timestamp": [asof - pd.Timedelta(minutes=5)]}) for s in PRICES}
    _execute(cfg, {}, targets, klines, asof, asof + pd.Timedelta(minutes=2), FakeMarket(), live=False)
    assert FakeExchange.orders == [] and not (cfg.execution_dir / "ledger.json").exists()


def test_positions_open_before_the_ledger_pass_to_the_books(cfg):
    """Seeded positions sit with the house, which hands them to the books at the mark."""
    FakeExchange.held = {"XUSDT": Decimal("5"), "YUSDT": Decimal("-10"), "ZUSDT": Decimal("7")}
    state: dict = {}
    bar = pd.Timestamp("2026-11-17 10:00", tz="UTC")
    _cycle(cfg, state, bar, {"XUSDT": 0.5, "YUSDT": -0.5}, {"XUSDT": -0.5, "ZUSDT": 0.5})
    ledger = Ledger.load(cfg.execution_dir / "ledger.json")
    assert ledger.books[BOOK_A].qty == pytest.approx({"XUSDT": 5.0, "YUSDT": -10.0})
    assert ledger.books[BOOK_B].qty == pytest.approx({"XUSDT": -5.0, "ZUSDT": 50.0})
    assert ledger.books[HOUSE].qty == {}
    # only what the books still needed went to the exchange
    assert sorted(FakeExchange.orders) == [("XUSDT", "SELL", Decimal("5.000")), ("ZUSDT", "BUY", Decimal("43.000"))]
    for symbol, qty in FakeExchange.held.items():
        assert ledger.held(symbol) == pytest.approx(float(qty))
