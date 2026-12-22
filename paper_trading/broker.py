"""Binance USDS-M Futures **testnet** broker, built on the official connector.

https://github.com/binance/binance-connector-python
(``pip install binance-sdk-derivatives-trading-usds-futures``)

The connector defaults to the production host when no base path is given, so
this wrapper always passes the testnet constant and refuses any other host.
There is no parameter that points it at mainnet.
"""

from __future__ import annotations

import logging
import time
from decimal import Decimal
from typing import Any
from urllib.parse import urlparse

from .execution import PlannedOrder, SymbolRule
from .secrets import ApiCredentials

logger = logging.getLogger(__name__)

TESTNET_HOSTS = frozenset({"testnet.binancefuture.com", "demo-fapi.binance.com"})
MAX_RECV_WINDOW_MS = 60_000
LEVERAGE_STEPS = (10, 5, 3, 2, 1)
FILL_LOOKUP_ATTEMPTS = 6
FILL_LOOKUP_PAUSE = 0.5


class NotTestnetError(RuntimeError):
    """Raised when the broker would talk to anything other than a testnet host."""


def assert_testnet(base_path: str) -> str:
    """Return the host of ``base_path`` if it is an allowed testnet host, else raise."""
    host = (urlparse(base_path).hostname or "").lower()
    if host not in TESTNET_HOSTS:
        raise NotTestnetError(f"refusing to sign requests for host {host!r}: not a futures testnet")
    return host


def testnet_listed_symbols(timeout: float = 20.0) -> list[str]:
    """USDT perpetuals currently trading on the futures testnet (public endpoint, no key)."""
    import requests

    from binance_common.constants import DERIVATIVES_TRADING_USDS_FUTURES_REST_API_TESTNET_URL as base

    assert_testnet(base)
    info = requests.get(f"{base}/fapi/v1/exchangeInfo", timeout=timeout)
    info.raise_for_status()
    return sorted(
        s["symbol"]
        for s in info.json()["symbols"]
        if s.get("status") == "TRADING" and s.get("contractType") == "PERPETUAL" and s.get("quoteAsset") == "USDT"
    )


def _plain(value: Any) -> Any:
    """Connector responses are pydantic models, sometimes wrapped in a oneOf holder."""
    inner = getattr(value, "actual_instance", None)
    return inner if inner is not None else value


