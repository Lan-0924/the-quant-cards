"""Shared response/request schemas (API contract)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ErrorBody(BaseModel):
    code: str
    message: str
    span: list[int] | None = None
    details: dict | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class QuotaUsage(BaseModel):
    running: int
    queued: int
    today: int
    max_running: int
    max_queued: int
    daily_limit: int


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    name: str | None
    provider: str
    created_at: datetime


class MeOut(BaseModel):
    user: UserOut
    quota: QuotaUsage


class SyncOut(BaseModel):
    user: UserOut
    created: bool


class DeleteAccountIn(BaseModel):
    confirm: str = Field(..., description='Must be exactly "DELETE".')
