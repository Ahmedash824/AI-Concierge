"""`/api/v1` welcome endpoint."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from api.v1.deps import get_settings
from core.config import Settings

base_router = APIRouter(prefix="/api/v1", tags=["api_v1"])


@base_router.get("/")
async def welcome(settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    return {"app_name": settings.APP_NAME, "app_version": settings.VERSION}
