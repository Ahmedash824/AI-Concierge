"""AI Concierge — FastAPI application factory.

Run from the project root:   python src/manage.py run
or from the `src` directory: uvicorn main:app --port 8000
"""

from __future__ import annotations

import logging
import shutil
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from api.v1 import admin, chat, health, tenants
from core.logging import configure_logging
from core.ratelimit import RateLimiter
from helpers.config import Settings, get_settings
from models.database import Database
from models.TenantModel import TenantError, TenantRegistry
from routes.base import base_router
from services.chat_service import ChatEngine
from services.handoff_service import HandoffFlow
from services.index_service import IndexManager
from services.indexing_jobs import auto_index
from services.memory_service import SessionStore
from services.notify_service import Notifier
from stores.llm.LLMInterface import LLMInterface
from stores.llm.LLMProviderFactory import LLMProviderFactory
from web import routes as web

log = logging.getLogger(__name__)


def seed_tenants(settings: Settings) -> None:
    """On a fresh persistent disk, start from the tenants bundled in the image (admin edits then persist)."""
    seed, target = settings.TENANTS_SEED_DIR, settings.TENANTS_DIR
    if not seed or not seed.is_dir() or seed.resolve() == target.resolve():
        return
    if target.is_dir() and any(target.iterdir()):
        return
    shutil.copytree(seed, target, dirs_exist_ok=True)
    log.info("seeded %s from %s", target, seed)


def create_app(settings: Settings | None = None, *, llm: LLMInterface | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.LOG_LEVEL)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        try:
            settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
            (settings.DATA_DIR / ".write-test").touch()
            seed_tenants(settings)
        except PermissionError as exc:
            raise RuntimeError(
                f"{settings.DATA_DIR} is not writable by this user ({exc}). On Railway set RAILWAY_RUN_UID=0; "
                "elsewhere make the volume writable by uid 1000. See docs/DEPLOY.md."
            ) from exc
        app.state.db.create_all()
        loaded = app.state.registry.load_all()
        log.info("tenants available: %s", ", ".join(loaded) or "(none)")
        if settings.AUTO_INDEX:
            ok = [tid for tid, t in loaded.items() if not isinstance(t, TenantError)]
            if started := auto_index(app.state, ok):
                log.info("indexing in the background: %s", ", ".join(started))
        if settings.ADMIN_PASSWORD_HASH and settings.SECRET_KEY == "change-me":
            log.warning("SECRET_KEY is the default value: set a random SECRET_KEY before exposing /admin")
        yield
        for task in list(app.state.background):
            task.cancel()
        await app.state.notifier.wait_idle()
        app.state.db.engine.dispose()

    app = FastAPI(title=settings.APP_NAME, version=settings.VERSION, lifespan=lifespan)
    db = Database(settings.DATABASE_URL)
    registry = TenantRegistry(settings.TENANTS_DIR)
    llm = llm or LLMProviderFactory(settings).create()
    indexes = IndexManager(settings, registry)
    notifier = Notifier(settings)

    app.state.settings = settings
    app.state.db = db
    app.state.registry = registry
    app.state.llm = llm
    app.state.indexes = indexes
    app.state.notifier = notifier
    app.state.sessions = SessionStore(max_turns=settings.MEMORY_TURNS)
    app.state.handoff = HandoffFlow(llm, notifier, db)
    app.state.engine = ChatEngine(llm, indexes, app.state.sessions, app.state.handoff, db, settings)
    app.state.rate_limiter = RateLimiter(settings.RATE_LIMIT_PER_MINUTE)
    app.state.logger = log
    app.state.index_jobs = {}
    app.state.login_limiter = RateLimiter(limit=8, window_seconds=300)
    app.state.background = set()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.include_router(base_router)
    app.include_router(health.router)
    app.include_router(tenants.router)
    app.include_router(chat.router)
    app.include_router(admin.router)
    app.include_router(web.router)
    app.mount("/static", StaticFiles(directory=web.STATIC), name="static")
    return app


def _default_app() -> FastAPI:
    try:
        return create_app()
    except Exception as exc:  # e.g. missing API key: still serve /health and explain the problem
        log.error("startup failed: %s", exc)
        from stores.llm.LLMInterface import LLMError
        from stores.llm.providers.FakeProvider import FakeProvider

        if not isinstance(exc, LLMError):
            raise

        def unavailable(_messages, _system):  # noqa: ANN001, ANN202
            return 'The assistant is not configured yet (missing LLM API key).\n<<<META>>>{"answered": false}'

        return create_app(llm=FakeProvider(unavailable, model="unconfigured"))


app = _default_app()
