"""Simulation endpoints (signed-in users only; every query is scoped to the user)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..db import PENDING, Simulation, SimulationResult, User, get_db, immediate_transaction
from ..db.types import new_id, utcnow
from ..errors import Conflict, NotFound, StudioError
from ..jobs.queue import queue_position
from ..services.admission import admit, record_admission
from ..simulation import series
from ..simulation.settings import FIXED, SimulationSettingsIn, job_settings
from .deps import current_user, settings_dep, user_rate_limited
from .expressions import run_validation

router = APIRouter(
    prefix="/simulations",
    tags=["simulations"],
    dependencies=[Depends(user_rate_limited("user_default", "rate_default_per_min"))],
)


class SubmitIn(BaseModel):
    expression: str = Field(..., max_length=20_000)
    settings: SimulationSettingsIn
    label: str | None = Field(None, max_length=200)
    #: Saved alpha version this run belongs to (set by the library; optional).
    alpha_version_id: str | None = Field(None, max_length=32)


class SimulationOut(BaseModel):
    id: str
    group_id: str | None
    status: str
    expression: str
    expression_id: str | None
    label: str | None
    alpha_id: str | None
    alpha_version_id: str | None
    universe: str
    start: str
    end: str
    cost_bps: float
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error_code: str | None
    error_message: str | None
    sharpe: float | None
    turnover: float | None
    fitness: float | None
    max_drawdown: float | None
    periods: int | None
    n_symbols: int | None
    first_bar: datetime | None
    last_bar: datetime | None
    queue_position: int | None = None


class SimulationDetailOut(SimulationOut):
    settings: dict
    methodology: dict
    data_fingerprint: str | None
    code_commit: str | None
    studio_version: str | None


def to_out(sim: Simulation, position: int | None = None) -> SimulationOut:
    s = sim.settings or {}
    return SimulationOut(
        id=sim.id,
        group_id=sim.group_id,
        status=sim.status,
        expression=sim.expression,
        expression_id=sim.expression_id,
        label=sim.alpha_label,
        alpha_id=sim.alpha_id,
        alpha_version_id=sim.alpha_version_id,
        universe=s.get("universe", ""),
        start=s.get("start", ""),
        end=s.get("end", ""),
        cost_bps=float(s.get("cost_bps", 0.0)),
        created_at=sim.created_at,
        started_at=sim.started_at,
        finished_at=sim.finished_at,
        error_code=sim.error_code,
        error_message=sim.error_message,
        sharpe=sim.sharpe,
        turnover=sim.turnover,
        fitness=sim.fitness,
        max_drawdown=sim.max_drawdown,
        periods=sim.periods,
        n_symbols=sim.n_symbols,
        first_bar=sim.first_bar,
        last_bar=sim.last_bar,
        queue_position=position,
    )


def get_owned(session: Session, user: User, sim_id: str) -> Simulation:
    sim = session.get(Simulation, sim_id) if len(sim_id) <= 32 else None
    if sim is None or sim.user_id != user.id:  # another user's simulation is indistinguishable from a missing one
        raise NotFound("simulation not found", code="simulation_not_found")
    return sim


class SubmitOut(BaseModel):
    group_id: str
    canonical: str
    simulations: list[SimulationOut]


@router.post("", response_model=SubmitOut, status_code=status.HTTP_202_ACCEPTED, summary="Queue a simulation")
def submit(
    body: SubmitIn,
    user: User = Depends(user_rate_limited("submit", "rate_submit_per_min")),
    session: Session = Depends(get_db),
    settings: Settings = Depends(settings_dep),
) -> SubmitOut:
    checked = run_validation(body.expression, settings)
    if not checked.valid:
        first = checked.errors[0]
        raise StudioError(
            first.message,
            code="invalid_expression",
            status_code=422,
            span=first.span,
            details={"diagnostics": [d.to_dict() for d in checked.diagnostics]},
        )

    alpha_id = None
    label = body.label
    if body.alpha_version_id:
        from ..db import AlphaVersion

        version = session.get(AlphaVersion, body.alpha_version_id)
        if version is None or version.user_id != user.id:
            raise NotFound("alpha version not found", code="alpha_not_found")
        if version.expression != checked.canonical:
            raise Conflict(
                "the expression differs from the saved version; save a new version first",
                code="version_mismatch",
            )
        alpha_id = version.alpha_id
        label = label or f"{version.alpha.name} v{version.version}"[:200]

    universes = body.settings.universes
    group_id = new_id()
    created: list[Simulation] = []
    with immediate_transaction(session):
        admit(session, settings, user.id, len(universes))
        now = utcnow()
        for i, u in enumerate(universes):
            sim = Simulation(
                id=new_id(),
                user_id=user.id,
                alpha_id=alpha_id,
                alpha_version_id=body.alpha_version_id,
                alpha_label=label,
                group_id=group_id,
                expression=checked.canonical,
                expression_id=checked.alpha_id,
                settings=job_settings(body.settings, u),
                status=PENDING,
                # 1 µs apart: FIFO order within a batch follows the universe order.
                created_at=now + timedelta(microseconds=i),
            )
            session.add(sim)
            created.append(sim)
        record_admission(session, len(universes), now)
    return SubmitOut(
        group_id=group_id,
        canonical=checked.canonical or "",
        simulations=[to_out(s, queue_position(session, s)) for s in created],
    )


class SimulationListOut(BaseModel):
    items: list[SimulationOut]
    total: int


@router.get("", response_model=SimulationListOut, summary="Your simulations, newest first")
def list_simulations(
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
    status_filter: Literal["pending", "running", "completed", "failed"] | None = Query(None, alias="status"),
    universe: Literal["U20", "U50", "U80", "U100"] | None = None,
    alpha_id: str | None = Query(None, max_length=32),
    group_id: str | None = Query(None, max_length=32),
    q: str | None = Query(None, max_length=200, description="substring of the expression or label"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=100_000),
) -> SimulationListOut:
    from sqlalchemy import or_

    stmt = select(Simulation).where(Simulation.user_id == user.id)
    if status_filter:
        stmt = stmt.where(Simulation.status == status_filter)
    if alpha_id:
        stmt = stmt.where(Simulation.alpha_id == alpha_id)
    if group_id:
        stmt = stmt.where(Simulation.group_id == group_id)
    if q:
        like = f"%{q.replace('%', '').replace('_', '')}%"
        stmt = stmt.where(or_(Simulation.expression.like(like), Simulation.alpha_label.like(like)))
    rows = session.execute(stmt.order_by(Simulation.created_at.desc(), Simulation.id.desc())).scalars().all()
    if universe:  # stored inside the JSON settings; filter in Python (per-user lists are small)
        rows = [r for r in rows if (r.settings or {}).get("universe") == universe]
    total = len(rows)
    page = rows[offset : offset + limit]
    return SimulationListOut(items=[to_out(s, queue_position(session, s)) for s in page], total=total)


@router.get("/{sim_id}", response_model=SimulationDetailOut, summary="Simulation details")
def get_simulation(sim_id: str, user: User = Depends(current_user), session: Session = Depends(get_db)) -> SimulationDetailOut:
    sim = get_owned(session, user, sim_id)
    base = to_out(sim, queue_position(session, sim))
    return SimulationDetailOut(
        **base.model_dump(),
        settings=sim.settings,
        methodology=FIXED,
        data_fingerprint=sim.data_fingerprint,
        code_commit=sim.code_commit,
        studio_version=sim.studio_version,
    )


class SeriesOut(BaseModel):
    simulation_id: str
    resolution: Literal["1h", "1d"]
    t: list[int]
    equity: list[float]
    notes: list[str]


@router.get("/{sim_id}/result", response_model=SeriesOut, summary="Equity curve")
def get_result(
    sim_id: str,
    resolution: Literal["1h", "1d"] = "1h",
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> SeriesOut:
    sim = get_owned(session, user, sim_id)
    stored = session.get(SimulationResult, sim.id)
    if stored is None:
        raise Conflict("this simulation has no result yet", code="result_not_ready")
    t, v, meta = series.decode(stored.series_gz)
    if resolution == "1d":
        t, v = series.downsample_daily(t, v)
    return SeriesOut(
        simulation_id=sim.id,
        resolution=resolution,
        t=[int(x) for x in t],
        equity=[round(float(x), 6) for x in v],
        notes=list(meta.get("notes", [])),
    )


@router.post("/{sim_id}/cancel", response_model=SimulationOut, summary="Cancel a queued simulation")
def cancel(sim_id: str, user: User = Depends(current_user), session: Session = Depends(get_db)) -> SimulationOut:
    sim = get_owned(session, user, sim_id)
    with immediate_transaction(session):
        session.refresh(sim)
        if sim.status != PENDING:
            raise Conflict("only queued simulations can be cancelled", code="not_cancellable")
        sim.status = "failed"
        sim.error_code = "cancelled"
        sim.error_message = "cancelled by you before it started"
        sim.finished_at = utcnow()
    return to_out(sim)
