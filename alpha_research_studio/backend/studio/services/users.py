"""User accounts (created automatically on first Google sign-in)."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..db import Alpha, Simulation, User, immediate_transaction
from ..db.types import utcnow
from ..errors import Forbidden
from ..security import Identity

#: Refresh ``last_seen_at`` / profile at most this often, to avoid a write per request.
_TOUCH_INTERVAL = timedelta(minutes=5)


def upsert_user(session: Session, identity: Identity) -> tuple[User, bool]:
    """Return ``(user, created)``. Creates the account on first sign-in.

    The common path is a plain read. Writes (create, profile refresh) run in a write-locked
    transaction: on SQLite a read transaction that later writes cannot wait for the lock
    (``database is locked``), so the row is re-read under ``BEGIN IMMEDIATE`` instead.
    """
    stmt = select(User).where(User.provider == identity.provider, User.provider_sub == identity.sub)
    user = session.scalars(stmt).first()
    if user is not None and not _needs_touch(user, identity):
        return user, False
    created = False
    with immediate_transaction(session):
        user = session.scalars(stmt).first()
        now = utcnow()
        if user is None:
            user = User(
                provider=identity.provider,
                provider_sub=identity.sub,
                email=identity.email,
                name=identity.name,
                created_at=now,
                last_seen_at=now,
            )
            session.add(user)
            created = True
        else:
            user.email = identity.email
            if identity.name:
                user.name = identity.name
            user.last_seen_at = now
    return user, created


def _needs_touch(user: User, identity: Identity) -> bool:
    changed = user.email != identity.email or bool(identity.name and user.name != identity.name)
    return changed or utcnow() - user.last_seen_at > _TOUCH_INTERVAL


def ensure_active(user: User) -> User:
    if user.disabled:
        raise Forbidden("this account is disabled", code="account_disabled")
    return user


def delete_account(session: Session, user: User) -> None:
    """Delete the user and every alpha and simulation they own."""
    session.execute(delete(Simulation).where(Simulation.user_id == user.id))
    session.execute(delete(Alpha).where(Alpha.user_id == user.id))
    session.delete(user)
    session.commit()
