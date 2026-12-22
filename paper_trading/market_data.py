"""Live market data: incremental 5m klines from Binance's public futures API.

Signals are computed from **mainnet** public data (no API key), with the same
feature code and the same 1h resampling as research. Only closed bars are ever
stored, and matrices are cut at the last fully closed hour.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pandas as pd

from shared.data.crypto_universe.binance_client import KLINE_COLUMNS, BinanceClient
from shared.data.crypto_universe.config import Config
from shared.data.crypto_universe.downloader import OHLCV_SCHEMA
from shared.features.price_volume import generate_price_volume_features

from shared.data.matrix import MatrixStore, MatrixStoreConfig, _resample_wide
from .config import PaperConfig
from .state import atomic_write_parquet

logger = logging.getLogger(__name__)

FIVE_MIN = pd.Timedelta(minutes=5)
ONE_HOUR = pd.Timedelta(hours=1)
ONE_DAY = pd.Timedelta(days=1)


def _ms(ts: pd.Timestamp) -> int:
    return int(ts.timestamp() * 1000)


def klines_frame(raw: list[list], symbol: str) -> pd.DataFrame:
    """Typed OHLCV frame from raw kline rows.

    Unlike ``crypto_universe.downloader.klines_to_dataframe`` this keeps
    zero-activity bars: that function trims a dead tail to handle delistings,
    which on an hourly incremental fetch would drop a quiet last bar and make
    the hour look incomplete.
    """
    columns = ["timestamp", "symbol", *OHLCV_SCHEMA]
    if not raw:
        return pd.DataFrame(columns=columns)
    df = pd.DataFrame(raw, columns=KLINE_COLUMNS)
    out = pd.DataFrame(
        {"timestamp": pd.to_datetime(df["open_time"].astype("int64"), unit="ms", utc=True), "symbol": symbol}
    )
    for col, dtype in OHLCV_SCHEMA.items():
        out[col] = pd.to_numeric(df[col], errors="coerce").astype(dtype)
    return out.drop_duplicates(subset="timestamp").sort_values("timestamp").reset_index(drop=True)


class RateLimitBan(Exception):
    """Binance has banned this IP (HTTP 418) or keeps rate-limiting it.

    Deliberately not a ``RuntimeError``: ``BinanceClient`` swallows those in
    places, and a ban must stop the whole cycle at once. Sending more requests
    while banned lengthens the ban.
    """


class WeightBudget:
    """Shared sliding-window limiter on Binance request weight.

    Binance allows 2400 weight per minute per IP on the futures API. All
    threads draw from one budget set well below that.
    """

    def __init__(self, per_minute: int, ban_file: Path | None = None) -> None:
        self.per_minute = per_minute
        self.ban_file = ban_file
        self._lock = threading.Lock()
        self._spent: deque[tuple[float, int]] = deque()
        self._paused_until = 0.0
        self._banned_until = 0.0
        if ban_file is not None and ban_file.exists():
            try:
                remaining = float(ban_file.read_text(encoding="utf-8").strip()) - time.time()
            except ValueError:
                remaining = 0.0
            if remaining > 0:
                self._banned_until = time.monotonic() + remaining

    def acquire(self, weight: int) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                if now < self._banned_until:
                    raise RateLimitBan(f"IP banned by Binance for another {self._banned_until - now:.0f}s")
                while self._spent and now - self._spent[0][0] > 60.0:
                    self._spent.popleft()
                used = sum(w for _, w in self._spent)
                if now >= self._paused_until and (used + weight <= self.per_minute or not self._spent):
                    self._spent.append((now, weight))
                    return
                wait = self._paused_until - now if now < self._paused_until else 60.0 - (now - self._spent[0][0])
            time.sleep(max(wait, 0.0) + 0.05)

    def pause(self, seconds: float) -> None:
        """Hold every thread back for a while (after a 429)."""
        with self._lock:
            self._paused_until = max(self._paused_until, time.monotonic() + seconds)

    def ban(self, seconds: float) -> None:
        """Refuse all requests until the ban ends, in this and in later processes."""
        with self._lock:
            self._banned_until = max(self._banned_until, time.monotonic() + seconds)
        if self.ban_file is not None:
            self.ban_file.parent.mkdir(parents=True, exist_ok=True)
            self.ban_file.write_text(str(time.time() + seconds), encoding="utf-8")


def request_weight(path: str, params: dict[str, Any] | None) -> int:
    """Request weight of the futures endpoints this module uses."""
    if path == "/klines":
        limit = int((params or {}).get("limit", 500))
        return 1 if limit < 100 else 2 if limit < 500 else 5 if limit <= 1000 else 10
    if path == "/ticker/bookTicker":
        return 5 if not (params or {}).get("symbol") else 2
    return 1


def kline_limit(expected_rows: int) -> int:
    """Smallest page size (cheapest weight tier) that covers the rows wanted."""
    return 99 if expected_rows <= 99 else 499 if expected_rows <= 499 else 1000


class ThrottledClient(BinanceClient):
    """``BinanceClient`` whose requests draw from a shared weight budget.

    A 429 waits for ``Retry-After`` (capped) and retries; a 418 or a third 429
    raises :class:`RateLimitBan` instead of sleeping through the ban.
    """

    def __init__(self, config: Config, budget: WeightBudget) -> None:
        super().__init__(config)
        self._budget = budget

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        import requests

        url = f"{self._base}{self._api_prefix}{path}"
        cfg = self._config
        throttled = 0
        last_error: Exception | None = None
        for attempt in range(1, cfg.max_retries + 1):
            self._budget.acquire(request_weight(path, params))
            try:
                resp = self._session.get(url, params=params, timeout=cfg.request_timeout_seconds)
            except requests.RequestException as exc:
                last_error = exc
                time.sleep(cfg.retry_backoff_seconds * (2 ** (attempt - 1)))
                continue
            if resp.status_code == 418:
                seconds = float(resp.headers.get("Retry-After", 600))
                self._budget.ban(seconds)
                raise RateLimitBan(f"IP banned by Binance (HTTP 418) for {seconds:.0f}s")
            if resp.status_code == 429:
                throttled += 1
                seconds = float(resp.headers.get("Retry-After", 30))
                if throttled >= 3:
                    self._budget.ban(seconds)
                    raise RateLimitBan(f"rate limited by Binance three times in a row (retry after {seconds:.0f}s)")
                logger.warning("rate limited (429), pausing all requests for %.0fs", min(seconds, 60.0))
                self._budget.pause(min(seconds, 60.0))
                continue
            if resp.status_code >= 500:
                last_error = RuntimeError(f"HTTP {resp.status_code}")
                time.sleep(cfg.retry_backoff_seconds * (2 ** (attempt - 1)))
                continue
            resp.raise_for_status()
            return resp.json()
        raise RuntimeError(f"GET {url} failed after {cfg.max_retries} attempts") from last_error


class MarketData:
    """Incremental kline store under ``paper_trading/data/klines``."""

    def __init__(self, cfg: PaperConfig) -> None:
        self.cfg = cfg
        self._local = threading.local()
        self._clock_offset: pd.Timedelta | None = None
        self._budget = WeightBudget(cfg.request_weight_per_minute, cfg.state_dir / "rate_limit_ban")

    # -- clients ----------------------------------------------------------
    def _client(self, interval: str = "5m", limit: int = 1000) -> BinanceClient:
        cache = getattr(self._local, "clients", None)
        if cache is None:
            cache = self._local.clients = {}
        key = (interval, limit)
        if key not in cache:
            interval_ms = {"5m": 300_000, "1d": 86_400_000}[interval]
            cache[key] = ThrottledClient(
                Config(
                    use_futures=True,
                    interval=interval,
                    interval_ms=interval_ms,
                    klines_limit=limit,
                    request_pause_seconds=self.cfg.request_pause_seconds,
                ),
                self._budget,
            )
        return cache[key]

    def server_now(self) -> pd.Timestamp:
        """Exchange time. The local clock is not trusted for bar boundaries."""
        if self._clock_offset is None:
            before = pd.Timestamp.now(tz="UTC")
            server = pd.Timestamp(self._client()._get("/time")["serverTime"], unit="ms", tz="UTC")
            after = pd.Timestamp.now(tz="UTC")
            self._clock_offset = server - (before + (after - before) / 2)
            if abs(self._clock_offset) > pd.Timedelta(seconds=2):
                logger.warning("local clock differs from exchange by %.1fs", self._clock_offset.total_seconds())
        return pd.Timestamp.now(tz="UTC") + self._clock_offset

    def trading_symbols(self) -> list[str]:
        """USDT perpetuals currently trading on mainnet."""
        return self._client().get_usdt_symbols(include_inactive=False)

    def book_tickers(self) -> dict[str, tuple[float, float]]:
        """Mainnet best bid and ask per symbol."""
        rows = self._client()._get("/ticker/bookTicker")
        return {r["symbol"]: (float(r["bidPrice"]), float(r["askPrice"])) for r in rows}

    # -- 5m klines --------------------------------------------------------
    def _path(self, symbol: str) -> Path:
        return self.cfg.klines_dir / f"{symbol}.parquet"

    def sync_symbol(self, symbol: str, now: pd.Timestamp) -> int:
        """Fetch closed 5m bars newer than what is stored. Returns rows added."""
        path = self._path(symbol)
        old = pd.read_parquet(path, engine="pyarrow") if path.exists() else None
        if old is not None and len(old):
            start = old["timestamp"].iloc[-1] + FIVE_MIN
        else:
            start = pd.Timestamp(self.cfg.data_start, tz="UTC")
        # A bar is closed once its open time is before the current 5m boundary.
        end_ms = _ms(now.floor("5min")) - 1
        if _ms(start) > end_ms:
            return 0
        expected = (end_ms - _ms(start)) // 300_000 + 1
        client = self._client("5m", kline_limit(expected))
        new = klines_frame(client.get_klines(symbol, _ms(start), end_ms), symbol)
        new = new[new["timestamp"] >= start]
        if new.empty:
            return 0
        combined = new if old is None or old.empty else pd.concat([old, new], ignore_index=True)
        atomic_write_parquet(combined, path, index=False)
        return len(new)

    def sync(self, symbols: list[str], now: pd.Timestamp, workers: int = 3) -> dict[str, int]:
        """Sync many symbols. Failures are logged and reported as ``-1``."""
        self.cfg.klines_dir.mkdir(parents=True, exist_ok=True)

        def one(symbol: str) -> tuple[str, int]:
            try:
                return symbol, self.sync_symbol(symbol, now)
            except RateLimitBan:
                raise
            except Exception as exc:  # one bad symbol must not stop the cycle
                logger.warning("kline sync failed for %s: %s", symbol, exc)
                return symbol, -1

        with ThreadPoolExecutor(max_workers=workers) as pool:
            return dict(pool.map(one, symbols))

    def stored_symbols(self) -> list[str]:
        return sorted(p.stem for p in self.cfg.klines_dir.glob("*.parquet"))

    def load(self, symbols: list[str], asof: pd.Timestamp) -> dict[str, pd.DataFrame]:
        """Stored klines strictly before ``asof`` (pass the current hour boundary)."""
        out: dict[str, pd.DataFrame] = {}
        for symbol in symbols:
            path = self._path(symbol)
            if not path.exists():
                continue
            df = pd.read_parquet(path, engine="pyarrow")
            df = df[df["timestamp"] < asof]
            if len(df):
                out[symbol] = df.reset_index(drop=True)
        return out

    # -- daily volume for universe ranking ----------------------------------
    def daily_quote_volume(self, symbols: list[str], start: pd.Timestamp, now: pd.Timestamp) -> pd.DataFrame:
        """Daily quote volume from 1d klines, complete days only.

        This approximates research's daily dollar volume (sum of 5m
        ``close * volume``); it is used to pick which symbols need 5m data.
        """
        end_ms = _ms(now.floor("D")) - 1
        limit = kline_limit((end_ms - _ms(start)) // 86_400_000 + 1)

        def one(symbol: str) -> tuple[str, pd.Series | None]:
            try:
                frame = klines_frame(self._client("1d", limit).get_klines(symbol, _ms(start), end_ms), symbol)
            except RateLimitBan:
                raise
            except Exception as exc:
                logger.warning("daily klines failed for %s: %s", symbol, exc)
                return symbol, None
            if frame.empty:
                return symbol, None
            return symbol, frame.set_index("timestamp")["quote_volume"]

        with ThreadPoolExecutor(max_workers=3) as pool:
            series = {s: v for s, v in pool.map(one, symbols) if v is not None}
        return pd.DataFrame(series).sort_index()

    # -- funding ----------------------------------------------------------
    def sync_funding(self, symbols: list[str], now: pd.Timestamp) -> pd.DataFrame:
        """Funding history since ``data_start`` in the long format ``funding_matrix`` expects."""
        path = self.cfg.data_dir / "funding.parquet"
        old = pd.read_parquet(path, engine="pyarrow") if path.exists() else pd.DataFrame(
            columns=["symbol", "funding_time", "funding_rate"]
        )
        last = old.groupby("symbol")["funding_time"].max() if len(old) else pd.Series(dtype="datetime64[ns, UTC]")
        default_start = pd.Timestamp(self.cfg.data_start, tz="UTC")

        def one(symbol: str) -> list[dict]:
            start = last[symbol] + pd.Timedelta(milliseconds=1) if symbol in last.index else default_start
            try:
                rows = self._client().get_funding_rates(symbol, _ms(start), _ms(now))
            except RateLimitBan:
                raise
            except Exception as exc:
                logger.warning("funding sync failed for %s: %s", symbol, exc)
                return []
            return [
                {
                    "symbol": symbol,
                    "funding_time": pd.Timestamp(int(r["fundingTime"]), unit="ms", tz="UTC"),
                    "funding_rate": float(r["fundingRate"]),
                }
                for r in rows
            ]

        with ThreadPoolExecutor(max_workers=3) as pool:
            new_rows = [row for rows in pool.map(one, symbols) for row in rows]
        if new_rows:
            new = pd.DataFrame(new_rows)
            old = new if old.empty else pd.concat([old, new], ignore_index=True)
            old = old.drop_duplicates(subset=["symbol", "funding_time"]).reset_index(drop=True)
            atomic_write_parquet(old, path, index=False)
        return old


def latest_bar_coverage(klines: dict[str, pd.DataFrame], symbols: list[str], asof: pd.Timestamp) -> float:
    """Share of ``symbols`` whose last stored 5m bar is the one just before ``asof``."""
    if not symbols:
        return 0.0
    expected = asof - FIVE_MIN
    have = sum(1 for s in symbols if s in klines and klines[s]["timestamp"].iloc[-1] == expected)
    return have / len(symbols)


def build_hourly_matrices(
    klines: dict[str, pd.DataFrame],
    leaves: set[tuple[str, str]],
    asof: pd.Timestamp,
) -> dict[tuple[str, str], pd.DataFrame]:
    """Wide 1h matrices for each ``(feature, aggregation)`` leaf.

    Features come from ``generate_price_volume_features`` and the resample is
    ``MatrixStore``'s own ``_resample_wide``, applied per symbol to keep memory
    small. Bars at or after ``asof`` are dropped, so the last row is the last
    fully closed hour.
    """
    by_agg: dict[str, list[str]] = {}
    for feature, agg in sorted(leaves):
        by_agg.setdefault(agg, []).append(feature)
    needed = sorted({f for f, _ in leaves})

    columns: dict[tuple[str, str], dict[str, pd.Series]] = {leaf: {} for leaf in leaves}
    first: pd.Timestamp | None = None
    for symbol in sorted(klines):
        raw = klines[symbol]
        raw = raw[raw["timestamp"] < asof]
        if raw.empty:
            continue
        feats = generate_price_volume_features(raw.reset_index(drop=True))
        frame = feats.set_index("timestamp")[needed].astype("float64")
        frame = frame[~frame.index.duplicated(keep="last")].sort_index()
        for agg, names in by_agg.items():
            hourly = _resample_wide(frame[names], "1h", agg)
            for name in names:
                columns[(name, agg)][symbol] = hourly[name]
        start = frame.index[0].floor("h")
        first = start if first is None or start < first else first

    if first is None:
        raise ValueError("no kline data before asof")
    index = pd.date_range(first, asof - ONE_HOUR, freq="h", name="timestamp")
    return {
        leaf: pd.DataFrame(cols).reindex(index).astype("float64") for leaf, cols in columns.items()
    }


class LiveMatrixStore(MatrixStore):
    """``MatrixStore`` over in-memory live matrices and live universe membership.

    Only the data source is replaced. Time bounds, validation, universe masking
    and bar returns all run through the inherited research code.
    """

    def __init__(
        self,
        matrices: dict[tuple[str, str], pd.DataFrame],
        membership: dict[str, pd.DataFrame],
    ) -> None:
        placeholder = Path("__live__")
        super().__init__(MatrixStoreConfig(feature_dir=placeholder, cache_dir=placeholder, universe_dir=placeholder))
        self._matrices = matrices
        self._membership = membership

    def available_symbols(self) -> list[str]:
        return sorted(next(iter(self._matrices.values())).columns)

    def available_features(self) -> list[str]:
        return sorted({f for f, _ in self._matrices})

    def load_matrix(self, feature: str, **kwargs: object) -> pd.DataFrame:  # type: ignore[override]
        kwargs["use_cache"] = False
        return super().load_matrix(feature, **kwargs)  # type: ignore[arg-type]

    def _build_matrix(self, feature: str, *, freq: str | None, method: str) -> pd.DataFrame:
        if freq != "1h":
            raise ValueError(f"live store only serves 1h matrices, got {freq!r}")
        try:
            return self._matrices[(feature, method)]
        except KeyError:
            raise KeyError(f"live matrix {feature}:{method} was not built") from None

    def monthly_membership(self, universe: str) -> pd.DataFrame:
        try:
            return self._membership[universe]
        except KeyError:
            raise FileNotFoundError(f"no live membership for {universe!r}") from None
