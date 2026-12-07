"""Knowledge files (upload, list, delete) and (re)indexing jobs."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from controllers.BaseController import BaseController
from ingestion.extraction import SUPPORTED_SUFFIXES
from models.enums.ResponseEnums import ResponseSignal
from models.TenantFilesModel import knowledge_path, list_knowledge, safe_filename
from models.TenantModel import Tenant, TenantInvalid
from services.indexing_jobs import start_reindex

MAX_KNOWLEDGE_BYTES = 20 * 1024 * 1024


class DataController(BaseController):
    def knowledge(self, t: Tenant) -> dict[str, Any]:
        return {
            "files": list_knowledge(t),
            "index": self.state.indexes.status(t.id),
            "job": self.state.index_jobs.get(t.id),
            "supported": sorted(SUPPORTED_SUFFIXES),
        }

    @staticmethod
    def check_upload(filename: str | None) -> str:
        """Safe file name for an upload, or 415 when the type is not supported."""
        name = safe_filename(filename or "file")
        if f".{name.rsplit('.', 1)[-1]}" not in SUPPORTED_SUFFIXES:
            raise HTTPException(415, f"{name}: allowed {', '.join(sorted(SUPPORTED_SUFFIXES))}")
        return name

    @staticmethod
    def save_knowledge(t: Tenant, name: str, data: bytes) -> None:
        if len(data) > MAX_KNOWLEDGE_BYTES:
            raise HTTPException(413, f"{name}: larger than 20 MB")
        target = knowledge_path(t, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    @staticmethod
    def delete_knowledge(t: Tenant, name: str) -> dict[str, str]:
        try:
            target = knowledge_path(t, name)
        except TenantInvalid:
            raise HTTPException(400, ResponseSignal.INVALID_FILE_NAME.value) from None
        if not target.is_file():
            raise HTTPException(404, ResponseSignal.FILE_NOT_FOUND.value)
        target.unlink()
        return {"deleted": name}

    def reindex(self, tenant_id: str, *, full: bool = False, reason: str = "admin") -> dict[str, Any]:
        return start_reindex(self.state, tenant_id, full=full, reason=reason)
