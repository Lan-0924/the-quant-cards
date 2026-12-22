"""Virtual sub-accounts: netting, fill sharing, funding and reconciliation."""

from __future__ import annotations

from decimal import Decimal

import numpy as np
import pytest

from paper_trading.ledger import HOUSE, Book, Ledger


def _ledger(*names: str) -> Ledger:
    ledger = Ledger()
    ledger.ensure(list(names))
    return ledger


def _account_cash_and_qty(ledger: Ledger, symbol: str) -> tuple[float, float]:
    return sum(b.cash for b in ledger.books.values()), ledger.held(symbol)


def test_same_direction_books_share_the_fill_pro_rata():
    ledger = _ledger("A", "B")
    ledger.allocate("X", {"A": 3.0, "B": 1.0}, executed=4.0, fill_price=10.0, fee=0.4, ref_price=9.9)
    a, b = ledger.books["A"], ledger.books["B"]
    assert (a.qty["X"], b.qty["X"]) == (3.0, 1.0)
    assert a.cash == pytest.approx(-30.3) and b.cash == pytest.approx(-10.1)
    assert a.fees == pytest.approx(0.3) and b.fees == pytest.approx(0.1)
    assert ledger.books[HOUSE].qty == {}


def test_opposite_books_cross_internally_and_only_the_net_trades():
    ledger = _ledger("A", "B")
    # A buys 5, B sells 2: 2 cross at the mark, 3 come from the exchange.
    ledger.allocate("X", {"A": 5.0, "B": -2.0}, executed=3.0, fill_price=10.0, fee=0.3, ref_price=9.0)
    a, b = ledger.books["A"], ledger.books["B"]
    assert a.qty["X"] == pytest.approx(5.0) and b.qty["X"] == pytest.approx(-2.0)
    assert b.cash == pytest.approx(18.0) and b.fees == 0.0 and b.crossed == pytest.approx(18.0)
    assert a.cash == pytest.approx(-(2 * 9.0) - (3 * 10.0) - 0.3) and a.fees == pytest.approx(0.3)
    cash, qty = _account_cash_and_qty(ledger, "X")
    assert qty == pytest.approx(3.0) and cash == pytest.approx(-30.3)  # exactly the exchange fill


def test_short_fill_leaves_books_below_target_and_extra_fill_goes_to_house():
    ledger = _ledger("A", "B")
    ledger.allocate("X", {"A": 2.0, "B": 2.0}, executed=1.0, fill_price=10.0, fee=0.1, ref_price=10.0)
    assert ledger.books["A"].qty["X"] == pytest.approx(0.5) and ledger.books["B"].qty["X"] == pytest.approx(0.5)
    ledger.allocate("Y", {"A": 1.0}, executed=1.5, fill_price=20.0, fee=0.3, ref_price=20.0)
    assert ledger.books["A"].qty["Y"] == pytest.approx(1.0) and ledger.books[HOUSE].qty["Y"] == pytest.approx(0.5)
    assert ledger.books[HOUSE].fees == pytest.approx(0.1)
    cash, qty = _account_cash_and_qty(ledger, "Y")
    assert qty == pytest.approx(1.5)


def test_nothing_filled_still_crosses_and_fully_crossed_needs_no_order():
    ledger = _ledger("A", "B")
    ledger.allocate("X", {"A": 2.0, "B": -2.0}, executed=0.0, fill_price=float("nan"), fee=0.0, ref_price=10.0)
    assert ledger.books["A"].qty["X"] == 2.0 and ledger.books["B"].qty["X"] == -2.0
    assert sum(b.cash for b in ledger.books.values()) == pytest.approx(0.0)
    ledger.allocate("Y", {"A": 3.0, "B": -1.0}, executed=0.0, fill_price=float("nan"), fee=0.0, ref_price=10.0)
    assert ledger.books["A"].qty["Y"] == pytest.approx(1.0) and ledger.books["B"].qty["Y"] == pytest.approx(-1.0)


def test_random_bars_keep_books_plus_house_equal_to_the_account():
    rng = np.random.default_rng(7)
    ledger = _ledger("A", "B", "C")
    account_qty, account_cash = 0.0, 0.0
    for _ in range(200):
        deltas = {n: float(rng.normal()) for n in "ABC"}
        want = sum(deltas.values())
        executed = 0.0 if rng.random() < 0.2 else want * rng.uniform(0.7, 1.2)
        price, fee = float(rng.uniform(90, 110)), abs(executed) * 0.01
        ledger.allocate("X", deltas, executed, price, fee, ref_price=100.0)
        account_qty += executed
        account_cash -= executed * price + fee
        if rng.random() < 0.1:
            amount = float(rng.normal())
            ledger.apply_funding("X", amount)
            account_cash += amount
    assert ledger.held("X") == pytest.approx(account_qty, abs=1e-9)
    assert sum(b.cash for b in ledger.books.values()) == pytest.approx(account_cash, abs=1e-6)


def test_funding_is_shared_by_signed_position():
    ledger = _ledger("A", "B")
    ledger.books["A"].qty["X"] = 3.0
    ledger.books["B"].qty["X"] = -1.0
    ledger.apply_funding("X", -2.0)  # account (net +2) paid 2: rate*mark = 1 per unit
    assert ledger.books["A"].funding == pytest.approx(-3.0) and ledger.books["B"].funding == pytest.approx(1.0)


def test_reconcile_assigns_unseen_changes_to_the_house_and_round_trips(tmp_path):
    ledger = _ledger("A")
    ledger.allocate("X", {"A": 2.0}, executed=2.0, fill_price=10.0, fee=0.0, ref_price=10.0)
    diffs = ledger.reconcile({"X": Decimal("2.5"), "Y": Decimal("-1")}, {"X": 10.0, "Y": 5.0})
    assert diffs == {"X": pytest.approx(0.5), "Y": pytest.approx(-1.0)}
    assert ledger.held("X") == pytest.approx(2.5) and ledger.books[HOUSE].traded == pytest.approx(0.0)
    assert ledger.reconcile({"X": Decimal("2.5"), "Y": Decimal("-1")}, {"X": 10.0, "Y": 5.0}) == {}
    path = tmp_path / "ledger.json"
    ledger.save(path)
    again = Ledger.load(path)
    assert again.books["A"] == ledger.books["A"] and isinstance(again.books[HOUSE], Book)
    assert Ledger.load(tmp_path / "missing.json") is None


def test_pnl_and_exposure():
    book = Book()
    book.trade("X", 2.0, 10.0, fee=0.1)
    book.trade("Y", -1.0, 50.0)
    assert book.pnl({"X": 11.0, "Y": 45.0}) == pytest.approx(2.0 + 5.0 - 0.1)
    assert book.exposure({"X": 11.0, "Y": 45.0}) == (pytest.approx(67.0), pytest.approx(-23.0))
