def test_health_ok(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert {"hotel-demo", "clinic-demo"} <= set(body["tenants"])
    assert body["tenant_errors"] == []


def test_tenant_config_hides_contact_channels(client):
    resp = client.get("/api/v1/hotel-demo/config")
    assert resp.status_code == 200
    body = resp.json()
    assert body["name"]["en"] == "Sahar Bay Resort & Spa"
    assert body["languages"] == ["en", "ar"]
    assert all(set(d) == {"id", "name"} for d in body["departments"])


def test_second_tenant_needs_no_code(client):
    body = client.get("/api/v1/clinic-demo/config").json()
    assert body["default_language"] == "ar"


def test_catalog(client):
    items = client.get("/api/v1/hotel-demo/catalog").json()["items"]
    assert items and items[0]["department"] == "reservations"


def test_unknown_tenant_404(client):
    assert client.get("/api/v1/nope/config").status_code == 404
    assert client.get("/api/v1/..%2F..%2Fetc/config").status_code == 404
