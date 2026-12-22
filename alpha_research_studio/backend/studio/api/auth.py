"""Account endpoints. Sign-in itself happens in Auth.js (Google) on the frontend."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ..config import Settings
from ..db import get_db
from ..db.models import User
from ..errors import StudioError, Unauthorized
from ..security import identity_from_request
from ..services.quotas import quota_usage
from ..services.users import delete_account, ensure_active, upsert_user
from .deps import current_user, rate_limited, settings_dep, user_rate_limited
from ..schemas import DeleteAccountIn, MeOut, SyncOut, UserOut

router = APIRouter(prefix="/auth", tags=["account"])


@router.post(
    "/sync",
    response_model=SyncOut,
    dependencies=[Depends(rate_limited("auth_sync", "rate_sync_per_min"))],
    summary="Create the account on first Google sign-in, or refresh its profile",
)
def sync(
    request: Request,
    session: Session = Depends(get_db),
    settings: Settings = Depends(settings_dep),
) -> SyncOut:
    identity = identity_from_request(request, settings)
    if identity is None:
        raise Unauthorized("identity token required", code="sign_in_required")
    user, created = upsert_user(session, identity)
    ensure_active(user)
    return SyncOut(user=UserOut.model_validate(user), created=created)


@router.get("/me", response_model=MeOut, summary="Current user and quota usage")
def me(
    user: User = Depends(user_rate_limited("user_default", "rate_default_per_min")), session: Session = Depends(get_db)
) -> MeOut:
    return MeOut(user=UserOut.model_validate(user), quota=quota_usage(session, user.id))


@router.delete("/account", status_code=204, summary="Delete the account and all its data")
def delete_my_account(
    body: DeleteAccountIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> None:
    if body.confirm != "DELETE":
        raise StudioError('confirmation must be exactly "DELETE"', code="confirmation_required")
    delete_account(session, user)
