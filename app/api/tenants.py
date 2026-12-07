"""Public, read-only tenant info used by the guest UI and widget."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.api.deps import get_tenant
from app.tenants.loader import Tenant

router = APIRouter(prefix="/api/v1", tags=["tenants"])


def _asset_url(t: Tenant, value: str | None) -> str | None:
    if not value:
        return None
    if value.startswith(("http://", "https://", "/")):
        return value
    return f"/t/{t.id}/{value.removeprefix('./')}"


def public_config(t: Tenant) -> dict[str, Any]:
    cfg = t.config
    branding = cfg.branding.model_dump()
    branding["logo"] = _asset_url(t, cfg.branding.logo)
    branding["hero_image"] = _asset_url(t, cfg.branding.hero_image)
    return {
        "id": cfg.id,
        "name": cfg.name.model_dump(exclude_none=True),
        "tagline": cfg.tagline.model_dump(exclude_none=True) if cfg.tagline else None,
        "languages": cfg.languages,
        "default_language": cfg.default_language,
        "greeting": cfg.greeting.model_dump(exclude_none=True),
        "branding": branding,
        "contact": cfg.contact,
        # Contact channels of departments are internal; only expose names.
        "departments": [{"id": d.id, "name": d.name.model_dump(exclude_none=True)} for d in cfg.departments],
    }


def public_catalog(t: Tenant) -> dict[str, Any]:
    data = t.catalog.model_dump(mode="json", exclude_none=True)
    for item in data["items"]:
        item["image"] = _asset_url(t, item.get("image"))
    return data


@router.get("/{tenant}/config")
def tenant_config(t: Annotated[Tenant, Depends(get_tenant)]) -> dict:
    return public_config(t)


@router.get("/{tenant}/catalog")
def tenant_catalog(t: Annotated[Tenant, Depends(get_tenant)]) -> dict:
    return public_catalog(t)
