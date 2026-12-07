"""Admin authentication (password, signed cookie, CSRF header), analytics, QR codes and the embed snippet."""

from __future__ import annotations

import io
from datetime import date
from typing import Any, Literal

from fastapi import HTTPException
from sqlalchemy.orm import Session

from controllers.BaseController import BaseController
from core.ratelimit import RateLimiter
from core.security import make_token, verify_password, verify_token
from models.enums.RequestStatusEnum import REQUEST_STATUSES
from models.enums.ResponseEnums import ResponseSignal
from models.TenantModel import Tenant
from services import analytics_service

COOKIE = "concierge_admin"
CSRF_HEADER = "x-concierge-admin"
SESSION_SECONDS = 12 * 3600


class AdminController(BaseController):
    # --- auth -------------------------------------------------------------------------------------------
    def check_enabled(self) -> None:
        s = self.app_settings
        if not s.ADMIN_PASSWORD_HASH:
            raise HTTPException(503, ResponseSignal.ADMIN_NO_PASSWORD.value)
        if s.ENVIRONMENT == "prod" and s.SECRET_KEY in ("", "change-me"):
            raise HTTPException(503, ResponseSignal.ADMIN_DEFAULT_SECRET.value)

    def authorize(self, cookie: str | None, method: str, csrf_header: str | None) -> None:
        s = self.app_settings
        self.check_enabled()
        if not verify_token(cookie, s.SECRET_KEY, password_hash=s.ADMIN_PASSWORD_HASH):
            raise HTTPException(401, ResponseSignal.LOGIN_REQUIRED.value)
        if method not in ("GET", "HEAD") and csrf_header != "1":
            raise HTTPException(403, ResponseSignal.MISSING_ADMIN_HEADER.value)

    def login(self, password: str, client_ip: str) -> str:
        """Check the password (failures are rate limited per IP); returns the session token."""
        s = self.app_settings
        self.check_enabled()
        limiter: RateLimiter = self.state.login_limiter
        key = f"login:{client_ip}"
        if limiter.blocked(key) is not None:
            raise HTTPException(429, ResponseSignal.LOGIN_LOCKED.value)
        if not verify_password(password, s.ADMIN_PASSWORD_HASH):
            limiter.hit(key)  # only failures count
            raise HTTPException(401, ResponseSignal.WRONG_PASSWORD.value)
        return make_token(s.SECRET_KEY, password_hash=s.ADMIN_PASSWORD_HASH)

    def me(self) -> dict[str, Any]:
        from services.fields import FIELDS

        return {
            "ok": True,
            "llm": self.app_settings.LLM_PROVIDER,
            "embeddings": self.app_settings.EMBEDDING_PROVIDER,
            "fields": list(FIELDS),
            "statuses": list(REQUEST_STATUSES),
        }

    # --- analytics --------------------------------------------------------------------------------------
    @staticmethod
    def conversations(db: Session, t: Tenant, start: date | None, end: date | None, offset: int) -> list[dict]:
        return analytics_service.list_conversations(db, t.id, start, end, offset=offset)

    @staticmethod
    def conversation(db: Session, t: Tenant, session_id: str) -> list[dict]:
        return analytics_service.conversation(db, t.id, session_id)

    @staticmethod
    def stats(db: Session, t: Tenant, days: int) -> dict[str, Any]:
        return analytics_service.stats(db, t.id, days)

    # --- sharing ----------------------------------------------------------------------------------------
    def qr_code(
        self, t: Tenant, request_base_url: str, fmt: Literal["png", "svg"], scale: int
    ) -> tuple[bytes, str, str]:
        """QR code of the guest link in the tenant's primary colour: (bytes, media type, encoded URL)."""
        import segno

        url = self.public_url(request_base_url, t.id)
        code = segno.make(url, error="m")
        buf = io.BytesIO()
        dark = t.config.branding.primary_color
        if fmt == "png":
            code.save(buf, kind="png", scale=scale, border=3, dark=dark)
            media = "image/png"
        else:
            code.save(buf, kind="svg", scale=scale, border=3, dark=dark, xmldecl=False)
            media = "image/svg+xml"
        return buf.getvalue(), media, url

    def embed_info(self, t: Tenant, request_base_url: str) -> dict[str, str]:
        url = self.public_url(request_base_url, t.id)
        base = url.rsplit("/t/", 1)[0]
        return {
            "guest_url": url,
            "widget_snippet": f'<script src="{base}/widget.js" data-tenant="{t.id}" async></script>',
        }
