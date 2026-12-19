import json

import pytest
import respx

from app.config import get_settings
from app.connectors.whatsapp import FakeWhatsApp, WhatsApp, get_whatsapp
from app.core.errors import ConnectorUnavailable, MessagingUnavailable

MESSAGES = "https://graph.facebook.com/v25.0/123/messages"
MEDIA = "https://graph.facebook.com/v25.0/123/media"


@pytest.fixture
def live(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CONNECTORS_MODE", "live")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "123")
    monkeypatch.setenv("WHATSAPP_TOKEN", "secret-token")
    monkeypatch.setenv("WHATSAPP_LOGIN_TEMPLATE", "fangnie_code_connexion")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def sent(route: respx.Route) -> dict:
    request = route.calls.last.request
    assert request.headers["Authorization"] == "Bearer secret-token"
    return json.loads(request.content)


@respx.mock
async def test_login_code_uses_the_authentication_template(live: None) -> None:
    route = respx.post(MESSAGES).respond(200, json={"messages": [{"id": "wamid"}]})
    await get_whatsapp().send_login_code("+224620000001", "123456")
    template = sent(route)["template"]
    assert sent(route)["to"] == "+224620000001"
    assert template["name"] == "fangnie_code_connexion"
    assert template["language"] == {"code": "fr"}
    button = template["components"][1]
    assert button["sub_type"] == "url" and button["parameters"][0]["text"] == "123456"


@respx.mock
async def test_login_code_falls_back_to_free_text(
    live: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("WHATSAPP_LOGIN_TEMPLATE", "")
    get_settings.cache_clear()
    route = respx.post(MESSAGES).respond(200, json={})
    await get_whatsapp().send_login_code("+224620000001", "123456")
    body = sent(route)
    assert body["type"] == "text"
    assert body["text"]["body"].startswith("123456 est votre code de connexion")


@respx.mock
async def test_text_and_template_bodies(live: None) -> None:
    route = respx.post(MESSAGES).respond(200, json={})
    whatsapp = get_whatsapp()
    await whatsapp.send_text("+224620000001", "Bonjour")
    assert sent(route)["text"] == {"body": "Bonjour"}
    await whatsapp.send_template("+224620000001", "fangnie_relance_d1")
    body = sent(route)
    assert body["type"] == "template"
    assert body["template"] == {"name": "fangnie_relance_d1", "language": {"code": "fr"}}


@respx.mock
async def test_document_is_uploaded_then_sent(live: None) -> None:
    upload = respx.post(MEDIA).respond(200, json={"id": "media-1"})
    route = respx.post(MESSAGES).respond(200, json={})
    await get_whatsapp().send_document("+224620000001", "devis.pdf", b"%PDF", "Votre devis")
    assert b"application/pdf" in upload.calls.last.request.content
    assert sent(route)["document"] == {
        "id": "media-1",
        "filename": "devis.pdf",
        "caption": "Votre devis",
    }


@respx.mock
async def test_a_refusal_does_not_leak_the_token(live: None) -> None:
    respx.post(MESSAGES).respond(400, json={"error": {"code": 131047}})
    with pytest.raises(MessagingUnavailable) as raised:
        await WhatsApp().send_text("+224620000001", "Bonjour")
    assert "secret-token" not in repr(raised.value.__cause__)


async def test_live_without_settings_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CONNECTORS_MODE", "live")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "")
    monkeypatch.setenv("WHATSAPP_TOKEN", "")
    get_settings.cache_clear()
    with pytest.raises(ConnectorUnavailable):
        get_whatsapp()
    get_settings.cache_clear()


def test_fake_stays_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CONNECTORS_MODE", "fake")
    monkeypatch.setenv("APP_ENV", "dev")
    get_settings.cache_clear()
    assert isinstance(get_whatsapp(), FakeWhatsApp)
    monkeypatch.setenv("APP_ENV", "prod")
    get_settings.cache_clear()
    with pytest.raises(MessagingUnavailable):
        get_whatsapp()
    get_settings.cache_clear()
