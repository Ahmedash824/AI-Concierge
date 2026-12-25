"""End-to-end request flow: chat -> collect fields -> confirm -> ServiceRequest + mocked email/webhook."""

from __future__ import annotations

import json
import re
from urllib.parse import unquote

import httpx
import pytest
from fastapi.testclient import TestClient

from core.security import webhook_secret
from main import create_app
from models.db_schemas import ServiceRequest
from services.fields import FieldError, contains_sensitive, v_date, v_phone, v_time
from services.notify_service import Notifier, sign
from tests.conftest import WEBHOOK_URL


class FakeSMTP:
    sent: list = []

    def __init__(self, host, port, timeout=None):
        self.host = host

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self):
        pass

    def login(self, user, pwd):
        pass

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)


@pytest.fixture
def wired(settings, fake_llm, monkeypatch):
    settings.SMTP_HOST = "smtp.test"
    settings.SECRET_KEY = "test-secret"
    FakeSMTP.sent = []
    monkeypatch.setattr("services.notify_service.smtplib.SMTP", FakeSMTP)
    hooks: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        hooks.append(request)
        return httpx.Response(200)

    app = create_app(settings, llm=fake_llm)
    notifier = Notifier(settings, http=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    app.state.notifier = notifier
    app.state.handoff.notifier = notifier
    with TestClient(app) as client:
        yield app, client, hooks


def say(client, text, sid, **kw):
    r = client.post("/api/v1/hotel-demo/chat", json={"message": text, "session_id": sid, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def test_booking_end_to_end(wired):
    app, client, hooks = wired
    sid = "sess-booking-001"

    first = say(client, "I want to book a room", sid)
    assert first["handoff"]["status"] == "collecting"
    assert first["handoff"]["department"]["id"] == "reservations"
    assert first["answer"].endswith("May I have your full name?")

    r = say(client, "Sara, phone +20 100 555 1234", sid)
    assert r["handoff"]["fields"] == {"name": "Sara Ali", "phone": "+201005551234"}
    assert "arrival" in r["answer"]

    r = say(client, "15 Jan to 18 Jan, 2 guests", sid)
    assert "special requests" in r["answer"].lower()

    # a question in the middle is answered from the KB, then the flow resumes
    r = say(client, "what time is breakfast?", sid)
    assert r["answer"].startswith("Breakfast is served") and "To continue your request" in r["answer"]

    r = say(client, "sea view please", sid)
    assert r["handoff"]["status"] == "confirming"
    assert "• Check-in: 2099-01-15" in r["answer"]
    assert [a["label"] for a in r["suggested_actions"]] == ["Confirm", "Edit", "Cancel"]

    done = say(client, "Confirm", sid)
    ref = done["handoff"]["reference"]
    assert re.fullmatch(r"SB-\d{6}-[A-Z2-9]{4}", ref)
    assert ref in done["answer"]
    wa = done["handoff"]["whatsapp_url"]
    assert wa.startswith("https://wa.me/201000000001?text=") and ref in unquote(wa)

    # background notifications ran on the app's loop before TestClient shutdown; check results
    client.__exit__(None, None, None)
    assert len(hooks) == 1
    payload = json.loads(hooks[0].content)
    assert payload["reference"] == ref and payload["fields"]["guests"] == "2"
    assert hooks[0].headers["X-Concierge-Signature"] == sign(
        hooks[0].content, webhook_secret("test-secret", "hotel-demo")
    )
    assert str(hooks[0].url) == WEBHOOK_URL
    assert len(FakeSMTP.sent) == 1 and FakeSMTP.sent[0]["To"] == "reservations@sahar-bay.example"
    with app.state.db.session_factory() as db:
        req = db.query(ServiceRequest).filter_by(reference=ref).one()
        assert req.status == "new" and req.department == "reservations"
        assert req.fields["notes"] == "sea view please"
        assert req.notified_email and req.notified_webhook and req.notify_error is None


def test_quick_action_and_cancel(wired):
    _, client, _ = wired
    sid = "sess-cancel-0001"
    r = say(client, "", sid, action="handoff:spa")
    assert r["handoff"]["department"]["id"] == "spa"
    assert r["answer"].startswith("Happy to arrange that with our Spa team")
    r = say(client, "cancel", sid)
    assert r["handoff"]["status"] == "cancelled"
    r = say(client, "What time is check-in?", sid)
    assert r["handoff"] is None


def test_arabic_flow_with_heuristic_fallback(wired):
    _, client, _ = wired
    sid = "sess-arabic-0001"
    r = say(client, "", sid, action="handoff:front-desk", language="ar")
    assert "الاسم" in r["answer"]
    r = say(client, "أحمد محمود", sid)  # scripted extractor finds nothing -> answer goes to the asked field
    assert r["handoff"]["fields"]["name"] == "أحمد محمود"
    r = say(client, "٠١٠٠٥٥٥١٢٣٤", sid)
    assert r["handoff"]["fields"]["phone"] == "01005551234"
    r = say(client, "لا", sid)  # no notes
    assert r["handoff"]["status"] == "confirming" and "هل أرسله" in r["answer"]
    r = say(client, "تأكيد", sid)
    assert r["handoff"]["status"] == "submitted" and "رقمك المرجعي" in r["answer"]


def test_invalid_values_are_reasked(wired):
    _, client, _ = wired
    sid = "sess-invalid-001"
    say(client, "", sid, action="handoff:front-desk")
    say(client, "Mona", sid)
    r = say(client, "123", sid)
    assert r["answer"].startswith("Please share a full phone number.")


def test_field_validators():
    assert v_phone("00 20 100 555 1234") == "+201005551234"
    assert v_time("7:30 pm") == "19:30" and v_time("٨ م") == "20:00"
    with pytest.raises(FieldError):
        v_date("2000-01-01")
    assert contains_sensitive("card 4111-1111-1111-1111") and not contains_sensitive("call +20 100 555 1234")
