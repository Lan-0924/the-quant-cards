"""Extend the monthly universe membership past the end of the research data.

Membership uses hysteresis, so it cannot be computed for one month in
isolation: the full history is replayed with the research function
``crypto_universe.universe.build_monthly_universes``. Daily dollar volume comes
from the research cache up to a splice date and from live klines after it.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from shared.data.crypto_universe.config import Config
from shared.data.crypto_universe.universe import build_monthly_universes, compute_adv, compute_daily_dollar_volume

logger = logging.getLogger(__name__)

RESEARCH_SUFFIX = "2021-2026"


def research_daily_dollar_volume(research_cache_dir: Path) -> pd.DataFrame:
    """Daily dollar volume for every research symbol, from the cached 1h sums.

    Equals ``compute_daily_dollar_volume`` on the raw klines: both sum 5m
    ``close * volume`` per UTC day and leave days without bars as NaN.
    """
    hourly = pd.read_parquet(research_cache_dir / "dollar_volume__1h__sum.parquet", engine="pyarrow")
    daily = hourly.resample("1D", closed="left", label="left").sum(min_count=1)
    daily.index.name = None
    return daily


def exact_daily_dollar_volume(klines: dict[str, pd.DataFrame], before: pd.Timestamp) -> pd.DataFrame:
    """Research-definition daily dollar volume from 5m klines, complete days only."""
    cut = before.floor("D")
    trimmed = {s: df[df["timestamp"] < cut] for s, df in klines.items()}
    trimmed = {s: df for s, df in trimmed.items() if len(df)}
    if not trimmed:
        return pd.DataFrame()
    return compute_daily_dollar_volume(trimmed)


def splice_daily_volume(
    research: pd.DataFrame,
    approx: pd.DataFrame,
    exact: pd.DataFrame | None,
    splice: pd.Timestamp,
) -> pd.DataFrame:
    """Research values before ``splice``; live values from ``splice`` on.

    Live values are the exact 5m-based figure where available, otherwise the
    1d-kline quote volume approximation.
    """
    live = approx.loc[approx.index >= splice]
    if exact is not None and not exact.empty:
        exact = exact.loc[exact.index >= splice]
        live = live.reindex(index=live.index.union(exact.index), columns=live.columns.union(exact.columns))
        live.update(exact)
    hist = research.loc[research.index < splice]
    hist.index = pd.DatetimeIndex(hist.index).as_unit("ns")
    live.index = pd.DatetimeIndex(live.index).as_unit("ns")
    return pd.concat([hist, live]).sort_index()


def build_membership(
    daily_dv: pd.DataFrame,
    now: pd.Timestamp,
    allowed: set[str] | None = None,
    suffix: str = "",
) -> dict[str, pd.DataFrame]:
    """Month x symbol boolean membership per universe, through the month of ``now``.

    Args:
        daily_dv: Daily dollar volume per symbol.
        now: Membership is built through this month.
        allowed: Rank only these symbols (e.g. those a venue lists). The
            ranking rule, listing-age filter and hysteresis are unchanged.
        suffix: Appended to each universe name in the result.
    """
    if allowed is not None:
        daily_dv = daily_dv.loc[:, [c for c in daily_dv.columns if c in allowed]]
    config = Config(start_date="2021-01-01", end_date=now.strftime("%Y-%m-%d"))
    if daily_dv.index.tz is None:
        daily_dv = daily_dv.tz_localize("UTC")
    adv = compute_adv(daily_dv, config.adv_window_days)
    listing = pd.to_datetime(pd.Series({c: daily_dv[c].first_valid_index() for c in daily_dv.columns}), utc=True)
    delisting = pd.to_datetime(pd.Series({c: daily_dv[c].last_valid_index() for c in daily_dv.columns}), utc=True)
    tables = build_monthly_universes(adv, listing, config, delisting_dates=delisting, daily_dollar_volume=daily_dv)
    out: dict[str, pd.DataFrame] = {}
    for name, rows in tables.items():
        monthly = pd.crosstab(rows["month_start"], rows["symbol"]).astype(bool)
        monthly.index = pd.DatetimeIndex(monthly.index, name="month")
        out[name + suffix] = monthly
    return out


def candidate_symbols(daily_dv: pd.DataFrame, since: pd.Timestamp, now: pd.Timestamp, rank: int) -> list[str]:
    """Symbols whose ADV rank was at or above ``rank`` at any month start since ``since``."""
    adv = compute_adv(daily_dv, Config().adv_window_days)
    picked: set[str] = set()
    for month_start in pd.date_range(since, now, freq="MS", tz="UTC"):
        history = adv.loc[adv.index < month_start]
        if history.empty:
            continue
        ranks = history.iloc[-1].dropna().rank(ascending=False, method="first")
        picked |= set(ranks[ranks <= rank].index)
    return sorted(picked)


def compare_with_research(
    membership: dict[str, pd.DataFrame], research_cache_dir: Path, last_n_months: int = 6
) -> dict[str, dict]:
    """Compare recomputed membership with the research cache over shared months."""
    report: dict[str, dict] = {}
    for name, live in membership.items():
        path = research_cache_dir / f"membership__{name}_{RESEARCH_SUFFIX}.parquet"
        if not path.exists():
            report[name] = {"status": "no research membership"}
            continue
        ref = pd.read_parquet(path, engine="pyarrow").astype(bool)
        months = ref.index.intersection(live.index)
        diffs = {}
        for month in months:
            a = set(ref.columns[ref.loc[month]])
            b = set(live.columns[live.loc[month]])
            if a != b:
                diffs[str(month.date())] = {"only_research": sorted(a - b), "only_live": sorted(b - a)}
        recent = [str(m.date()) for m in months[-last_n_months:]]
        report[name] = {
            "months_compared": len(months),
            "months_different": len(diffs),
            "recent_months_match": not any(m in diffs for m in recent),
            "differences": diffs,
        }
    return report


def save_membership(membership: dict[str, pd.DataFrame], directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name, table in membership.items():
        table.to_parquet(directory / f"{name}.parquet", engine="pyarrow")


def load_membership(directory: Path, universes: tuple[str, ...]) -> dict[str, pd.DataFrame]:
    out = {}
    for name in universes:
        path = directory / f"{name}.parquet"
        if not path.exists():
            raise FileNotFoundError(f"live membership missing: {path} (run bootstrap)")
        out[name] = pd.read_parquet(path, engine="pyarrow").astype(bool)
    return out
