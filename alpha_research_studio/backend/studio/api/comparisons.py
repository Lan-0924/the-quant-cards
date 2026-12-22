"""Comparison of several of the user's completed simulations (stateless)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import COMPLETED, Simulation, SimulationResult, User, get_db
from ..errors import NotFound, StudioError
from ..simulation import series
from .deps import current_user, user_rate_limited
from .simulations import SimulationOut, to_out

router = APIRouter(
    prefix="/comparisons",
    tags=["comparisons"],
    dependencies=[Depends(user_rate_limited("user_default", "rate_default_per_min"))],
)

MAX_ITEMS = 8


class ComparisonIn(BaseModel):
    simulation_ids: list[str] | None = Field(None, max_length=MAX_ITEMS)
    group_id: str | None = Field(None, max_length=32)
    resolution: Literal["1h", "1d"] = "1d"

    @field_validator("simulation_ids")
    @classmethod
    def _ids(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        out: list[str] = []
        for i in v:
            if len(i) > 32:
                raise ValueError("invalid simulation id")
            if i not in out:
                out.append(i)
        return out


class ComparedSeries(BaseModel):
    t: list[int]
    equity: list[float]


class ComparisonItem(BaseModel):
    simulation: SimulationOut
    series: ComparedSeries


class ComparisonOut(BaseModel):
    resolution: Literal["1h", "1d"]
    items: list[ComparisonItem]


@router.post("", response_model=ComparisonOut, summary="Metrics and equity curves of 2-8 simulations")
def compare(body: ComparisonIn, user: User = Depends(current_user), session: Session = Depends(get_db)) -> ComparisonOut:
    if bool(body.simulation_ids) == bool(body.group_id):
        raise StudioError("give either simulation_ids or group_id", code="invalid_comparison", status_code=422)
    if body.group_id:
        sims = session.execute(
            select(Simulation).where(Simulation.user_id == user.id, Simulation.group_id == body.group_id)
        ).scalars().all()
        sims = sorted(sims, key=lambda s: s.created_at)
        if not sims:
            raise NotFound("batch not found", code="group_not_found")
    else:
        found = {
            s.id: s
            for s in session.execute(
                select(Simulation).where(Simulation.user_id == user.id, Simulation.id.in_(body.simulation_ids))
            ).scalars()
        }
        missing = [i for i in body.simulation_ids if i not in found]
        if missing:
            raise NotFound("simulation not found", code="simulation_not_found", details={"missing": missing})
        sims = [found[i] for i in body.simulation_ids]
    sims = [s for s in sims if s.status == COMPLETED]
    if len(sims) < 2:
        raise StudioError("choose at least two completed simulations", code="invalid_comparison", status_code=422)
    if len(sims) > MAX_ITEMS:
        raise StudioError(f"at most {MAX_ITEMS} simulations can be compared", code="invalid_comparison", status_code=422)

    items = []
    for s in sims:
        stored = session.get(SimulationResult, s.id)
        t, v, _ = series.decode(stored.series_gz) if stored else ([], [], {})
        if body.resolution == "1d" and len(t):
            t, v = series.downsample_daily(t, v)
        items.append(
            ComparisonItem(
                simulation=to_out(s),
                series=ComparedSeries(t=[int(x) for x in t], equity=[round(float(x), 6) for x in v]),
            )
        )
    return ComparisonOut(resolution=body.resolution, items=items)
