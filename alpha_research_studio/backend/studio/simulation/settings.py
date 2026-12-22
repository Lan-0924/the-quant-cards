"""Simulation settings: what a user may choose, and what is fixed by the methodology."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DATASET_ID = "qc_binance_usdm_pv_1h"
UNIVERSE_IDS = ("U20", "U50", "U80", "U100")

#: Coverage of the simulation dataset: first universe-membership month and last data day.
COVERAGE_START = date(2021, 7, 1)
COVERAGE_END = date(2026, 9, 29)
MIN_SPAN_DAYS = 7
MAX_COST_BPS = 100.0

#: Fixed methodology (QuantCard backtest conventions); shown with every result.
FIXED = {
    "frequency": "1h",
    "execution_lag_bars": 1,
    "min_names": 3,
    "periods_per_year": 8760,
    "warmup": "none (time-series windows start filling at the first bar of the period)",
    "positions": "cross-sectional demean, scaled to unit gross exposure (dollar-neutral)",
    "pnl": "additive; equity = 1 + cumulative net return; MaxDD in units of initial capital",
}

#: Named periods. The studio's own split (owner decision, 2026-12-05): Test starts 2026-01-01,
#: deliberately different from QuantCard's hold-out (2026-04-01 -> 2026-09-29); Train ends the
#: day before so the two never overlap. Any other range inside the coverage stays selectable.
PRESETS = {
    "train": (date(2022, 1, 1), date(2025, 12, 31)),
    "test": (date(2026, 1, 1), date(2026, 9, 29)),
    "full": (COVERAGE_START, COVERAGE_END),
}


class SimulationSettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset: str = Field(DATASET_ID)
    universes: list[str] = Field(..., min_length=1, max_length=len(UNIVERSE_IDS))
    start: date
    end: date
    cost_bps: float = Field(0.0, ge=0.0, le=MAX_COST_BPS)

    @field_validator("dataset")
    @classmethod
    def _dataset(cls, v: str) -> str:
        if v != DATASET_ID:
            raise ValueError(f"unknown dataset; the only dataset is {DATASET_ID}")
        return v

    @field_validator("universes")
    @classmethod
    def _universes(cls, v: list[str]) -> list[str]:
        bad = [u for u in v if u not in UNIVERSE_IDS]
        if bad:
            raise ValueError(f"unknown universe(s) {bad}; choose from {list(UNIVERSE_IDS)}")
        if len(set(v)) != len(v):
            raise ValueError("universes must be unique")
        return [u for u in UNIVERSE_IDS if u in v]  # canonical order

    @model_validator(mode="after")
    def _period(self) -> "SimulationSettingsIn":
        if self.start < COVERAGE_START or self.end > COVERAGE_END:
            raise ValueError(f"period must lie within {COVERAGE_START} .. {COVERAGE_END}")
        if (self.end - self.start).days + 1 < MIN_SPAN_DAYS:
            raise ValueError(f"period must cover at least {MIN_SPAN_DAYS} days")
        return self


def period_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    """Inclusive bar-timestamp bounds: start 00:00 UTC .. end 23:00 UTC (every hour of both days)."""
    lo = datetime.combine(start, time(0, 0), tzinfo=timezone.utc)
    hi = datetime.combine(end, time(0, 0), tzinfo=timezone.utc) + timedelta(hours=23)
    return lo, hi


def job_settings(settings: SimulationSettingsIn, universe: str) -> dict:
    """Frozen per-job settings stored with the simulation."""
    return {
        "dataset": settings.dataset,
        "universe": universe,
        "start": settings.start.isoformat(),
        "end": settings.end.isoformat(),
        "cost_bps": float(settings.cost_bps),
        **{k: v for k, v in FIXED.items() if k in ("frequency", "execution_lag_bars", "min_names", "periods_per_year")},
    }
