"""FastAPI dependencies. Shared services live on `app.state` (built once in `create_app`)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from controllers.AdminController import COOKIE, CSRF_HEADER, AdminController
from controllers.DataController import DataController
from controllers.HandoffController import HandoffController
from controllers.NLPController import NLPController
from controllers.TenantController import TenantController
from core.config import Settings
from models.database import Database
from models.TenantModel import Tenant, TenantRegistry


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_registry(request: Request) -> TenantRegistry:
    return request.app.state.registry


def get_db(request: Request) -> Iterator[Session]:
    db: Database = request.app.state.db
    yield from db.session()


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


# --- controllers --------------------------------------------------------------------------------------
def tenant_controller(request: Request) -> TenantController:
    return TenantController(request.app.state)


def data_controller(request: Request) -> DataController:
    return DataController(request.app.state)


def nlp_controller(request: Request) -> NLPController:
    return NLPController(request.app.state)


def handoff_controller(request: Request) -> HandoffController:
    return HandoffController(request.app.state)


def admin_controller(request: Request) -> AdminController:
    return AdminController(request.app.state)


# --- tenants & auth -----------------------------------------------------------------------------------
def get_tenant(tenant: str, request: Request) -> Tenant:
    return TenantController(request.app.state).get_public(tenant)


def admin_tenant(tenant: str, request: Request) -> Tenant:
    return TenantController(request.app.state).get_for_admin(tenant)


def require_admin(request: Request) -> None:
    AdminController(request.app.state).authorize(
        request.cookies.get(COOKIE), request.method, request.headers.get(CSRF_HEADER)
    )


DB = Annotated[Session, Depends(get_db)]
GuestTenant = Annotated[Tenant, Depends(get_tenant)]
AdminTenant = Annotated[Tenant, Depends(admin_tenant)]
Admin = Depends(require_admin)
