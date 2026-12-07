"""Validated, atomic writes of tenant files from the admin panel (previous version kept as *.bak)."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from typing import Any

import yaml

from models.db_schemas.tenant import Catalog, TenantConfig
from models.TenantModel import CATALOG_FILE, KNOWLEDGE_DIR, TENANT_FILE, Tenant, TenantInvalid

_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")
HEADER = "# Managed from the admin panel (previous version: {name}.bak). Hand edits are fine too.\n"


def _dump(data: dict[str, Any]) -> str:
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=200)


def _atomic_write(path: Path, text: str) -> None:
    if path.exists():
        shutil.copy2(path, path.with_suffix(path.suffix + ".bak"))
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def save_config(tenant: Tenant, data: dict[str, Any]) -> TenantConfig:
    config = TenantConfig.model_validate(data)
    if config.id != tenant.id:
        raise TenantInvalid("tenant id cannot be changed")
    used = {i.department for i in tenant.catalog.items if i.department}
    missing = used - {d.id for d in config.departments}
    if missing:
        raise TenantInvalid(f"catalog items still use departments: {sorted(missing)}")
    body = config.model_dump(mode="json", exclude_none=True)
    _atomic_write(tenant.root / TENANT_FILE, HEADER.format(name=TENANT_FILE) + _dump(body))
    return config


def save_catalog(tenant: Tenant, data: dict[str, Any]) -> Catalog:
    catalog = Catalog.model_validate(data)
    unknown = {i.department for i in catalog.items if i.department} - {d.id for d in tenant.config.departments}
    if unknown:
        raise TenantInvalid(f"unknown departments: {sorted(unknown)}")
    body = catalog.model_dump(mode="json", exclude_none=True)
    _atomic_write(tenant.root / CATALOG_FILE, HEADER.format(name=CATALOG_FILE) + _dump(body))
    return catalog


def safe_filename(name: str) -> str:
    stem, dot, ext = Path(name).name.rpartition(".")
    stem = _SAFE_NAME.sub("-", stem if dot else ext).strip("-.")[:80] or "file"
    return f"{stem}.{ext.lower()}" if dot else stem


def knowledge_path(tenant: Tenant, name: str) -> Path:
    base = (tenant.root / KNOWLEDGE_DIR).resolve()
    target = (base / name).resolve()
    if not target.is_relative_to(base) or target == base:
        raise TenantInvalid("invalid file name")
    return target


def list_knowledge(tenant: Tenant) -> list[dict[str, Any]]:
    base = tenant.root / KNOWLEDGE_DIR
    if not base.is_dir():
        return []
    return [
        {"name": p.relative_to(base).as_posix(), "size": p.stat().st_size, "modified": p.stat().st_mtime}
        for p in sorted(base.rglob("*"))
        if p.is_file() and not p.name.startswith(".")
    ]