class BinanceFuturesTestnetBroker:
    """Minimal order and account interface for the futures testnet."""

    def __init__(self, credentials: ApiCredentials, *, timeout_ms: int = 10_000) -> None:
        from binance_common.configuration import ConfigurationRestAPI
        from binance_common.constants import DERIVATIVES_TRADING_USDS_FUTURES_REST_API_TESTNET_URL
        from binance_sdk_derivatives_trading_usds_futures.derivatives_trading_usds_futures import (
            DerivativesTradingUsdsFutures,
        )
        from binance_sdk_derivatives_trading_usds_futures.rest_api.models import enums

        self.host = assert_testnet(DERIVATIVES_TRADING_USDS_FUTURES_REST_API_TESTNET_URL)
        configuration = ConfigurationRestAPI(
            api_key=credentials.key,
            api_secret=credentials.secret,
            base_path=DERIVATIVES_TRADING_USDS_FUTURES_REST_API_TESTNET_URL,
            timeout=timeout_ms,
        )
        assert_testnet(configuration.base_path)
        self._api = DerivativesTradingUsdsFutures(config_rest_api=configuration).rest_api
        self._enums = enums
        self._recv_window = self._pick_recv_window()

    def _pick_recv_window(self) -> int:
        """Size the receive window to the local clock error.

        Binance rejects a request stamped more than 1s ahead of its clock, or
        more than ``recvWindow`` behind it. A slow local clock is absorbed by a
        wider window; a fast one cannot be, so it is reported.
        """
        before = time.time() * 1000
        server = self._api.check_server_time().data().server_time
        after = time.time() * 1000
        offset = (before + after) / 2 - server  # > 0 means local clock is ahead
        if offset > 800:
            raise RuntimeError(
                f"local clock is {offset / 1000:.1f}s ahead of the exchange; signed requests would be "
                "rejected. Sync the Windows clock (Settings > Time & language > Sync now)."
            )
        if -offset > MAX_RECV_WINDOW_MS - 5_000:
            raise RuntimeError(
                f"local clock is {-offset / 1000:.1f}s behind the exchange, beyond the 60s receive window. "
                "Sync the Windows clock (Settings > Time & language > Sync now)."
            )
        if abs(offset) > 2_000:
            logger.warning("local clock is %.1fs off the exchange; using a wider receive window", offset / 1000)
        return int(min(MAX_RECV_WINDOW_MS, max(5_000, -offset + 10_000)))

    # -- market info --------------------------------------------------------
    def symbol_rules(self) -> dict[str, SymbolRule]:
        """Trading rules for USDT perpetuals currently trading on the testnet."""
        rules: dict[str, SymbolRule] = {}
        for s in self._api.exchange_information().data().symbols:
            if s.status != "TRADING" or s.contract_type != "PERPETUAL" or s.quote_asset != "USDT":
                continue
            filters = {f.filter_type: f for f in s.filters}
            lot, market_lot, notional = filters.get("LOT_SIZE"), filters.get("MARKET_LOT_SIZE"), filters.get("MIN_NOTIONAL")
            if lot is None:
                continue
            market_lot = market_lot or lot
            rules[s.symbol] = SymbolRule(
                step=Decimal(market_lot.step_size or lot.step_size),
                min_qty=Decimal(market_lot.min_qty or lot.min_qty),
                max_qty=Decimal(market_lot.max_qty or lot.max_qty),
                min_notional=float(notional.notional) if notional is not None and notional.notional else 0.0,
            )
        return rules

    def book_tickers(self) -> dict[str, tuple[float, float]]:
        """Testnet best bid and ask per symbol."""
        rows = _plain(self._api.symbol_order_book_ticker().data())
        rows = rows if isinstance(rows, list) else [rows]
        return {r.symbol: (float(r.bid_price), float(r.ask_price)) for r in rows}

    def mark_prices(self) -> dict[str, float]:
        rows = _plain(self._api.mark_price().data())
        rows = rows if isinstance(rows, list) else [rows]
        return {r.symbol: float(r.mark_price) for r in rows}

    # -- account ------------------------------------------------------------
    def account(self) -> dict[str, float]:
        a = self._api.account_information_v3(recv_window=self._recv_window).data()
        return {
            "wallet_balance": float(a.total_wallet_balance),
            "margin_balance": float(a.total_margin_balance),
            "unrealized_pnl": float(a.total_unrealized_profit),
            "available_balance": float(a.available_balance),
        }

    def is_one_way_mode(self) -> bool:
        return not self._api.get_current_position_mode(recv_window=self._recv_window).data().dual_side_position

    def positions(self) -> dict[str, Decimal]:
        """Signed position quantity per symbol (one-way mode), zero positions omitted."""
        out: dict[str, Decimal] = {}
        for p in self._api.position_information_v3(recv_window=self._recv_window).data():
            qty = Decimal(str(p.position_amt))
            if qty != 0:
                out[p.symbol] = out.get(p.symbol, Decimal(0)) + qty
        return out

    # -- orders -------------------------------------------------------------
    def market_order(self, order: PlannedOrder, client_id: str) -> dict[str, Any]:
        """Send one market order and return the exchange's result fields.

        Error -2027 means the symbol's leverage setting caps the position size
        (high leverage has a small position bracket). The leverage is lowered
        step by step and the order retried. Margin use is unaffected in
        practice: the account's exposure is set by the target, not by leverage.
        """
        e = self._enums

        def send():
            return self._api.new_order(
                symbol=order.symbol,
                side=e.NewOrderSideEnum[order.side],
                type=e.NewOrderTypeEnum.MARKET,
                quantity=float(order.quantity),
                reduce_only=e.NewOrderReduceOnlyEnum.TRUE if order.reduce_only else None,
                new_client_order_id=client_id,
                new_order_resp_type=e.NewOrderNewOrderRespTypeEnum.RESULT,
                recv_window=self._recv_window,
            ).data()

        try:
            response = send()
        except Exception as exc:
            if "-2027" not in str(exc):
                raise
            for leverage in LEVERAGE_STEPS:
                try:
                    self._api.change_initial_leverage(symbol=order.symbol, leverage=leverage, recv_window=self._recv_window)
                except Exception as lev_exc:
                    if "-4028" in str(lev_exc):  # this level is not offered for the symbol; try a lower one
                        continue
                    raise
                logger.info("%s: leverage set to %dx after a position-size rejection", order.symbol, leverage)
                try:
                    response = send()
                    break
                except Exception as retry_exc:
                    if "-2027" not in str(retry_exc):
                        raise
            else:
                raise
        return {
            "order_id": response.order_id,
            "status": response.status,
            "executed_qty": float(response.executed_qty or 0.0),
        }

    def funding_income(self, start_time_ms: int) -> list[tuple[str, float, int]]:
        """Funding payments since ``start_time_ms``: ``(symbol, amount, time_ms)``, + = received."""
        e = self._enums
        out: list[tuple[str, float, int]] = []
        start = start_time_ms
        while True:
            rows = self._api.get_income_history(
                income_type=e.GetIncomeHistoryIncomeTypeEnum.FUNDING_FEE,
                start_time=start,
                limit=1000,
                recv_window=self._recv_window,
            ).data()
            out.extend((r.symbol, float(r.income), int(r.time)) for r in rows)
            if len(rows) < 1000:
                return out
            start = int(rows[-1].time) + 1

    def order_fills(
        self,
        symbol: str,
        order_id: int | None = None,
        start_time_ms: int | None = None,
        expected_qty: float | None = None,
    ) -> dict[str, float]:
        """Quantity, average price and commission from the account trade list.

        The order response model carries no average price, so fills are read
        from the trade records, which are the exchange's own account of them.
        """
        for attempt in range(FILL_LOOKUP_ATTEMPTS):
            trades = self._api.account_trade_list(
                symbol=symbol, order_id=order_id, start_time=start_time_ms, recv_window=self._recv_window
            ).data()
            qty = sum(float(t.qty) for t in trades)
            # Trades can appear a moment after the order response; wait for them.
            if expected_qty is None or qty >= expected_qty * (1 - 1e-9):
                break
            time.sleep(FILL_LOOKUP_PAUSE * (attempt + 1))
        quote = sum(float(t.quote_qty) for t in trades)
        return {
            "executed_qty": qty,
            "avg_price": quote / qty if qty > 0 else float("nan"),
            "fee_usdt": float(sum(float(t.commission) for t in trades)),
            "trades": len(trades),
        }
