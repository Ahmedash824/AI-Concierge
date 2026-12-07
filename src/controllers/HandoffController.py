"""Requests handed off to staff: listing and status changes (admin Requests tab)."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from controllers.BaseController import BaseController
from models.enums.RequestStatusEnum import RequestStatusEnum
from models.enums.ResponseEnums import ResponseSignal
from models.ServiceRequestModel import ServiceRequestModel
from models.TenantModel import Tenant
from services import analytics_service


class HandoffController(BaseController):
    @staticmethod
    def list_requests(
        db: Session,
        t: Tenant,
        *,
        status: str | None = None,
        department: str | None = None,
        start: date | None = None,
        end: date | None = None,
    ) -> list[dict[str, Any]]:
        return analytics_service.list_requests(db, t.id, status=status, department=department, start=start, end=end)

    @staticmethod
    def update_status(db: Session, t: Tenant, reference: str, status: RequestStatusEnum) -> dict[str, Any]:
        model = ServiceRequestModel(db)
        req = model.get_by_reference(reference, tenant_id=t.id)
        if req is None:
            raise HTTPException(404, ResponseSignal.REQUEST_NOT_FOUND.value)
        return analytics_service.request_to_dict(model.update_status(req, RequestStatusEnum(status).value))
