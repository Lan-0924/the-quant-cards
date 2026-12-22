"""Crypto dynamic universe construction package.

Builds historical dynamic crypto universes (Universe20/50/80/100) from
Binance 5-minute OHLCV market data, ranked by 30-day average dollar
volume (ADV30) with hysteresis buffer zones and a listing-age filter.
"""

from .binance_client import BinanceClient
from .config import Config, UniverseSpec
from .downloader import Downloader
from .pipeline import run_pipeline
from .universe import (
    build_monthly_universes,
    compute_adv,
    compute_daily_dollar_volume,
    compute_delisting_dates,
    compute_listing_dates,
)

__all__ = [
    "BinanceClient",
    "Config",
    "UniverseSpec",
    "Downloader",
    "run_pipeline",
    "build_monthly_universes",
    "compute_adv",
    "compute_daily_dollar_volume",
    "compute_listing_dates",
    "compute_delisting_dates",
]

__version__ = "1.0.0"
