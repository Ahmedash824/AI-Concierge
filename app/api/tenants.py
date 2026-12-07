"""Public, read-only tenant info used by the guest UI and widget."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import get_tenant
from app.tenants.loader import Tenant

router = APIRouter(prefix="/api/v1", tags=["tenants"])


@router.get("/{tenant}/config")
def tenant_config(t: Annotated[Tenant, Depends(get_tenant)]) -> dict:
    cfg = t.config
    return {
        "id": cfg.id,
        "name": cfg.name.model_dump(exclude_none=True),
        "tagline": cfg.tagline.model_dump(exclude_none=True) if cfg.tagline else None,
        "languages": cfg.languages,
        "default_language": cfg.default_language,
        "greeting": cfg.greeting.model_dump(exclude_none=True),
        "branding": cfg.branding.model_dump(),
        # Contact channels of departments are internal; only expose names.
        "departments": [{"id": d.id, "name": d.name.model_dump(exclude_none=True)} for d in cfg.departments],
    }


@router.get("/{tenant}/catalog")
def tenant_catalog(t: Annotated[Tenant, Depends(get_tenant)]) -> dict:
    return t.catalog.model_dump(mode="json", exclude_none=True)
