from __future__ import annotations

from pydantic import BaseModel

from models.enums.RequestStatusEnum import RequestStatusEnum


class LoginIn(BaseModel):
    password: str


class StatusIn(BaseModel):
    """Body of `PATCH /api/admin/tenants/{tenant}/requests/{reference}`."""

    status: RequestStatusEnum
