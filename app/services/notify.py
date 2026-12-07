"""Department notifications for new service requests: email (SMTP), signed webhook, and wa.me links."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import Settings
from app.tenants.schema import Department, TenantConfig

log = logging.getLogger(__name__)


@dataclass
class Notification:
    tenant: TenantConfig
    department: Department
    reference: str
    fields: dict[str, str]
    summary: str
    language: str
    created_at: str

    def payload(self) -> dict[str, Any]:
        return {
            "event": "service_request.created",
            "tenant": self.tenant.id,
            "reference": self.reference,
            "department": self.department.id,
            "fields": self.fields,
            "summary": self.summary,
            "language": self.language,
            "created_at": self.created_at,
        }


@dataclass
class DeliveryResult:
    email: bool = False
    webhook: bool = False
    errors: list[str] | None = None


def whatsapp_link(number: str, text: str) -> str:
    return f"https://wa.me/{number}?text={quote(text)}"


def sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


class Notifier:
    def __init__(self, settings: Settings, http: httpx.AsyncClient | None = None) -> None:
        self.settings = settings
        self._http = http
        self._tasks: set[asyncio.Task] = set()

    # --- channels ------------------------------------------------------------------------------------
    def _send_email_sync(self, n: Notification) -> None:
        s = self.settings
        msg = EmailMessage()
        msg["Subject"] = f"[{n.tenant.name.get('en')}] New request {n.reference} — {n.department.name.get('en')}"
        msg["From"] = s.smtp_from or s.smtp_user or "concierge@localhost"
        msg["To"] = ", ".join(n.department.channels.email)
        msg.set_content(f"{n.summary}\n\nReference: {n.reference}\nCreated: {n.created_at}\n")
        with smtplib.SMTP(s.smtp_host or "", s.smtp_port, timeout=15) as smtp:
            if s.smtp_starttls:
                smtp.starttls()
            if s.smtp_user and s.smtp_password:
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)

    async def send_email(self, n: Notification) -> bool:
        if not (self.settings.smtp_host and n.department.channels.email):
            return False
        await asyncio.to_thread(self._send_email_sync, n)
        return True

    async def send_webhook(self, n: Notification) -> bool:
        url = n.department.channels.webhook
        if not url:
            return False
        body = json.dumps(n.payload(), ensure_ascii=False).encode()
        headers = {"Content-Type": "application/json", "X-Concierge-Signature": sign(body, self.settings.secret_key)}
        client = self._http or httpx.AsyncClient(timeout=self.settings.webhook_timeout_seconds)
        try:
            resp = await client.post(str(url), content=body, headers=headers)
            resp.raise_for_status()
        finally:
            if self._http is None:
                await client.aclose()
        return True

    # --- orchestration -------------------------------------------------------------------------------
    async def deliver(self, n: Notification) -> DeliveryResult:
        result = DeliveryResult(errors=[])
        for name, coro in (("email", self.send_email(n)), ("webhook", self.send_webhook(n))):
            try:
                setattr(result, name, await coro)
            except Exception as exc:  # one failing channel must not block the other
                log.warning("%s notification for %s failed: %s", name, n.reference, exc)
                result.errors.append(f"{name}: {exc}")
        return result

    def schedule(self, n: Notification, on_done) -> None:  # noqa: ANN001
        """Deliver in the background so the guest's reply is not delayed by SMTP/webhooks."""

        async def run() -> None:
            res = await self.deliver(n)
            try:
                await asyncio.to_thread(on_done, res)
            except Exception:  # pragma: no cover - logging only
                log.exception("recording delivery result failed")

        task = asyncio.create_task(run())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def wait_idle(self) -> None:
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)
