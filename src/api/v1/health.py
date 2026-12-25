from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from api.v1.deps import get_registry, get_settings
from core.config import Settings
from models.database import Database
from models.TenantModel import Tenant, TenantRegistry
from services.indexing_jobs import index_problem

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
    state = request.app.state
    llm_ok = not state.engine.llm_failing and getattr(state.llm, "model", None) != "unconfigured"
    index_bad = [tid for tid in tenants_ok if index_problem(state, tid)]
    # Always HTTP 200: hosts restart the container on a failing check, which would not fix a bad key or file.
    return {
        "status": "ok" if db_ok and llm_ok and not tenants_bad and not index_bad else "degraded",
        "version": settings.VERSION,
        "database": "ok" if db_ok else "error",
        "llm": "ok" if llm_ok else "error",
        "llm_provider": settings.LLM_PROVIDER,
        "llm_model": getattr(request.app.state.llm, "model", None),
        "embedding_provider": settings.EMBEDDING_PROVIDER,
        "tenants": tenants_ok,
        "tenant_errors": tenants_bad,
        "index_errors": index_bad,
    }
