"""Virtual sub-accounts: several books traded through one testnet account.

The exchange account holds one net position per symbol. Each book keeps its
own virtual position, cash and costs here, so per-book performance can be
reported.

Allocation of one bar's trading in one symbol:

* Each book wants ``delta_b = target_b - held_b`` (signed quantity).
* Buys and sells between books cancel first. That crossed quantity is booked
  internally at the reference (mark) price, with no fee, as a real
  multi-strategy desk would do.
* The remainder in the dominant direction is what the exchange order was for.
  Its actual fill (quantity, average price, fee) is shared among the books on
  the dominant side in proportion to their deltas. If the order filled less
  than needed (skipped, rounded, rejected) those books end the bar short of
  their target, exactly like a real account.
* Any part of the fill not needed by the books (rounding, catching up a past
  difference) goes to the ``house`` account, which is reported separately.

With this rule ``sum(books) + house`` always equals the real account: same
positions, same cash flows, same fees and funding.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .state import atomic_write_bytes

HOUSE = "house"
_EPS = 1e-12


@dataclass
class Book:
    """Virtual account of one book. PnL = cash + sum(qty * mark)."""

    qty: dict[str, float] = field(default_factory=dict)
    cash: float = 0.0
    fees: float = 0.0
    funding: float = 0.0
    traded: float = 0.0
    crossed: float = 0.0

    def trade(self, symbol: str, quantity: float, price: float, fee: float = 0.0, internal: bool = False) -> None:
        if abs(quantity) <= _EPS:
            return
        self.qty[symbol] = self.qty.get(symbol, 0.0) + quantity
        if abs(self.qty[symbol]) <= _EPS:
            del self.qty[symbol]
        notional = quantity * price
        self.cash -= notional + fee
        self.fees += fee
        self.traded += abs(notional)
        if internal:
            self.crossed += abs(notional)

    def pnl(self, prices: dict[str, float]) -> float:
        return self.cash + sum(q * prices.get(s, 0.0) for s, q in self.qty.items())

    def exposure(self, prices: dict[str, float]) -> tuple[float, float]:
        notionals = [q * prices.get(s, 0.0) for s, q in self.qty.items()]
        return sum(abs(n) for n in notionals), sum(notionals)


@dataclass
class Ledger:
    books: dict[str, Book] = field(default_factory=dict)
    started_bar: str = ""
    start_margin_balance: float = 0.0
    last_funding_ms: int = 0
    marks: dict[str, float] = field(default_factory=dict)

    # -- persistence -------------------------------------------------------
    @classmethod
    def load(cls, path: Path) -> "Ledger | None":
        if not path.exists():
            return None
        raw = json.loads(path.read_text(encoding="utf-8"))
        books = {name: Book(**b) for name, b in raw.pop("books").items()}
        return cls(books=books, **raw)

    def save(self, path: Path) -> None:
        payload = asdict(self)
        atomic_write_bytes(path, json.dumps(payload, indent=1, sort_keys=True).encode("utf-8"))

    def record_marks(self, prices: dict[str, float]) -> None:
        """Keep the mark price of every symbol any book holds (for valuing books later)."""
        held = {s for b in self.books.values() for s in b.qty}
        self.marks = {s: prices[s] for s in sorted(held) if prices.get(s, 0.0) > 0}

    def ensure(self, names: list[str]) -> None:
        for name in [*names, HOUSE]:
            self.books.setdefault(name, Book())

    def held(self, symbol: str) -> float:
        """Sum of virtual positions, house included (should equal the account)."""
        return sum(b.qty.get(symbol, 0.0) for b in self.books.values())

    # -- trading -----------------------------------------------------------
    def allocate(
        self,
        symbol: str,
        deltas: dict[str, float],
        executed: float,
        fill_price: float,
        fee: float,
        ref_price: float,
    ) -> None:
        """Book one symbol's trading for one bar.

        Args:
            symbol: Symbol traded.
            deltas: Signed quantity each book wanted to trade.
            executed: Signed quantity actually filled on the exchange (0 if none).
            fill_price: Average fill price (ignored when nothing filled).
            fee: Commission paid on the fill, USDT.
            ref_price: Price for internal crosses (mark price at decision).
        """
        buys = {b: d for b, d in deltas.items() if d > _EPS}
        sells = {b: -d for b, d in deltas.items() if d < -_EPS}
        total_buy, total_sell = sum(buys.values()), sum(sells.values())
        crossed = min(total_buy, total_sell)

        if total_buy > total_sell:
            major, minor, direction = buys, sells, 1.0
        else:
            major, minor, direction = sells, buys, -1.0
        major_total = max(total_buy, total_sell)
        need = major_total - crossed

        # minor side: fully crossed internally
        for name, size in minor.items():
            self.books[name].trade(symbol, -direction * size, ref_price, internal=True)

        # exchange fill usable by the major side (same direction, at most `need`)
        usable = executed * direction
        allocated = min(max(usable, 0.0), need) if need > _EPS else 0.0
        fill_ok = math.isfinite(fill_price) and fill_price > 0
        if not fill_ok:
            allocated = 0.0

        for name, size in major.items():
            share = size / major_total
            if crossed > _EPS:
                self.books[name].trade(symbol, direction * crossed * share, ref_price, internal=True)
            if allocated > _EPS:
                part = allocated * share
                fee_part = fee * part / abs(executed) if abs(executed) > _EPS else 0.0
                self.books[name].trade(symbol, direction * part, fill_price, fee_part)

        # whatever the exchange filled beyond the books' needs belongs to the house
        rest = executed - direction * allocated
        if abs(executed) > _EPS and fill_ok:
            rest_fee = fee * abs(rest) / abs(executed)
            if abs(rest) > _EPS or rest_fee > 0:
                self.books[HOUSE].trade(symbol, rest, fill_price, rest_fee)
        elif fee:
            self.books[HOUSE].cash -= fee
            self.books[HOUSE].fees += fee

    def reconcile(self, positions: dict, prices: dict[str, float], tolerance: float = 1e-9) -> dict[str, float]:
        """Make ``sum(books) + house`` equal the account's real positions.

        A difference means something happened that the ledger did not see (a
        fill whose details could not be read, a liquidation, a manual trade).
        It is given to the house at the mark price. Returns the differences.
        """
        diffs: dict[str, float] = {}
        symbols = set(positions) | {s for b in self.books.values() for s in b.qty}
        for symbol in sorted(symbols):
            diff = float(positions.get(symbol, 0)) - self.held(symbol)
            price = prices.get(symbol, 0.0)
            if abs(diff) > tolerance and price > 0:
                self.books[HOUSE].trade(symbol, diff, price)
                self.books[HOUSE].traded -= abs(diff * price)  # not trading activity
                diffs[symbol] = diff
        return diffs

    def apply_funding(self, symbol: str, amount: float) -> None:
        """Share one funding payment (signed, + = received) by position held.

        Funding is ``-position * mark * rate``, so each holder's share is its
        position over the total. Books holding the other way get the opposite
        sign, as they would in their own accounts.
        """
        total = self.held(symbol)
        if abs(total) <= _EPS:
            self.books[HOUSE].cash += amount
            self.books[HOUSE].funding += amount
            return
        for book in self.books.values():
            q = book.qty.get(symbol, 0.0)
            if q:
                part = amount * q / total
                book.cash += part
                book.funding += part
