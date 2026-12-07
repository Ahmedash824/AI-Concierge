"""Tenant info for guests (public config/catalog, assets) and tenant editing for the admin panel."""

from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from pydantic import ValidationError

from controllers.BaseController import BaseController
from models.enums.ResponseEnums import ResponseSignal
from models.TenantFilesModel import safe_filename, save_catalog, save_config
from models.TenantModel import Tenant, TenantError, TenantInvalid, TenantNotFound

ASSET_TYPES = {".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico"}
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024


def validation_error(exc: Exception) -> HTTPException:
    if isinstance(exc, ValidationError):
        msgs = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()[:8]]
        return HTTPException(422, "; ".join(msgs))
    return HTTPException(422, str(exc))


class TenantController(BaseController):
    # --- lookup ---------------------------------------------------------------------------------------
    def get_public(self, tenant_id: str) -> Tenant:
        """Tenant for guest endpoints (invalid files -> 503, details stay in the logs)."""
        try:
            return self.registry.get(tenant_id)
        except TenantNotFound:
            raise HTTPException(status_code=404, detail=ResponseSignal.TENANT_NOT_FOUND.value) from None
        except TenantInvalid:
            raise HTTPException(status_code=503, detail=ResponseSignal.TENANT_INVALID.value) from None

    def get_for_admin(self, tenant_id: str) -> Tenant:
        """Tenant for admin endpoints (invalid files -> 409 with the validation message)."""
        try:
            return self.registry.get(tenant_id)
        except TenantNotFound:
            raise HTTPException(404, ResponseSignal.TENANT_NOT_FOUND.value) from None
        except TenantInvalid as exc:
            raise HTTPException(409, f"tenant files are invalid: {exc}") from None

    # --- public views ---------------------------------------------------------------------------------
    @staticmethod
    def asset_url(t: Tenant, value: str | None) -> str | None:
        if not value:
            return None
        if value.startswith(("http://", "https://", "/")):
            return value
        return f"/t/{t.id}/{value.removeprefix('./')}"

    def public_config(self, t: Tenant) -> dict[str, Any]:
        cfg = t.config
        branding = cfg.branding.model_dump()
        branding["logo"] = self.asset_url(t, cfg.branding.logo)
        branding["hero_image"] = self.asset_url(t, cfg.branding.hero_image)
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

    def public_catalog(self, t: Tenant) -> dict[str, Any]:
        data = t.catalog.model_dump(mode="json", exclude_none=True)
        for item in data["items"]:
            item["image"] = self.asset_url(t, item.get("image"))
        return data

    @staticmethod
    def asset_file(t: Tenant, path: str) -> tuple[Path, str | None]:
        """Resolve a file under the tenant's `assets/` (no traversal, images only) and its media type."""
        base = (t.root / "assets").resolve()
        target = (base / path).resolve()
        if not target.is_relative_to(base) or not target.is_file() or target.suffix.lower() not in ASSET_TYPES:
            raise HTTPException(status_code=404)
        media = "image/svg+xml" if target.suffix.lower() == ".svg" else mimetypes.guess_type(target.name)[0]
        return target, media

    # --- admin ------------------------------------------------------------------------------------------
    def overview(self) -> list[dict[str, Any]]:
        out = []
        for tid, t in self.registry.load_all().items():
            row: dict[str, Any] = {"id": tid, "index": self.state.indexes.status(tid)}
            if isinstance(t, TenantError):
                row["error"] = str(t)
            else:
                row["name"] = t.config.name.model_dump(exclude_none=True)
            out.append(row)
        return out

    @staticmethod
    def detail(t: Tenant) -> dict[str, Any]:
        return {
            "config": t.config.model_dump(mode="json", exclude_none=True),
            "catalog": t.catalog.model_dump(mode="json", exclude_none=True),
        }

    @staticmethod
    def save_config(t: Tenant, body: dict[str, Any]) -> dict[str, Any]:
        try:
            cfg = save_config(t, body)
        except (ValidationError, TenantInvalid) as exc:
            raise validation_error(exc) from None
        return {"ok": True, "config": cfg.model_dump(mode="json", exclude_none=True)}

    @staticmethod
    def save_catalog(t: Tenant, body: dict[str, Any]) -> int:
        """Validate and write catalog.yaml; returns the number of items."""
        try:
            catalog = save_catalog(t, body)
        except (ValidationError, TenantInvalid) as exc:
            raise validation_error(exc) from None
        return len(catalog.items)

    @staticmethod
    def save_asset(t: Tenant, filename: str | None, data: bytes) -> dict[str, str]:
        name = safe_filename(filename or "image")
        if f".{name.rsplit('.', 1)[-1]}" not in IMAGE_TYPES:
            raise HTTPException(415, f"allowed: {', '.join(sorted(IMAGE_TYPES))}")
        if len(data) > MAX_IMAGE_BYTES:
            raise HTTPException(413, ResponseSignal.IMAGE_TOO_LARGE.value)
        target = t.root / "assets" / name
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(data)
        return {"path": f"assets/{name}", "url": f"/t/{t.id}/assets/{name}"}
