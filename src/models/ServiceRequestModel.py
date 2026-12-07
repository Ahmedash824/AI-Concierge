"""Data access for `service_requests`."""

from __future__ import annotations

from typing import Any

from sqlalchemy.exc import IntegrityError

from models.BaseDataModel import BaseDataModel
from models.db_schemas.service_request import ServiceRequest


class ServiceRequestModel(BaseDataModel):
    def create(self, **fields: Any) -> ServiceRequest | None:
        """Insert a request; returns None when the reference is already taken."""
        req = ServiceRequest(**fields)
        self.db_client.add(req)
        try:
            self.db_client.commit()
        except IntegrityError:
            self.db_client.rollback()
            return None
        return req

    def get_by_reference(self, reference: str, tenant_id: str | None = None) -> ServiceRequest | None:
        q = self.db_client.query(ServiceRequest).filter_by(reference=reference)
        if tenant_id is not None:
            q = q.filter_by(tenant_id=tenant_id)
        return q.one_or_none()

    def update_status(self, req: ServiceRequest, status: str) -> ServiceRequest:
        req.status = status
        self.db_client.commit()
        return req

    def record_delivery(self, reference: str, *, email: bool, webhook: bool, error: str | None) -> None:
        req = self.get_by_reference(reference)
        if req is None:
            return
        req.notified_email = email
        req.notified_webhook = webhook
        req.notify_error = error
        self.db_client.commit()
