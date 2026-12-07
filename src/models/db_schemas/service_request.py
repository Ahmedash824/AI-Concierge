"""`service_requests` table: a request handed off to a team."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from models.database import Base
from models.enums.DataBaseEnum import DataBaseEnum
from models.enums.RequestStatusEnum import RequestStatusEnum


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(UTC)


class ServiceRequest(Base):
    """A booking/order/request handed off to a department."""

    __tablename__ = DataBaseEnum.SERVICE_REQUESTS.value

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    reference: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    session_id: Mapped[str] = mapped_column(String(64), index=True)
    department: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(16), default=RequestStatusEnum.NEW.value, index=True)
    language: Mapped[str | None] = mapped_column(String(8))
    fields: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    summary: Mapped[str] = mapped_column(Text, default="")
    notified_email: Mapped[bool] = mapped_column(default=False)
    notified_webhook: Mapped[bool] = mapped_column(default=False)
    notify_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
