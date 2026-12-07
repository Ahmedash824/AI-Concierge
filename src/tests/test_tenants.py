from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from models.db_schemas.tenant import LocalizedText
from models.TenantModel import TenantInvalid, TenantNotFound, TenantRegistry

ROOT = Path(__file__).resolve().parents[2]  # project root

MINIMAL = """
id: acme
name: {en: Acme}
greeting: {en: Hi}
departments:
  - id: sales
    name: {en: Sales}
    channels: {whatsapp: "+20 100 123 4567"}
"""


@pytest.fixture
def tenants_dir(tmp_path: Path) -> Path:
    (tmp_path / "acme").mkdir()
    (tmp_path / "acme" / "tenant.yaml").write_text(MINIMAL, encoding="utf-8")
    return tmp_path


def test_demo_tenants_are_valid():
    reg = TenantRegistry(ROOT / "tenants")
    assert {"hotel-demo", "clinic-demo"} <= set(reg.list_ids())
    for tid, t in reg.load_all().items():
        assert not isinstance(t, Exception), f"{tid}: {t}"


def test_minimal_tenant_defaults(tenants_dir):
    t = TenantRegistry(tenants_dir).get("acme")
    assert t.config.languages == ["en", "ar"]
    assert t.config.departments[0].channels.whatsapp == "201001234567"
    assert t.catalog.items == []
    assert t.system_prompt_extra == ""


def test_invalid_ids_rejected(tenants_dir):
    reg = TenantRegistry(tenants_dir)
    for bad in ["", "../acme", "Acme", "a/b", "missing"]:
        with pytest.raises(TenantNotFound):
            reg.get(bad)


def test_id_must_match_folder(tenants_dir):
    shutil.copytree(tenants_dir / "acme", tenants_dir / "other")
    with pytest.raises(TenantInvalid):
        TenantRegistry(tenants_dir).get("other")


def test_schema_errors_reported(tenants_dir):
    (tenants_dir / "acme" / "tenant.yaml").write_text(MINIMAL + "\nunknown_key: 1\n", encoding="utf-8")
    reg = TenantRegistry(tenants_dir)
    with pytest.raises(TenantInvalid):
        reg.get("acme")
    assert isinstance(reg.load_all()["acme"], TenantInvalid)


def test_catalog_department_must_exist(tenants_dir):
    (tenants_dir / "acme" / "catalog.yaml").write_text(
        "items:\n  - {id: x, category: c, title: {en: X}, department: nope}\n", encoding="utf-8"
    )
    with pytest.raises(TenantInvalid):
        TenantRegistry(tenants_dir).get("acme")


def test_reload_on_change(tenants_dir):
    reg = TenantRegistry(tenants_dir)
    assert reg.get("acme").config.name.en == "Acme"
    path = tenants_dir / "acme" / "tenant.yaml"
    path.write_text(MINIMAL.replace("{en: Acme}", "{en: Acme 2}"), encoding="utf-8")
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))  # guard coarse mtime clocks
    assert reg.get("acme").config.name.en == "Acme 2"


def test_localized_text_fallback():
    assert LocalizedText(en="Hello").get("ar") == "Hello"
    assert LocalizedText(ar="مرحبا").get("en") == "مرحبا"
    with pytest.raises(ValueError):
        LocalizedText()


def test_new_tenant_scaffold_is_valid(tmp_path, monkeypatch):
    import manage as cli
    from core.config import Settings
    from models.TenantModel import TenantRegistry

    monkeypatch.setattr(cli, "get_settings", lambda: Settings(_env_file=None, TENANTS_DIR=tmp_path))
    assert cli.main(["new-tenant", "blue-lagoon", "--name", "Blue Lagoon Hotel"]) == 0
    t = TenantRegistry(tmp_path).get("blue-lagoon")
    assert t.config.name.en == "Blue Lagoon Hotel" and t.catalog.items[0].department == "front-desk"
    assert cli.main(["new-tenant", "blue-lagoon"]) == 1  # refuses to overwrite
    assert cli.main(["new-tenant", "Bad Id"]) == 1
