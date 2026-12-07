from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.deps import get_registry, get_settings
from app.core.config import Settings
from app.db.base import Database
from app.tenants.loader import Tenant, TenantRegistry

router = APIRouter(tags=["health"])


@router.get("/health")
def health(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    registry: Annotated[TenantRegistry, Depends(get_registry)],
) -> dict:
    db: Database = request.app.state.db
    loaded = registry.load_all()
    tenants_ok = sorted(tid for tid, t in loaded.items() if isinstance(t, Tenant))
    tenants_bad = sorted(tid for tid, t in loaded.items() if not isinstance(t, Tenant))
    db_ok = db.ping()
    return {
        "status": "ok" if db_ok and not tenants_bad else "degraded",
        "version": settings.version,
        "database": "ok" if db_ok else "error",
        "llm_provider": settings.llm_provider,
        "llm_model": getattr(request.app.state.llm, "model", None),
        "embedding_provider": settings.embedding_provider,
        "tenants": tenants_ok,
        "tenant_errors": tenants_bad,
    }
