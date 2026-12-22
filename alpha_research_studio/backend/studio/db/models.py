"""SQLAlchemy models.

Tenancy rule: every table holding user data carries ``user_id`` and every query in the
service layer filters on it. Simulation rows are immutable snapshots: they store the exact
canonical expression, settings, data fingerprint and code commit used, so editing or
deleting an alpha never rewrites history.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from .types import UTCDateTime, new_id, utcnow


class Base(DeclarativeBase):
    pass


# Job statuses (stored as plain strings for portability).
PENDING = "pending"
RUNNING = "running"
COMPLETED = "completed"
FAILED = "failed"
JOB_STATUSES = (PENDING, RUNNING, COMPLETED, FAILED)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("provider", "provider_sub", name="uq_users_provider_sub"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_sub: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utcnow)
    disabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Alpha(Base):
    __tablename__ = "alphas"
    __table_args__ = (Index("ix_alphas_user_updated", "user_id", "updated_at"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    hypothesis: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utcnow)

    versions: Mapped[list["AlphaVersion"]] = relationship(
        back_populates="alpha",
        order_by="AlphaVersion.version",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class AlphaVersion(Base):
    """Immutable expression snapshot. Editing an alpha's expression appends a version."""

    __tablename__ = "alpha_versions"
    __table_args__ = (UniqueConstraint("alpha_id", "version", name="uq_alpha_versions_alpha_version"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    alpha_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("alphas.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    expression: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utcnow)

    alpha: Mapped[Alpha] = relationship(back_populates="versions")


class Simulation(Base):
    __tablename__ = "simulations"
    __table_args__ = (
        Index("ix_simulations_user_created", "user_id", "created_at"),
        Index("ix_simulations_status_created", "status", "created_at"),
        Index("ix_simulations_group", "group_id"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    alpha_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("alphas.id", ondelete="SET NULL"), nullable=True, index=True
    )
    alpha_version_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("alpha_versions.id", ondelete="SET NULL"), nullable=True
    )
    #: Snapshot of the alpha name and version number at submission (display only).
    alpha_label: Mapped[str | None] = mapped_column(String(200), nullable=True)
    group_id: Mapped[str | None] = mapped_column(String(32), nullable=True)

    expression: Mapped[str] = mapped_column(Text, nullable=False)
    #: QuantCard alpha id of the canonical expression (sha256(canonical)[:16]).
    expression_id: Mapped[str | None] = mapped_column(String(16), nullable=True)
    settings: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    status: Mapped[str] = mapped_column(String(16), nullable=False, default=PENDING)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    worker_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    data_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    code_commit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    studio_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    n_symbols: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # The four primary metrics (from QuantCard PerformanceMetrics).
    sharpe: Mapped[float | None] = mapped_column(Float, nullable=True)
    turnover: Mapped[float | None] = mapped_column(Float, nullable=True)
    fitness: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_drawdown: Mapped[float | None] = mapped_column(Float, nullable=True)
    #: Supporting facts shown in the simulation information panel (not primary metrics).
    periods: Mapped[int | None] = mapped_column(Integer, nullable=True)
    first_bar: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    last_bar: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class SimulationResult(Base):
    """Large result payloads, kept out of the list queries."""

    __tablename__ = "simulation_results"

    simulation_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("simulations.id", ondelete="CASCADE"), primary_key=True
    )
    #: Compressed numpy ``.npz`` (no pickle): ``t`` epoch seconds, ``equity`` float32, ``meta``
    #: JSON bytes. See ``studio.simulation.series``.
    series_gz: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    n_points: Mapped[int] = mapped_column(Integer, nullable=False)


class JobMetrics(Base):
    """Resource usage per executed job (feeds admission control and capacity planning)."""

    __tablename__ = "job_metrics"
    __table_args__ = (Index("ix_job_metrics_finished", "finished_at"),)

    simulation_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("simulations.id", ondelete="CASCADE"), primary_key=True
    )
    finished_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utcnow)
    wall_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    cpu_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    peak_rss_mb: Mapped[float | None] = mapped_column(Float, nullable=True)
    cache_hits: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cache_misses: Mapped[int | None] = mapped_column(Integer, nullable=True)
    worker_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


class ComputeLedger(Base):
    """Daily global compute accounting, independent of user rows (survives deletions)."""

    __tablename__ = "compute_ledger"

    day: Mapped[str] = mapped_column(String(10), primary_key=True)  # YYYY-MM-DD (UTC)
    jobs_admitted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    compute_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)


class WorkerHeartbeat(Base):
    __tablename__ = "worker_heartbeats"

    worker_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    hostname: Mapped[str] = mapped_column(String(255), nullable=False)
    pid: Mapped[int] = mapped_column(Integer, nullable=False)
    concurrency: Mapped[int] = mapped_column(Integer, nullable=False)
    busy: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utcnow)
