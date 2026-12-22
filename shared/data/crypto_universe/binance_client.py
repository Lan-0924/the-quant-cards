"""Thin Binance REST client with retry logic and kline pagination."""

from __future__ import annotations

import logging
import time
from typing import Any

import requests

from .config import Config

logger = logging.getLogger(__name__)

#: Raw kline column order returned by the Binance ``/klines`` endpoint.
KLINE_COLUMNS: list[str] = [
    "open_time",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "close_time",
    "quote_volume",
    "num_trades",
    "taker_buy_base",
    "taker_buy_quote",
    "ignore",
]


class BinanceClient:
    """Minimal Binance REST API wrapper (spot or USDT-M futures)."""

    def __init__(self, config: Config) -> None:
        self._config = config
        self._session = requests.Session()
        if config.use_futures:
            self._base = "https://fapi.binance.com"
            self._api_prefix = "/fapi/v1"
        else:
            self._base = config.base_url
            self._api_prefix = "/api/v3"

    # ------------------------------------------------------------------ #
    # Low-level request with retries
    # ------------------------------------------------------------------ #
    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        """GET with exponential-backoff retries and rate-limit handling."""
        url = f"{self._base}{self._api_prefix}{path}"
        cfg = self._config
        last_error: Exception | None = None

        for attempt in range(1, cfg.max_retries + 1):
            try:
                resp = self._session.get(
                    url, params=params, timeout=cfg.request_timeout_seconds
                )
                if resp.status_code in (418, 429):
                    # Rate limited / banned: honour Retry-After if provided.
                    wait = float(resp.headers.get("Retry-After", 60))
                    logger.warning(
                        "Rate limited (%s). Sleeping %.0fs (attempt %d/%d)",
                        resp.status_code, wait, attempt, cfg.max_retries,
                    )
                    time.sleep(wait)
                    continue
                resp.raise_for_status()
                return resp.json()
            except requests.RequestException as exc:  # network / 5xx
                last_error = exc
                wait = cfg.retry_backoff_seconds * (2 ** (attempt - 1))
                logger.warning(
                    "Request failed (%s). Retrying in %.1fs (attempt %d/%d)",
                    exc, wait, attempt, cfg.max_retries,
                )
                time.sleep(wait)

        raise RuntimeError(f"GET {url} failed after {cfg.max_retries} retries") from last_error

    # ------------------------------------------------------------------ #
    # Public endpoints
    # ------------------------------------------------------------------ #
    def get_usdt_symbols(self, include_inactive: bool | None = None) -> list[str]:
        """Return candidate symbols quoted in the configured quote asset.

        For spot: quoteAsset == ``USDT`` (leveraged tokens excluded).
        For futures: PERPETUAL contracts quoted in USDT.

        When ``include_inactive`` is True (default for historical research),
        inactive/settled/delisted symbols (e.g. SETTLING, DELIVERING, BREAK)
        are included to eliminate historical survivorship bias (HIGH-05).
        """
        if include_inactive is None:
            include_inactive = getattr(self._config, "include_inactive", True)

        info = self._get("/exchangeInfo")
        quote = self._config.quote_asset
        symbols: list[str] = []
        for s in info["symbols"]:
            if s.get("quoteAsset") != quote:
                continue
            if self._config.use_futures:
                if s.get("contractType") == "PERPETUAL":
                    if include_inactive or s.get("status") == "TRADING":
                        symbols.append(s["symbol"])
            else:
                base = s.get("baseAsset", "")
                if base.endswith(("UP", "DOWN", "BULL", "BEAR")):
                    continue  # leveraged tokens
                if include_inactive or s.get("status") == "TRADING":
                    symbols.append(s["symbol"])

        extra = getattr(self._config, "extra_symbols", ())
        if extra:
            for sym in extra:
                if sym.endswith(quote) and sym not in symbols:
                    symbols.append(sym)

        logger.info(
            "Found %d candidate %s symbols (include_inactive=%s)",
            len(symbols), quote, include_inactive,
        )
        return sorted(set(symbols))

    def get_klines(
        self,
        symbol: str,
        start_ms: int,
        end_ms: int,
    ) -> list[list[Any]]:
        """Download all klines for ``symbol`` in ``[start_ms, end_ms]``.

        Transparently paginates past Binance's 1000-candle-per-request
        limit by advancing ``startTime`` after each page.
        """
        cfg = self._config
        rows: list[list[Any]] = []
        cursor = start_ms

        while cursor <= end_ms:
            batch = self._get(
                "/klines",
                params={
                    "symbol": symbol,
                    "interval": cfg.interval,
                    "startTime": cursor,
                    "endTime": end_ms,
                    "limit": cfg.klines_limit,
                },
            )
            if not batch:
                break
            rows.extend(batch)
            # Next page starts one interval after the last open time.
            cursor = int(batch[-1][0]) + cfg.interval_ms
            if len(batch) < cfg.klines_limit:
                break
            time.sleep(cfg.request_pause_seconds)

        return rows

    def get_funding_rates(
        self,
        symbol: str,
        start_ms: int,
        end_ms: int,
        limit: int = 1000,
    ) -> list[dict[str, Any]]:
        """Download funding-rate history for a USDT-M perpetual in ``[start_ms, end_ms]``.

        Uses ``GET /fapi/v1/fundingRate``. Each record has ``fundingTime`` (ms),
        ``fundingRate`` (string), and ``markPrice``. Paginates by advancing
        ``startTime`` past the last returned ``fundingTime``. Returns an empty list
        for symbols without history (e.g. some delisted contracts).
        """
        if not self._config.use_futures:
            raise RuntimeError("Funding rates exist only for futures (use_futures=True)")
        rows: list[dict[str, Any]] = []
        cursor = start_ms
        while cursor <= end_ms:
            try:
                batch = self._get(
                    "/fundingRate",
                    params={"symbol": symbol, "startTime": cursor, "endTime": end_ms, "limit": limit},
                )
            except RuntimeError as exc:
                logger.warning("Funding history unavailable for %s: %s", symbol, exc)
                break
            if not batch:
                break
            rows.extend(batch)
            cursor = int(batch[-1]["fundingTime"]) + 1
            if len(batch) < limit:
                break
            time.sleep(self._config.request_pause_seconds)
        return rows
