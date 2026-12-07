"""Admin API (single admin per deployment). Auth: signed HttpOnly cookie; writes also need a custom header."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile

from api.v1.deps import (
    DB,
    Admin,
    AdminTenant,
    admin_controller,
    client_ip,
    data_controller,
    handoff_controller,
    tenant_controller,
)
from controllers.AdminController import COOKIE, SESSION_SECONDS, AdminController
from controllers.DataController import MAX_KNOWLEDGE_BYTES, DataController
from controllers.HandoffController import HandoffController
from controllers.TenantController import MAX_IMAGE_BYTES, TenantController
from routes.schemas.admin import LoginIn, StatusIn

router = APIRouter(prefix="/api/admin", tags=["admin"])

AdminCtl = Annotated[AdminController, Depends(admin_controller)]
TenantCtl = Annotated[TenantController, Depends(tenant_controller)]
DataCtl = Annotated[DataController, Depends(data_controller)]
HandoffCtl = Annotated[HandoffController, Depends(handoff_controller)]


# --- auth -------------------------------------------------------------------------------------------
@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, ctl: AdminCtl) -> dict:
    token = ctl.login(body.password, client_ip(request))
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
        max_age=SESSION_SECONDS,
        path="/",
    )
    return {"ok": True}


@router.post("/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me", dependencies=[Admin])
def me(ctl: AdminCtl) -> dict:
    return ctl.me()


# --- tenants ----------------------------------------------------------------------------------------
@router.get("/tenants", dependencies=[Admin])
def tenants(ctl: TenantCtl) -> list[dict]:
    return ctl.overview()


@router.get("/tenants/{tenant}", dependencies=[Admin])
def tenant_detail(t: AdminTenant, ctl: TenantCtl) -> dict:
    return ctl.detail(t)


@router.put("/tenants/{tenant}/config", dependencies=[Admin])
def put_config(t: AdminTenant, body: dict[str, Any], ctl: TenantCtl) -> dict:
    return ctl.save_config(t, body)


@router.put("/tenants/{tenant}/catalog", dependencies=[Admin])
async def put_catalog(t: AdminTenant, body: dict[str, Any], ctl: TenantCtl, data: DataCtl) -> dict:
    items = ctl.save_catalog(t, body)
    # the catalog is part of the knowledge base: refresh the index so chat answers match right away
    return {"ok": True, "items": items, "reindex": data.reindex(t.id)}


@router.post("/tenants/{tenant}/assets", dependencies=[Admin])
async def upload_asset(t: AdminTenant, file: Annotated[UploadFile, File()], ctl: TenantCtl) -> dict:
    return ctl.save_asset(t, file.filename, await file.read(MAX_IMAGE_BYTES + 1))


# --- knowledge & indexing -----------------------------------------------------------------------------
@router.get("/tenants/{tenant}/knowledge", dependencies=[Admin])
def knowledge(t: AdminTenant, data: DataCtl) -> dict:
    return data.knowledge(t)


@router.post("/tenants/{tenant}/knowledge", dependencies=[Admin])
async def upload_knowledge(t: AdminTenant, files: Annotated[list[UploadFile], File()], data: DataCtl) -> dict:
    saved = []
    for f in files:
        name = data.check_upload(f.filename)
        data.save_knowledge(t, name, await f.read(MAX_KNOWLEDGE_BYTES + 1))
        saved.append(name)
    return {"saved": saved}


@router.delete("/tenants/{tenant}/knowledge/{name:path}", dependencies=[Admin])
def delete_knowledge(t: AdminTenant, name: str, data: DataCtl) -> dict:
    return data.delete_knowledge(t, name)


@router.post("/tenants/{tenant}/reindex", dependencies=[Admin])
async def reindex(t: AdminTenant, data: DataCtl, full: bool = False) -> dict:
    return data.reindex(t.id, full=full)


# --- conversations, requests, stats --------------------------------------------------------------------
@router.get("/tenants/{tenant}/conversations", dependencies=[Admin])
def conversations(
    t: AdminTenant,
    db: DB,
    ctl: AdminCtl,
    start: date | None = None,
    end: date | None = None,
    offset: int = Query(0, ge=0),
) -> list[dict]:
    return ctl.conversations(db, t, start, end, offset)


@router.get("/tenants/{tenant}/conversations/{session_id}", dependencies=[Admin])
def conversation(t: AdminTenant, session_id: str, db: DB, ctl: AdminCtl) -> list[dict]:
    return ctl.conversation(db, t, session_id)


@router.get("/tenants/{tenant}/requests", dependencies=[Admin])
def requests_(
    t: AdminTenant,
    db: DB,
    ctl: HandoffCtl,
    status: str | None = None,
    department: str | None = None,
    start: date | None = None,
    end: date | None = None,
) -> list[dict]:
    return ctl.list_requests(db, t, status=status, department=department, start=start, end=end)


@router.patch("/tenants/{tenant}/requests/{reference}", dependencies=[Admin])
def update_request(t: AdminTenant, reference: str, body: StatusIn, db: DB, ctl: HandoffCtl) -> dict:
    return ctl.update_status(db, t, reference, body.status)


@router.get("/tenants/{tenant}/stats", dependencies=[Admin])
def stats(t: AdminTenant, db: DB, ctl: AdminCtl, days: int = Query(30, ge=1, le=365)) -> dict:
    return ctl.stats(db, t, days)


# --- QR codes & embed -----------------------------------------------------------------------------------
@router.get("/tenants/{tenant}/qr.{fmt}", dependencies=[Admin])
def qr(
    t: AdminTenant, request: Request, fmt: Literal["png", "svg"], ctl: AdminCtl, scale: int = Query(12, ge=2, le=40)
) -> Response:
    content, media, url = ctl.qr_code(t, str(request.base_url), fmt, scale)
    headers = {"Content-Disposition": f'inline; filename="{t.id}-qr.{fmt}"', "X-QR-URL": url}
    return Response(content, media_type=media, headers=headers)


@router.get("/tenants/{tenant}/embed", dependencies=[Admin])
def embed_info(t: AdminTenant, request: Request, ctl: AdminCtl) -> dict:
    return ctl.embed_info(t, str(request.base_url))
