"""Base class for controllers: shared access to the services built once in `create_app` (on `app.state`)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from core.config import SRC_DIR, Settings


class BaseController:
    def __init__(self, state: Any) -> None:
        self.state = state
        self.app_settings: Settings = state.settings
        self.base_dir: Path = SRC_DIR
        self.web_dir: Path = SRC_DIR / "web"

    @property
    def registry(self):  # noqa: ANN201 - TenantRegistry
        return self.state.registry

    def public_url(self, request_base_url: str, tenant_id: str) -> str:
        """Guest URL for a tenant; PUBLIC_BASE_URL wins over the URL the request came in on."""
        base = (self.app_settings.PUBLIC_BASE_URL or request_base_url).rstrip("/")
        return f"{base}/t/{tenant_id}"
