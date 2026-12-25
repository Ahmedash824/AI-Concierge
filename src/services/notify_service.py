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

from core.config import Settings
from core.security import webhook_secret
from models.db_schemas.tenant import Department, TenantConfig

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
        msg["From"] = s.SMTP_FROM or s.SMTP_USER or "concierge@localhost"
        msg["To"] = ", ".join(n.department.channels.email)
        msg.set_content(f"{n.summary}\n\nReference: {n.reference}\nCreated: {n.created_at}\n")
        with smtplib.SMTP(s.SMTP_HOST or "", s.SMTP_PORT, timeout=15) as smtp:
            if s.SMTP_STARTTLS:
                smtp.starttls()
            if s.SMTP_USER and s.SMTP_PASSWORD:
                smtp.login(s.SMTP_USER, s.SMTP_PASSWORD)
            smtp.send_message(msg)

    async def send_email(self, n: Notification) -> bool:
        if not (self.settings.SMTP_HOST and n.department.channels.email):
            return False
        await asyncio.to_thread(self._send_email_sync, n)
        return True

    async def send_webhook(self, n: Notification) -> bool:
        url = n.department.channels.webhook
        if not url:
            return False
        body = json.dumps(n.payload(), ensure_ascii=False).encode()
        secret = webhook_secret(self.settings.SECRET_KEY, n.tenant.id)
        headers = {"Content-Type": "application/json", "X-Concierge-Signature": sign(body, secret)}
        client = self._http or httpx.AsyncClient(timeout=self.settings.WEBHOOK_TIMEOUT_SECONDS)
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

    async def wait_idle(self, timeout: float = 15.0) -> None:
        """Wait (bounded) for deliveries still running on this loop, e.g. at shutdown.

        Only unfinished tasks are awaited: a finished task can still be in the set until its
        done-callback runs, and looping on the set alone could spin forever.
        """
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            pending = [t for t in self._tasks if not t.done() and t.get_loop() is loop]
            remaining = deadline - loop.time()
            if not pending or remaining <= 0:
                return
            await asyncio.wait(pending, timeout=remaining)
