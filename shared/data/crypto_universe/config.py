"""Central configuration for the universe construction pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from shared.paths import DATA_DIR


@dataclass(frozen=True)
class UniverseSpec:
    """Specification of a single dynamic universe with hysteresis.

    Attributes:
        name: Human readable universe name (e.g. ``"Universe20"``).
        entry_rank: A symbol must rank <= entry_rank to *enter* the universe.
        exit_rank: An incumbent symbol stays until its rank > exit_rank.
    """

    name: str
    entry_rank: int
    exit_rank: int


@dataclass(frozen=True)
class Config:
    """Pipeline configuration."""

    # --- API -------------------------------------------------------------
    #: Spot API base URL. For USDT-M perpetual futures use
    #: ``https://fapi.binance.com`` and set ``use_futures=True``.
    base_url: str = "https://api.binance.com"
    use_futures: bool = False

    #: Quote asset used to select candidate symbols.
    quote_asset: str = "USDT"

    #: Kline interval and its length in milliseconds.
    interval: str = "5m"
    interval_ms: int = 5 * 60 * 1000

    #: Maximum candles returned per request by Binance.
    klines_limit: int = 1000

    # --- Historical period (UTC, inclusive) ------------------------------
    start_date: str = "2021-01-01"
    end_date: str = "2026-09-29"

    #: Include inactive/settled/delisted symbols to prevent survivorship bias (HIGH-05).
    include_inactive: bool = True
    #: Explicit extra symbols to discover (for historically purged delisted tokens).
    extra_symbols: tuple[str, ...] = ()

    # --- Universe construction -------------------------------------------
    adv_window_days: int = 30
    min_listing_age_days: int = 180
    universes: tuple[UniverseSpec, ...] = (
        UniverseSpec("Universe20", entry_rank=20, exit_rank=25),
        UniverseSpec("Universe50", entry_rank=50, exit_rank=60),
        UniverseSpec("Universe80", entry_rank=80, exit_rank=95),
        UniverseSpec("Universe100", entry_rank=100, exit_rank=120),
    )

    # --- Networking / retries --------------------------------------------
    max_retries: int = 5
    retry_backoff_seconds: float = 2.0
    request_timeout_seconds: float = 30.0
    #: Courtesy delay between successive kline requests (seconds).
    request_pause_seconds: float = 0.05

    # --- Storage ----------------------------------------------------------
    data_dir: Path = field(default_factory=lambda: DATA_DIR)

    @property
    def raw_dir(self) -> Path:
        """Directory for the final universe parquet files."""
        return self.data_dir / "raw"

    @property
    def cache_dir(self) -> Path:
        """Directory for per-symbol OHLCV parquet cache files."""
        return self.data_dir / "cache" / "klines"

    @property
    def output_suffix(self) -> str:
        """Filename suffix built from the configured year range."""
        return f"{self.start_date[:4]}-{self.end_date[:4]}"


DEFAULT_CONFIG = Config()
