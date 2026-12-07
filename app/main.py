"""Application factory. Run with `uvicorn app.main:app`."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import admin, chat, health, pages, tenants
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.core.ratelimit import RateLimiter
from app.db.base import Database
from app.llm.base import LLMProvider
from app.llm.factory import create_llm
from app.rag.manager import IndexManager
from app.services.chat import ChatEngine
from app.services.handoff import HandoffFlow
from app.services.memory import SessionStore
from app.services.notify import Notifier
from app.tenants.loader import TenantRegistry

log = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, *, llm: LLMProvider | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        app.state.db.create_all()
        loaded = app.state.registry.load_all()
        log.info("tenants available: %s", ", ".join(loaded) or "(none)")
        if settings.admin_password_hash and settings.secret_key == "change-me":
            log.warning("SECRET_KEY is the default value: set a random SECRET_KEY before exposing /admin")
        yield
        await app.state.notifier.wait_idle()
        app.state.db.engine.dispose()

    app = FastAPI(title=settings.app_name, version=settings.version, lifespan=lifespan)
    db = Database(settings.database_url)
    registry = TenantRegistry(settings.tenants_dir)
    llm = llm or create_llm(settings)
    indexes = IndexManager(settings, registry)
    notifier = Notifier(settings)

    app.state.settings = settings
    app.state.db = db
    app.state.registry = registry
    app.state.llm = llm
    app.state.indexes = indexes
    app.state.notifier = notifier
    app.state.sessions = SessionStore(max_turns=settings.memory_turns)
    app.state.handoff = HandoffFlow(llm, notifier, db)
    app.state.engine = ChatEngine(llm, indexes, app.state.sessions, app.state.handoff, db, settings)
    app.state.rate_limiter = RateLimiter(settings.rate_limit_per_minute)
    app.state.logger = log
    app.state.index_jobs = {}
    app.state.login_limiter = RateLimiter(limit=8, window_seconds=300)
    app.state.background = set()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.include_router(health.router)
    app.include_router(tenants.router)
    app.include_router(chat.router)
    app.include_router(admin.router)
    app.include_router(admin.page_router)
    app.include_router(pages.router)
    app.mount("/static", StaticFiles(directory=pages.WEB / "static"), name="static")
    return app


def _default_app() -> FastAPI:
    try:
        return create_app()
    except Exception as exc:  # e.g. missing API key: still serve /health and explain the problem
        log.error("startup failed: %s", exc)
        from app.llm.base import LLMError
        from app.llm.fake import FakeLLM

        if not isinstance(exc, LLMError):
            raise

        def unavailable(_messages, _system):  # noqa: ANN001, ANN202
            return 'The assistant is not configured yet (missing LLM API key).\n<<<META>>>{"answered": false}'

        return create_app(llm=FakeLLM(unavailable, model="unconfigured"))


app = _default_app()
