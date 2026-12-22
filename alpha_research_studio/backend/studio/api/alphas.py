"""Alpha library: private, versioned alphas (signed-in users only, scoped to the owner).

An alpha has a name and a hypothesis and an append-only list of expression versions.
Changing the expression appends a version, so earlier simulations keep pointing at the
exact expression they ran. Deleting an alpha keeps its simulations (they hold their own
expression snapshot) but detaches them.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import Settings
from ..db import COMPLETED, Alpha, AlphaVersion, Simulation, User, get_db, immediate_transaction
from ..db.types import utcnow
from ..errors import Conflict, NotFound, StudioError, TooManyRequests
from .deps import current_user, settings_dep, user_rate_limited
from .expressions import run_validation

router = APIRouter(
    prefix="/alphas", tags=["alphas"], dependencies=[Depends(user_rate_limited("user_default", "rate_default_per_min"))]
)


def _clean_name(v: str) -> str:
    v = " ".join(v.split())
    if not v:
        raise ValueError("name must not be empty")
    return v


class AlphaCreateIn(BaseModel):
    name: str = Field(..., max_length=120)
    hypothesis: str = Field("", max_length=5000)
    expression: str = Field(..., max_length=20_000)
    note: str = Field("", max_length=500)

    _name = field_validator("name")(_clean_name)


class AlphaUpdateIn(BaseModel):
    name: str | None = Field(None, max_length=120)
    hypothesis: str | None = Field(None, max_length=5000)

    @field_validator("name")
    @classmethod
    def _n(cls, v: str | None) -> str | None:
        return None if v is None else _clean_name(v)


class VersionIn(BaseModel):
    expression: str = Field(..., max_length=20_000)
    note: str = Field("", max_length=500)


class DuplicateIn(BaseModel):
    name: str | None = Field(None, max_length=120)


class VersionOut(BaseModel):
    id: str
    version: int
    expression: str
    note: str
    created_at: datetime


class MetricsOut(BaseModel):
    simulation_id: str
    universe: str
    start: str
    end: str
    cost_bps: float
    sharpe: float | None
    turnover: float | None
    fitness: float | None
    max_drawdown: float | None
    finished_at: datetime | None


class AlphaOut(BaseModel):
    id: str
    name: str
    hypothesis: str
    created_at: datetime
    updated_at: datetime
    latest_version: VersionOut
    n_versions: int
    n_simulations: int
    last_result: MetricsOut | None


class AlphaDetailOut(AlphaOut):
    versions: list[VersionOut]


class AlphaListOut(BaseModel):
    items: list[AlphaOut]
    total: int


def _version_out(v: AlphaVersion) -> VersionOut:
    return VersionOut(id=v.id, version=v.version, expression=v.expression, note=v.note, created_at=v.created_at)


def _metrics_out(s: Simulation) -> MetricsOut:
    st = s.settings or {}
    return MetricsOut(
        simulation_id=s.id,
        universe=st.get("universe", ""),
        start=st.get("start", ""),
        end=st.get("end", ""),
        cost_bps=float(st.get("cost_bps", 0.0)),
        sharpe=s.sharpe,
        turnover=s.turnover,
        fitness=s.fitness,
        max_drawdown=s.max_drawdown,
        finished_at=s.finished_at,
    )


def _latest(session: Session, alpha_id: str) -> AlphaVersion:
    return session.execute(
        select(AlphaVersion).where(AlphaVersion.alpha_id == alpha_id).order_by(AlphaVersion.version.desc()).limit(1)
    ).scalar_one()


def _alpha_out(session: Session, a: Alpha, detail: bool = False) -> AlphaOut | AlphaDetailOut:
    versions = session.execute(
        select(AlphaVersion).where(AlphaVersion.alpha_id == a.id).order_by(AlphaVersion.version.desc())
    ).scalars().all()
    n_sims = session.scalar(select(func.count()).select_from(Simulation).where(Simulation.alpha_id == a.id)) or 0
    last = session.execute(
        select(Simulation)
        .where(Simulation.alpha_id == a.id, Simulation.status == COMPLETED)
        .order_by(Simulation.finished_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    base = dict(
        id=a.id,
        name=a.name,
        hypothesis=a.hypothesis,
        created_at=a.created_at,
        updated_at=a.updated_at,
        latest_version=_version_out(versions[0]),
        n_versions=len(versions),
        n_simulations=int(n_sims),
        last_result=_metrics_out(last) if last else None,
    )
    if detail:
        return AlphaDetailOut(**base, versions=[_version_out(v) for v in versions])
    return AlphaOut(**base)


def get_owned_alpha(session: Session, user: User, alpha_id: str) -> Alpha:
    a = session.get(Alpha, alpha_id) if len(alpha_id) <= 32 else None
    if a is None or a.user_id != user.id:
        raise NotFound("alpha not found", code="alpha_not_found")
    return a


def _canonical_or_422(expression: str, settings: Settings) -> str:
    checked = run_validation(expression, settings)
    if not checked.valid or not checked.canonical:
        first = checked.errors[0]
        raise StudioError(
            first.message,
            code="invalid_expression",
            status_code=422,
            span=first.span,
            details={"diagnostics": [d.to_dict() for d in checked.diagnostics]},
        )
    return checked.canonical


def _check_alpha_quota(session: Session, user: User, settings: Settings) -> None:
    n = session.scalar(select(func.count()).select_from(Alpha).where(Alpha.user_id == user.id)) or 0
    if n >= settings.user_max_alphas:
        raise TooManyRequests(
            f"your library is limited to {settings.user_max_alphas} alphas; delete some first",
            code="alpha_limit",
        )


@router.get("", response_model=AlphaListOut, summary="Your alphas, most recently updated first")
def list_alphas(
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
    q: str | None = Query(None, max_length=200, description="substring of name, hypothesis or latest expression"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=100_000),
) -> AlphaListOut:
    rows = session.execute(
        select(Alpha).where(Alpha.user_id == user.id).order_by(Alpha.updated_at.desc(), Alpha.id.desc())
    ).scalars().all()
    if q:
        needle = q.lower()
        rows = [
            a
            for a in rows
            if needle in a.name.lower() or needle in a.hypothesis.lower() or needle in _latest(session, a.id).expression.lower()
        ]
    page = rows[offset : offset + limit]
    return AlphaListOut(items=[_alpha_out(session, a) for a in page], total=len(rows))


@router.post("", response_model=AlphaDetailOut, status_code=status.HTTP_201_CREATED, summary="Save a new alpha")
def create_alpha(
    body: AlphaCreateIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
    settings: Settings = Depends(settings_dep),
) -> AlphaDetailOut:
    canonical = _canonical_or_422(body.expression, settings)
    with immediate_transaction(session):
        _check_alpha_quota(session, user, settings)
        now = utcnow()
        a = Alpha(user_id=user.id, name=body.name, hypothesis=body.hypothesis.strip(), created_at=now, updated_at=now)
        session.add(a)
        session.flush()
        session.add(AlphaVersion(alpha_id=a.id, user_id=user.id, version=1, expression=canonical, note=body.note.strip(), created_at=now))
    return _alpha_out(session, a, detail=True)


@router.get("/{alpha_id}", response_model=AlphaDetailOut, summary="Alpha with all versions")
def get_alpha(alpha_id: str, user: User = Depends(current_user), session: Session = Depends(get_db)) -> AlphaDetailOut:
    return _alpha_out(session, get_owned_alpha(session, user, alpha_id), detail=True)


@router.patch("/{alpha_id}", response_model=AlphaDetailOut, summary="Rename or edit the hypothesis")
def update_alpha(
    alpha_id: str, body: AlphaUpdateIn, user: User = Depends(current_user), session: Session = Depends(get_db)
) -> AlphaDetailOut:
    a = get_owned_alpha(session, user, alpha_id)
    with immediate_transaction(session):
        session.refresh(a)
        if body.name is not None:
            a.name = body.name
        if body.hypothesis is not None:
            a.hypothesis = body.hypothesis.strip()
        a.updated_at = utcnow()
    return _alpha_out(session, a, detail=True)


@router.post(
    "/{alpha_id}/versions",
    response_model=AlphaDetailOut,
    status_code=status.HTTP_201_CREATED,
    summary="Save a new expression version",
)
def add_version(
    alpha_id: str,
    body: VersionIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
    settings: Settings = Depends(settings_dep),
) -> AlphaDetailOut:
    a = get_owned_alpha(session, user, alpha_id)
    canonical = _canonical_or_422(body.expression, settings)
    with immediate_transaction(session):
        latest = _latest(session, a.id)
        if latest.expression == canonical:
            raise Conflict("the expression is the same as the latest version", code="version_unchanged")
        if latest.version >= settings.alpha_max_versions:
            raise TooManyRequests(f"an alpha can have at most {settings.alpha_max_versions} versions", code="version_limit")
        now = utcnow()
        session.add(
            AlphaVersion(alpha_id=a.id, user_id=user.id, version=latest.version + 1, expression=canonical, note=body.note.strip(), created_at=now)
        )
        a.updated_at = now
    return _alpha_out(session, a, detail=True)


@router.post(
    "/{alpha_id}/duplicate",
    response_model=AlphaDetailOut,
    status_code=status.HTTP_201_CREATED,
    summary="Copy the latest version into a new alpha",
)
def duplicate_alpha(
    alpha_id: str,
    body: DuplicateIn | None = None,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
    settings: Settings = Depends(settings_dep),
) -> AlphaDetailOut:
    src = get_owned_alpha(session, user, alpha_id)
    name = _clean_name(body.name) if body and body.name else f"{src.name} (copy)"[:120]
    with immediate_transaction(session):
        _check_alpha_quota(session, user, settings)
        latest = _latest(session, src.id)
        now = utcnow()
        a = Alpha(user_id=user.id, name=name, hypothesis=src.hypothesis, created_at=now, updated_at=now)
        session.add(a)
        session.flush()
        session.add(
            AlphaVersion(
                alpha_id=a.id,
                user_id=user.id,
                version=1,
                expression=latest.expression,
                note=f"copied from {src.name} v{latest.version}"[:500],
                created_at=now,
            )
        )
    return _alpha_out(session, a, detail=True)


@router.delete("/{alpha_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete an alpha (its simulations are kept)")
def delete_alpha(alpha_id: str, user: User = Depends(current_user), session: Session = Depends(get_db)) -> Response:
    a = get_owned_alpha(session, user, alpha_id)
    with immediate_transaction(session):
        # Detach explicitly (do not rely on ON DELETE SET NULL being enforced by every backend).
        session.execute(
            Simulation.__table__.update()
            .where(Simulation.alpha_id == a.id)
            .values(alpha_id=None, alpha_version_id=None)
        )
        session.delete(a)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
