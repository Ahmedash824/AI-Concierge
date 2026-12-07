"""Admin API (single admin per deployment). Auth: signed HttpOnly cookie; writes also need a custom header."""

from __future__ import annotations

import asyncio
import io
import logging
from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.pages import WEB
from app.core.ratelimit import RateLimiter
from app.core.security import make_token, verify_password, verify_token
from app.db.models import REQUEST_STATUSES, ServiceRequest
from app.rag.loaders import SUPPORTED_SUFFIXES
from app.services import analytics
from app.tenants.loader import Tenant, TenantError, TenantInvalid, TenantNotFound
from app.tenants.writer import knowledge_path, list_knowledge, safe_filename, save_catalog, save_config

log = logging.getLogger(__name__)
COOKIE = "concierge_admin"
CSRF_HEADER = "x-concierge-admin"
MAX_KNOWLEDGE_BYTES = 20 * 1024 * 1024
MAX_IMAGE_BYTES = 5 * 1024 * 1024
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif"}

router = APIRouter(prefix="/api/admin", tags=["admin"])
page_router = APIRouter(include_in_schema=False)


# --- auth -------------------------------------------------------------------------------------------
def _settings(request: Request):  # noqa: ANN202
    return request.app.state.settings


def _check_enabled(s) -> None:  # noqa: ANN001
    if not s.admin_password_hash:
        raise HTTPException(503, "admin disabled: set ADMIN_PASSWORD_HASH (python -m app.cli hash-password)")
    if s.environment == "prod" and s.secret_key in ("", "change-me"):
        raise HTTPException(503, "admin disabled: set a random SECRET_KEY")


def require_admin(request: Request) -> None:
    s = _settings(request)
    _check_enabled(s)
    if not verify_token(request.cookies.get(COOKIE), s.secret_key, password_hash=s.admin_password_hash):
        raise HTTPException(401, "login required")
    if request.method not in ("GET", "HEAD") and request.headers.get(CSRF_HEADER) != "1":
        raise HTTPException(403, "missing admin header")


Admin = Depends(require_admin)


class LoginIn(BaseModel):
    password: str


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response) -> dict:
    s = _settings(request)
    _check_enabled(s)
    limiter: RateLimiter = request.app.state.login_limiter
    key = f"login:{request.client.host if request.client else 'unknown'}"
    if limiter.blocked(key) is not None:
        raise HTTPException(429, "too many failed attempts, try again in a few minutes")
    if not verify_password(body.password, s.admin_password_hash):
        limiter.hit(key)  # only failures count
        raise HTTPException(401, "wrong password")
    response.set_cookie(
        COOKIE,
        make_token(s.secret_key, password_hash=s.admin_password_hash),
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
        max_age=12 * 3600,
        path="/",
    )
    return {"ok": True}


@router.post("/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me", dependencies=[Admin])
def me(request: Request) -> dict:
    s = _settings(request)
    from app.services.fields import FIELDS

    return {
        "ok": True,
        "llm": s.llm_provider,
        "embeddings": s.embedding_provider,
        "fields": list(FIELDS),
        "statuses": list(REQUEST_STATUSES),
    }


# --- tenants ----------------------------------------------------------------------------------------
def admin_tenant(tenant: str, request: Request) -> Tenant:
    try:
        return request.app.state.registry.get(tenant)
    except TenantNotFound:
        raise HTTPException(404, "tenant not found") from None
    except TenantInvalid as exc:
        raise HTTPException(409, f"tenant files are invalid: {exc}") from None


AdminTenant = Annotated[Tenant, Depends(admin_tenant)]


@router.get("/tenants", dependencies=[Admin])
def tenants(request: Request) -> list[dict]:
    out = []
    for tid, t in request.app.state.registry.load_all().items():
        row: dict[str, Any] = {"id": tid, "index": request.app.state.indexes.status(tid)}
        if isinstance(t, TenantError):
            row["error"] = str(t)
        else:
            row["name"] = t.config.name.model_dump(exclude_none=True)
        out.append(row)
    return out


@router.get("/tenants/{tenant}", dependencies=[Admin])
def tenant_detail(t: AdminTenant) -> dict:
    return {
        "config": t.config.model_dump(mode="json", exclude_none=True),
        "catalog": t.catalog.model_dump(mode="json", exclude_none=True),
    }


