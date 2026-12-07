"""Guest-facing pages: landing + chat (`/t/{tenant}`), tenant assets, and the embeddable widget."""

from __future__ import annotations

import json
import mimetypes
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from app.api.deps import get_tenant
from app.api.tenants import public_catalog, public_config
from app.tenants.loader import Tenant

WEB = Path(__file__).resolve().parents[1] / "web"
router = APIRouter(include_in_schema=False)
ASSET_TYPES = {".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico"}


@lru_cache
def _template(name: str) -> str:
    return (WEB / "templates" / name).read_text(encoding="utf-8")


def _json_for_script(data: object) -> str:
    """JSON safe to inline inside <script> (no closing tags / HTML comments)."""
    return json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


@router.get("/t/{tenant}", response_class=HTMLResponse)
def guest_page(request: Request, t: Annotated[Tenant, Depends(get_tenant)]) -> HTMLResponse:
    settings = request.app.state.settings
    boot = {
        "tenant": public_config(t),
        "catalog": public_catalog(t),
        "debug": settings.debug,
    }
    cfg = t.config
    html = (
        _template("guest.html")
        .replace("__TITLE__", _escape(cfg.name.get(cfg.default_language)))
        .replace("__THEME__", cfg.branding.primary_color)
        .replace("__LANG__", cfg.default_language)
        .replace("__DIR__", "rtl" if cfg.default_language == "ar" else "ltr")
        .replace("__BOOT__", _json_for_script(boot))
    )
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


@router.get("/t/{tenant}/assets/{path:path}")
def tenant_asset(path: str, t: Annotated[Tenant, Depends(get_tenant)]) -> FileResponse:
    base = (t.root / "assets").resolve()
    target = (base / path).resolve()
    if not target.is_relative_to(base) or not target.is_file() or target.suffix.lower() not in ASSET_TYPES:
        raise HTTPException(status_code=404)
    media = "image/svg+xml" if target.suffix.lower() == ".svg" else mimetypes.guess_type(target.name)[0]
    headers = {
        "Cache-Control": "public, max-age=3600",
        "X-Content-Type-Options": "nosniff",
        # uploaded SVGs must never run scripts if opened directly
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src data:",
    }
    return FileResponse(target, media_type=media, headers=headers)


@router.get("/widget.js")
def widget_js() -> FileResponse:
    return FileResponse(
        WEB / "static" / "widget.js",
        media_type="application/javascript",
        headers={"Cache-Control": "public, max-age=600"},
    )


@router.get("/")
def root(request: Request):  # noqa: ANN201
    ids = request.app.state.registry.list_ids()
    if len(ids) == 1:
        return RedirectResponse(f"/t/{ids[0]}")
    links = "".join(f'<li><a href="/t/{i}">{i}</a></li>' for i in ids)
    return HTMLResponse(
        f"<!doctype html><meta charset=utf-8><title>AI Concierge</title><h1>AI Concierge</h1><ul>{links}</ul>"
    )


def _escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
