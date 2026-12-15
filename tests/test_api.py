from app.config import Settings
from app.providers import ExternalDataBlocked, build_provider
from app.providers.base import guard
from app.providers.ollama import OllamaProvider
from app.skills import load_skills
from pathlib import Path

from .conftest import HEADERS, FakeProvider, make_client

MSG = {
    "external_id": "abc",
    "sender": "cliente@example.com",
    "recipients": ["yo@example.com"],
    "subject": "Presupuesto",
    "body": "¿Me pasáis precios?",
    "received_at": "2026-12-15T10:00:00Z",
}


def ingest(client, *items):
    r = client.post("/extension/messages", json=list(items) or [MSG], headers=HEADERS)
    assert r.status_code == 200
    return r.json()


def test_health_shows_privacy_defaults(client):
    body = client.get("/health").json()
    assert body["allow_external"] is False
    assert body["ai_sends_data_off_device"] is False


def test_requires_token(client):
    assert client.get("/messages").status_code == 401
    assert client.get("/messages", headers={"X-Bridge-Token": "mal"}).status_code == 401


def test_no_token_configured_blocks_api(tmp_path):
    from fastapi.testclient import TestClient
    from app.main import create_app

    c = TestClient(create_app(Settings(db_path=tmp_path / "x.db"), provider=FakeProvider()))
    assert c.get("/messages", headers={"X-Bridge-Token": ""}).status_code == 503


def test_ingest_and_read_is_idempotent(client):
    assert ingest(client) == {"ingested": 1}
    ingest(client, {**MSG, "subject": "Presupuesto (editado)"})
    msgs = client.get("/messages", headers=HEADERS).json()
    assert len(msgs) == 1
    assert msgs[0]["id"] == "browser:abc"
    assert msgs[0]["subject"] == "Presupuesto (editado)"
    one = client.get("/messages/browser:abc", headers=HEADERS).json()
    assert one["recipients"] == ["yo@example.com"]
    assert client.get("/messages/browser:nope", headers=HEADERS).status_code == 404


def test_draft_stays_local_by_default(client):
    ingest(client)
    r = client.post("/messages/browser:abc/draft", json={}, headers=HEADERS)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["status"] == "local"
    assert d["to_addrs"] == ["cliente@example.com"]
    assert d["subject"] == "RE: Presupuesto"
    assert d["body"] == "Gracias por escribirnos."
    assert client.get("/extension/commands", headers=HEADERS).json() == []


def test_draft_uses_skill_as_system_prompt(tmp_path):
    fake = FakeProvider()
    c = make_client(tmp_path, provider=fake)
    ingest(c)
    c.post("/messages/browser:abc/draft", json={"instructions": "Ofrece una llamada"}, headers=HEADERS)
    prompt, system = fake.calls[0]
    assert "¿Me pasáis precios?" in prompt and "Ofrece una llamada" in prompt
    assert "No inventes precios" in system


def test_push_draft_to_mailbox_round_trip(client):
    ingest(client)
    d = client.post(
        "/messages/browser:abc/draft", json={"push_to_mailbox": True}, headers=HEADERS
    ).json()
    assert d["status"] == "queued"
    cmds = client.get("/extension/commands", headers=HEADERS).json()
    assert len(cmds) == 1 and cmds[0]["kind"] == "create_draft"
    assert cmds[0]["payload"]["in_reply_to"] == "abc"
    r = client.post(f"/extension/commands/{cmds[0]['id']}/result", json={"ok": True}, headers=HEADERS)
    assert r.status_code == 200
    assert client.get("/extension/commands", headers=HEADERS).json() == []
    assert client.get("/drafts", headers=HEADERS).json()[0]["status"] == "in_mailbox"
    # No se puede completar dos veces.
    again = client.post(f"/extension/commands/{cmds[0]['id']}/result", json={"ok": True}, headers=HEADERS)
    assert again.status_code == 404


def test_unknown_skill(client):
    ingest(client)
    r = client.post("/messages/browser:abc/draft", json={"skill": "nope"}, headers=HEADERS)
    assert r.status_code == 400


def test_external_provider_blocked_without_opt_in(tmp_path):
    fake = FakeProvider(off_device=True)
    c = make_client(tmp_path, provider=fake)
    ingest(c)
    r = c.post("/messages/browser:abc/draft", json={}, headers=HEADERS)
    assert r.status_code == 403
    assert fake.calls == []


def test_external_provider_allowed_with_opt_in(tmp_path):
    c = make_client(tmp_path, provider=FakeProvider(off_device=True), allow_external=True)
    ingest(c)
    assert c.post("/messages/browser:abc/draft", json={}, headers=HEADERS).status_code == 200


def test_provider_factory_and_locality():
    assert build_provider(Settings()).name == "none"
    assert build_provider(Settings(ai_provider="claude_cli")).sends_data_off_device is True
    assert OllamaProvider("http://127.0.0.1:11434", "m").sends_data_off_device is False
    assert OllamaProvider("http://gpu-server.lan:11434", "m").sends_data_off_device is True
    api = build_provider(Settings(ai_provider="claude_api", anthropic_api_key="k"))
    try:
        guard(api, Settings())
        raise AssertionError("debería bloquear")
    except ExternalDataBlocked:
        pass


def test_skills_loader():
    skills = load_skills(Path("skills"))
    assert "borrador-respuesta" in skills
    assert skills["borrador-respuesta"].description


def test_dotenv_loading(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text("# comentario\nMA_AI_PROVIDER=ollama\nMA_BRIDGE_TOKEN=\"abc\"\nMA_ALLOW_EXTERNAL=false\n")
    monkeypatch.setenv("MA_ALLOW_EXTERNAL", "true")
    s = Settings.from_env(f)
    assert s.ai_provider == "ollama"
    assert s.bridge_token == "abc"
    assert s.allow_external is True  # el entorno gana al .env


def test_list_preview_does_not_overwrite_full_body(client):
    ingest(client, {**MSG, "body": "Cuerpo completo del correo con todos los detalles."})
    ingest(client, {**MSG, "body": "Cuerpo completo"})
    msg = client.get("/messages/browser:abc", headers=HEADERS).json()
    assert msg["body"] == "Cuerpo completo del correo con todos los detalles."


def test_mailbox_sync_queues_fetch(client):
    r = client.post("/mailbox/sync?limit=20", headers=HEADERS)
    assert r.json()["status"] == "queued"
    cmds = client.get("/extension/commands", headers=HEADERS).json()
    assert cmds[0]["kind"] == "fetch_messages" and cmds[0]["payload"] == {"limit": 20}
