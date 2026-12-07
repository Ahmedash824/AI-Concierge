"""Discovers tenants on disk and loads their config, catalog and prompt additions.

Files are re-read whenever their modification time changes, so edits made through the
admin panel (or by hand) take effect without restarting the server.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from models.db_schemas.tenant import TENANT_ID_RE, Catalog, TenantConfig

log = logging.getLogger(__name__)

TENANT_FILE = "tenant.yaml"
CATALOG_FILE = "catalog.yaml"
PROMPT_FILE = Path("prompts") / "system.md"
KNOWLEDGE_DIR = "knowledge"


class TenantError(Exception):
    """Base class for tenant loading problems."""


class TenantNotFound(TenantError):
    pass


class TenantInvalid(TenantError):
    pass


@dataclass(frozen=True)
class Tenant:
    config: TenantConfig
    catalog: Catalog
    system_prompt_extra: str
    root: Path

    @property
    def id(self) -> str:
        return self.config.id

    @property
    def knowledge_dir(self) -> Path:
        return self.root / KNOWLEDGE_DIR


def _read_yaml(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise TenantInvalid(f"{path.name} must contain a mapping at the top level")
    return data


def _mtime(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except FileNotFoundError:
        return 0


def load_tenant(root: Path) -> Tenant:
    """Load and validate a single tenant folder."""
    tenant_file = root / TENANT_FILE
    if not tenant_file.is_file():
        raise TenantNotFound(f"no {TENANT_FILE} in {root}")
    try:
        config = TenantConfig.model_validate(_read_yaml(tenant_file))
        catalog_file = root / CATALOG_FILE
        catalog = Catalog.model_validate(_read_yaml(catalog_file)) if catalog_file.is_file() else Catalog()
    except (ValidationError, yaml.YAMLError) as exc:
        raise TenantInvalid(f"tenant at {root} is invalid: {exc}") from exc
    if config.id != root.name:
        raise TenantInvalid(f"tenant id {config.id!r} must match its folder name {root.name!r}")
    unknown = {i.department for i in catalog.items if i.department} - {d.id for d in config.departments}
    if unknown:
        raise TenantInvalid(f"catalog references unknown departments: {sorted(unknown)}")
    prompt_file = root / PROMPT_FILE
    extra = prompt_file.read_text(encoding="utf-8").strip() if prompt_file.is_file() else ""
    return Tenant(config=config, catalog=catalog, system_prompt_extra=extra, root=root)


class TenantRegistry:
    """Thread-safe, lazily reloading cache of tenants under one directory."""

    def __init__(self, tenants_dir: Path) -> None:
        self.tenants_dir = Path(tenants_dir)
        self._cache: dict[str, tuple[tuple[int, ...], Tenant]] = {}
        self._lock = threading.Lock()

    def _signature(self, root: Path) -> tuple[int, ...]:
        return tuple(_mtime(root / f) for f in (TENANT_FILE, CATALOG_FILE, PROMPT_FILE))

    def list_ids(self) -> list[str]:
        if not self.tenants_dir.is_dir():
            return []
        return sorted(
            p.name
            for p in self.tenants_dir.iterdir()
            if p.is_dir() and TENANT_ID_RE.match(p.name) and (p / TENANT_FILE).is_file()
        )

    def get(self, tenant_id: str) -> Tenant:
        if not TENANT_ID_RE.match(tenant_id or ""):
            raise TenantNotFound(tenant_id)
        root = self.tenants_dir / tenant_id
        if not (root / TENANT_FILE).is_file():
            raise TenantNotFound(tenant_id)
        sig = self._signature(root)
        with self._lock:
            cached = self._cache.get(tenant_id)
            if cached and cached[0] == sig:
                return cached[1]
            tenant = load_tenant(root)
            self._cache[tenant_id] = (sig, tenant)
            log.info("loaded tenant %s", tenant_id)
            return tenant

    def load_all(self) -> dict[str, Tenant | TenantError]:
        """Load every tenant, returning errors instead of raising (used at startup and in /health)."""
        result: dict[str, Tenant | TenantError] = {}
        for tid in self.list_ids():
            try:
                result[tid] = self.get(tid)
            except TenantError as exc:
                log.error("tenant %s failed to load: %s", tid, exc)
                result[tid] = exc
        return result
