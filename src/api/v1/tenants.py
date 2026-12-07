"""Public, read-only tenant info used by the guest UI and widget."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from api.v1.deps import GuestTenant, tenant_controller
from controllers.TenantController import TenantController

router = APIRouter(prefix="/api/v1", tags=["tenants"])
Ctl = Annotated[TenantController, Depends(tenant_controller)]


@router.get("/{tenant}/config")
def tenant_config(t: GuestTenant, ctl: Ctl) -> dict:
    return ctl.public_config(t)


@router.get("/{tenant}/catalog")
def tenant_catalog(t: GuestTenant, ctl: Ctl) -> dict:
    return ctl.public_catalog(t)