def _invalid(exc: Exception) -> HTTPException:
    if isinstance(exc, ValidationError):
        msgs = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()[:8]]
        return HTTPException(422, "; ".join(msgs))
    return HTTPException(422, str(exc))


@router.put("/tenants/{tenant}/config", dependencies=[Admin])
def put_config(t: AdminTenant, body: dict[str, Any]) -> dict:
    try:
        cfg = save_config(t, body)
    except (ValidationError, TenantInvalid) as exc:
        raise _invalid(exc) from None
    return {"ok": True, "config": cfg.model_dump(mode="json", exclude_none=True)}


@router.put("/tenants/{tenant}/catalog", dependencies=[Admin])
async def put_catalog(t: AdminTenant, body: dict[str, Any], request: Request) -> dict:
    try:
        catalog = save_catalog(t, body)
    except (ValidationError, TenantInvalid) as exc:
        raise _invalid(exc) from None
    # the catalog is part of the knowledge base: refresh the index so chat answers match right away
    job = _start_reindex(request, t.id, full=False)
    return {"ok": True, "items": len(catalog.items), "reindex": job}


@router.post("/tenants/{tenant}/assets", dependencies=[Admin])
async def upload_asset(t: AdminTenant, file: Annotated[UploadFile, File()]) -> dict:
    name = safe_filename(file.filename or "image")
    if f".{name.rsplit('.', 1)[-1]}" not in IMAGE_TYPES:
        raise HTTPException(415, f"allowed: {', '.join(sorted(IMAGE_TYPES))}")
    data = await file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "image larger than 5 MB")
    target = t.root / "assets" / name
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(data)
    return {"path": f"assets/{name}", "url": f"/t/{t.id}/assets/{name}"}


# --- knowledge & indexing -----------------------------------------------------------------------------
@router.get("/tenants/{tenant}/knowledge", dependencies=[Admin])
def knowledge(t: AdminTenant, request: Request) -> dict:
    return {
        "files": list_knowledge(t),
        "index": request.app.state.indexes.status(t.id),
        "job": request.app.state.index_jobs.get(t.id),
        "supported": sorted(SUPPORTED_SUFFIXES),
    }


