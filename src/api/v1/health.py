from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from api.v1.deps import get_registry, get_settings
from core.config import Settings
from models.database import Database
from models.TenantModel import Tenant, TenantRegistry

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
        "version": settings.VERSION,
        "database": "ok" if db_ok else "error",
        "llm_provider": settings.LLM_PROVIDER,
        "llm_model": getattr(request.app.state.llm, "model", None),
        "embedding_provider": settings.EMBEDDING_PROVIDER,
        "tenants": tenants_ok,
        "tenant_errors": tenants_bad,
    }
