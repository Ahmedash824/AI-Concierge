from __future__ import annotations

import json
import re

from stores.llm.LLMInterface import Message
from stores.llm.providers.ExtractiveProvider import ExtractiveProvider


def test_guest_page_boots_with_tenant_data(client):
    r = client.get("/t/hotel-demo")
    assert r.status_code == 200
    html = r.text
    assert "<title>Sahar Bay Resort &amp; Spa</title>" in html
    assert 'dir="ltr"' in html and "#16324F" in html
    boot = json.loads(re.search(r"window.__CONCIERGE__ = (.*?);</script>", html).group(1))
    assert boot["tenant"]["branding"]["hero_image"] == "/t/hotel-demo/assets/hero.svg"
    assert boot["catalog"]["items"][0]["image"].startswith("/t/hotel-demo/assets/")
    assert "reservations@" not in html  # department channels stay private


def test_arabic_default_tenant_is_rtl(client):
    assert 'dir="rtl"' in client.get("/t/clinic-demo").text


def test_boot_json_cannot_break_out_of_script():
    from web.routes import _json_for_script

    assert "</script>" not in _json_for_script({"x": "</script><script>alert(1)</script>"})


def test_assets_and_traversal(client):
    r = client.get("/t/hotel-demo/assets/hero.svg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert client.get("/t/hotel-demo/assets/../tenant.yaml").status_code == 404
    assert client.get("/t/hotel-demo/assets/%2e%2e/tenant.yaml").status_code == 404
    assert client.get("/t/hotel-demo/assets/missing.png").status_code == 404


def test_widget_and_static(client):
    r = client.get("/widget.js")
    assert r.status_code == 200 and "data-tenant" in r.text
    assert client.get("/static/js/guest.js").status_code == 200
    assert client.get("/static/widget-demo.html").status_code == 200
    assert client.get("/t/nope").status_code == 404


def test_extractive_provider_picks_best_passage_and_handoff():
    llm = ExtractiveProvider()
    user = (
        'CONTEXT:\n<doc id="c1" title="Guide > Spa">\nThe spa opens at 10 AM.\n</doc>\n'
        '<doc id="c2" title="Guide > Pool">\nThe lagoon pool opens at 8 AM.\n</doc>\n'
        "GUEST MESSAGE:\n<message>\nWhen does the pool open?\n</message>"
    )
    out = llm._respond([Message("user", user)], "system")
    assert out.startswith("The lagoon pool opens at 8 AM. [c2]")
    system = "## Departments\n- spa: Spa (keywords: spa, massage)\n"
    out = llm._respond([Message("user", user.replace("When does the pool open?", "Book a massage"))], system)
    assert '"handoff": "spa"' in out


def test_api_welcome_and_regrouped_static(client):
    body = client.get("/api/v1/").json()
    assert body["app_name"] and body["app_version"]
    assert client.get("/static/css/guest.css").status_code == 200
    assert client.get("/static/css/admin.css").status_code == 200
    assert client.get("/static/js/admin.js").status_code == 200
    assert "javascript" in client.get("/widget.js").headers["content-type"]