@router.post("/tenants/{tenant}/knowledge", dependencies=[Admin])
async def upload_knowledge(t: AdminTenant, files: Annotated[list[UploadFile], File()]) -> dict:
    saved = []
    for f in files:
        name = safe_filename(f.filename or "file")
        if f".{name.rsplit('.', 1)[-1]}" not in SUPPORTED_SUFFIXES:
            raise HTTPException(415, f"{name}: allowed {', '.join(sorted(SUPPORTED_SUFFIXES))}")
        data = await f.read(MAX_KNOWLEDGE_BYTES + 1)
        if len(data) > MAX_KNOWLEDGE_BYTES:
            raise HTTPException(413, f"{name}: larger than 20 MB")
        target = knowledge_path(t, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        saved.append(name)
    return {"saved": saved}


@router.delete("/tenants/{tenant}/knowledge/{name:path}", dependencies=[Admin])
def delete_knowledge(t: AdminTenant, name: str) -> dict:
    try:
        target = knowledge_path(t, name)
    except TenantInvalid:
        raise HTTPException(400, "invalid file name") from None
    if not target.is_file():
        raise HTTPException(404, "file not found")
    target.unlink()
    return {"deleted": name}


def _start_reindex(request: Request, tenant_id: str, *, full: bool) -> dict:
    jobs: dict[str, dict] = request.app.state.index_jobs
    current = jobs.get(tenant_id)
    if current and current["status"] == "running":
        return current
    job = {"status": "running", "full": full, "started_at": datetime.now(UTC).isoformat()}
    jobs[tenant_id] = job

    async def run() -> None:
        try:
            report = await asyncio.to_thread(request.app.state.indexes.reindex, tenant_id, full=full)
            job.update(status="done", summary=report.summary(), errors=report.errors)
        except Exception as exc:
            log.exception("re-index of %s failed", tenant_id)
            job.update(status="error", summary=str(exc))
        job["finished_at"] = datetime.now(UTC).isoformat()

    task = asyncio.get_running_loop().create_task(run())
    request.app.state.background.add(task)
    task.add_done_callback(request.app.state.background.discard)
    return job


@router.post("/tenants/{tenant}/reindex", dependencies=[Admin])
async def reindex(t: AdminTenant, request: Request, full: bool = False) -> dict:
    return _start_reindex(request, t.id, full=full)


# --- conversations, requests, stats --------------------------------------------------------------------
@router.get("/tenants/{tenant}/conversations", dependencies=[Admin])
def conversations(
    t: AdminTenant,
    db: Annotated[Session, Depends(get_db)],
    start: date | None = None,
    end: date | None = None,
    offset: int = Query(0, ge=0),
) -> list[dict]:
    return analytics.list_conversations(db, t.id, start, end, offset=offset)


@router.get("/tenants/{tenant}/conversations/{session_id}", dependencies=[Admin])
def conversation(t: AdminTenant, session_id: str, db: Annotated[Session, Depends(get_db)]) -> list[dict]:
    return analytics.conversation(db, t.id, session_id)


@router.get("/tenants/{tenant}/requests", dependencies=[Admin])
def requests_(
    t: AdminTenant,
    db: Annotated[Session, Depends(get_db)],
    status: str | None = None,
    department: str | None = None,
    start: date | None = None,
    end: date | None = None,
) -> list[dict]:
    return analytics.list_requests(db, t.id, status=status, department=department, start=start, end=end)


class StatusIn(BaseModel):
    status: Literal["new", "in_progress", "done", "cancelled"]


@router.patch("/tenants/{tenant}/requests/{reference}", dependencies=[Admin])
def update_request(t: AdminTenant, reference: str, body: StatusIn, db: Annotated[Session, Depends(get_db)]) -> dict:
    assert body.status in REQUEST_STATUSES
    req = db.query(ServiceRequest).filter_by(tenant_id=t.id, reference=reference).one_or_none()
    if req is None:
        raise HTTPException(404, "request not found")
    req.status = body.status
    db.commit()
    return analytics.request_to_dict(req)


@router.get("/tenants/{tenant}/stats", dependencies=[Admin])
def stats(t: AdminTenant, db: Annotated[Session, Depends(get_db)], days: int = Query(30, ge=1, le=365)) -> dict:
    return analytics.stats(db, t.id, days)


# --- QR codes -------------------------------------------------------------------------------------------
def public_url(request: Request, tenant_id: str) -> str:
    base = (_settings(request).public_base_url or str(request.base_url)).rstrip("/")
    return f"{base}/t/{tenant_id}"


@router.get("/tenants/{tenant}/qr.{fmt}", dependencies=[Admin])
def qr(t: AdminTenant, request: Request, fmt: Literal["png", "svg"], scale: int = Query(12, ge=2, le=40)) -> Response:
    import segno

    url = public_url(request, t.id)
    code = segno.make(url, error="m")
    buf = io.BytesIO()
    dark = t.config.branding.primary_color
    if fmt == "png":
        code.save(buf, kind="png", scale=scale, border=3, dark=dark)
        media = "image/png"
    else:
        code.save(buf, kind="svg", scale=scale, border=3, dark=dark, xmldecl=False)
        media = "image/svg+xml"
    headers = {"Content-Disposition": f'inline; filename="{t.id}-qr.{fmt}"', "X-QR-URL": url}
    return Response(buf.getvalue(), media_type=media, headers=headers)


@router.get("/tenants/{tenant}/embed", dependencies=[Admin])
def embed_info(t: AdminTenant, request: Request) -> dict:
    url = public_url(request, t.id)
    base = url.rsplit("/t/", 1)[0]
    return {
        "guest_url": url,
        "widget_snippet": f'<script src="{base}/widget.js" data-tenant="{t.id}" async></script>',
    }


# --- page -----------------------------------------------------------------------------------------------
@page_router.get("/admin", response_class=HTMLResponse)
def admin_page() -> FileResponse:
    return FileResponse(WEB / "templates" / "admin.html", media_type="text/html", headers={"Cache-Control": "no-cache"})
