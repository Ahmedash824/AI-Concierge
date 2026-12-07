"""FastAPI dependencies. Shared services live on `app.state` (built once in `create_app`)."""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.base import Database
from app.tenants.loader import Tenant, TenantInvalid, TenantNotFound, TenantRegistry


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_registry(request: Request) -> TenantRegistry:
    return request.app.state.registry


def get_db(request: Request) -> Iterator[Session]:
    db: Database = request.app.state.db
    yield from db.session()


def get_tenant(tenant: str, request: Request) -> Tenant:
    try:
        return get_registry(request).get(tenant)
    except TenantNotFound:
        raise HTTPException(status_code=404, detail="tenant not found") from None
    except TenantInvalid:
        raise HTTPException(status_code=503, detail="tenant configuration is invalid") from None
