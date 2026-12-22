"""Turn target weights into testnet orders. Pure planning logic, no network."""

from __future__ import annotations

import hashlib
import math
from dataclasses import asdict, dataclass
from decimal import ROUND_DOWN, Decimal

import pandas as pd


@dataclass(frozen=True)
class SymbolRule:
    """Exchange trading rules for one symbol."""

    step: Decimal
    min_qty: Decimal
    max_qty: Decimal
    min_notional: float


@dataclass(frozen=True)
class PlannedOrder:
    symbol: str
    side: str  # "BUY" or "SELL"
    quantity: Decimal
    reduce_only: bool
    price: float
    notional: float
    target_weight: float
    target_qty: Decimal
    current_qty: Decimal
    clipped: bool = False

    def to_row(self) -> dict:
        row = asdict(self)
        for field in ("quantity", "target_qty", "current_qty"):
            row[field] = str(row[field])
        return row


def round_to_step(quantity: float, step: Decimal) -> Decimal:
    """Round a signed quantity toward zero onto the exchange step grid."""
    if not math.isfinite(quantity):
        return Decimal(0)
    q = Decimal(repr(float(quantity)))
    steps = (abs(q) / step).to_integral_value(rounding=ROUND_DOWN)
    return (steps * step).copy_sign(q) if steps else Decimal(0)


def plan_orders(
    target_weights: pd.Series,
    positions: dict[str, Decimal],
    prices: dict[str, float],
    rules: dict[str, SymbolRule],
    *,
    capital: float,
    band_usdt: float = 0.0,
    max_order_notional: float = float("inf"),
) -> tuple[list[PlannedOrder], list[dict]]:
    """Orders that move current positions to the target weights.

    Args:
        target_weights: Weight per symbol; NaN means no position.
        positions: Current signed quantity per symbol.
        prices: Reference price per symbol used for sizing.
        rules: Trading rules for symbols the venue lists.
        capital: Gross notional that a unit-gross weight vector maps to.
        band_usdt: Differences below this notional are left alone, except
            when the target is flat.
        max_order_notional: Larger orders are clipped to this notional.

    Returns:
        ``(orders, skipped)``. ``skipped`` explains every symbol with a
        target or a position that produced no order.
    """
    targets = target_weights.dropna()
    targets = targets[targets != 0.0]
    symbols = sorted(set(targets.index) | {s for s, q in positions.items() if q != 0})
    orders: list[PlannedOrder] = []
    skipped: list[dict] = []

    def skip(symbol: str, reason: str, weight: float) -> None:
        skipped.append({"symbol": symbol, "reason": reason, "target_weight": weight})

    for symbol in symbols:
        weight = float(targets.get(symbol, 0.0))
        current = positions.get(symbol, Decimal(0))
        rule = rules.get(symbol)
        price = prices.get(symbol)
        if rule is None:
            skip(symbol, "not_listed_on_venue", weight)
            continue
        if price is None or not math.isfinite(price) or price <= 0:
            skip(symbol, "no_price", weight)
            continue

        target_qty = round_to_step(weight * capital / price, rule.step)
        delta = target_qty - current
        if delta == 0:
            continue
        quantity = abs(delta)
        reduces = target_qty == 0 or (
            (target_qty > 0) == (current > 0) and current != 0 and abs(target_qty) < abs(current)
        )
        notional = float(quantity) * price

        # "below_min_*" means the whole target is too small to hold. With a
        # position already on, only the adjustment is too small: that is not
        # an untradeable symbol, so it gets its own reason.
        prefix = "" if current == 0 else "delta_"
        if quantity < rule.min_qty:
            skip(symbol, f"{prefix}below_min_qty", weight)
            continue
        if not reduces and notional < rule.min_notional:
            skip(symbol, f"{prefix}below_min_notional", weight)
            continue
        if target_qty != 0 and notional < band_usdt:
            skip(symbol, "inside_band", weight)
            continue

        clipped = False
        cap_qty = rule.max_qty
        if math.isfinite(max_order_notional):
            cap_qty = min(cap_qty, round_to_step(max_order_notional / price, rule.step))
        if quantity > cap_qty:
            quantity, clipped = cap_qty, True
            notional = float(quantity) * price
            if quantity <= 0:
                skip(symbol, "order_cap_below_step", weight)
                continue

        orders.append(
            PlannedOrder(
                symbol=symbol,
                side="BUY" if delta > 0 else "SELL",
                quantity=quantity,
                reduce_only=reduces,
                price=price,
                notional=notional,
                target_weight=weight,
                target_qty=target_qty,
                current_qty=current,
                clipped=clipped,
            )
        )
    return orders, skipped


def neutralize_tradeable(target_weights: pd.Series, tradeable: set[str]) -> tuple[pd.Series, float]:
    """Drop untradeable symbols and rescale the rest to a neutral, unit-gross book.

    The long side and the short side are each scaled to 0.5 gross, which keeps
    every remaining symbol's sign and its weight relative to the others on its
    side. Returns the new weights and the share of gross weight that was dropped.
    If either side ends up empty the result is empty: a one-sided book is not
    a version of a dollar-neutral strategy.
    """
    weights = target_weights.dropna()
    weights = weights[weights != 0.0]
    gross = float(weights.abs().sum())
    if gross <= 0:
        return weights.iloc[:0], 0.0
    kept = weights[[s in tradeable for s in weights.index]]
    dropped = 1.0 - float(kept.abs().sum()) / gross
    longs, shorts = kept[kept > 0], kept[kept < 0]
    if longs.empty or shorts.empty:
        return weights.iloc[:0], dropped
    out = pd.concat([longs / longs.sum() * 0.5, shorts / (-shorts.sum()) * 0.5])
    return out.reindex(kept.index), dropped


def coverage(target_weights: pd.Series, skipped: list[dict]) -> dict[str, float]:
    """Share of target gross weight that cannot be traded, by reason."""
    gross = float(target_weights.abs().sum())
    out: dict[str, float] = {}
    if gross <= 0:
        return out
    for row in skipped:
        if row["reason"] in ("not_listed_on_venue", "no_price", "below_min_notional", "below_min_qty"):
            out[row["reason"]] = out.get(row["reason"], 0.0) + abs(row["target_weight"]) / gross
    return out


def client_order_id(bar: pd.Timestamp, symbol: str) -> str:
    """Deterministic id: resending the same bar's order is rejected as a duplicate."""
    # Binance allows only [A-Za-z0-9._:/-] here, and some listed symbols are not ASCII.
    tag = symbol if symbol.isascii() and symbol.isalnum() else hashlib.sha1(symbol.encode("utf-8")).hexdigest()[:16]
    return f"qc{bar.strftime('%y%m%d%H')}{tag}"[:36]
