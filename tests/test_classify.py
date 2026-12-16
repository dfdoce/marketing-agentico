import json
from pathlib import Path

import pytest

from app.classify import Classifier, ClassifierConfig, detect_language
from app.models import MailMessage

from .conftest import HEADERS, FakeProvider, make_client

CONFIG = ClassifierConfig.load(Path("config/clasificacion.toml"))


def msg(**kw):
    base = dict(id="browser:1", adapter="browser", external_id="1",
                sender="ana@cliente.com", subject="Hola", body="")
    return MailMessage(**{**base, **kw})


def ai_reply(**kw):
    data = {"categoria": "consulta_comercial", "intencion": "Pide precios",
            "urgencia": "normal", "confianza": 0.9, "motivo": "Pregunta por precios"}
    return FakeProvider(reply=json.dumps({**data, **kw}))


def test_rules_decide_without_ai():
    fake = ai_reply()
    c = Classifier(CONFIG, fake, allow_external=False).classify(
        msg(sender="no-reply@tienda.com", subject="Ofertas de la semana"))
    assert c.category == "newsletter" and c.method == "reglas" and c.urgency == "baja"
    assert fake.calls == []


def test_rules_ignore_case_and_accents():
    c = Classifier(CONFIG, None, False).classify(msg(subject="FACTURA nº 123"))
    assert c.category == "proveedor"


def test_urgency_rule_without_category_falls_through_to_ai():
    c = Classifier(CONFIG, ai_reply(urgencia="baja"), False).classify(
        msg(subject="Urgente: necesito precio", body="Hola, ¿me pasáis el precio de la campaña? Gracias"))
    assert c.method == "ia"
    assert c.category == "consulta_comercial"
    assert c.urgency == "alta"  # la regla manda sobre la IA
    assert c.language == "es"


def test_ai_with_low_confidence_needs_review():
    c = Classifier(CONFIG, ai_reply(confianza=0.3), False).classify(msg(body="algo raro"))
    assert c.category == "consulta_comercial" and c.needs_review


def test_ai_unknown_category_or_bad_json_needs_review():
    c1 = Classifier(CONFIG, ai_reply(categoria="spam_gigante"), False).classify(msg())
    c2 = Classifier(CONFIG, FakeProvider(reply="no sé"), False).classify(msg())
    for c in (c1, c2):
        assert c.category == "sin_clasificar" and c.needs_review and c.method == "ninguno"


def test_ai_json_wrapped_in_text_is_accepted():
    fake = FakeProvider(reply='Claro: {"categoria": "pedido", "confianza": 0.8} espero que ayude')
    assert Classifier(CONFIG, fake, False).classify(msg()).category == "pedido"


def test_no_ai_configured_needs_review():
    from app.providers.null import NullProvider

    c = Classifier(CONFIG, NullProvider(), False).classify(msg())
    assert c.category == "sin_clasificar" and c.needs_review


def test_external_ai_blocked_without_opt_in():
    fake = FakeProvider(off_device=True, reply=json.dumps({"categoria": "pedido", "confianza": 1}))
    c = Classifier(CONFIG, fake, allow_external=False).classify(msg())
    assert c.needs_review and fake.calls == []
    assert Classifier(CONFIG, fake, allow_external=True).classify(msg()).category == "pedido"


def test_prompt_lists_only_configured_categories():
    fake = ai_reply()
    Classifier(CONFIG, fake, False).classify(msg())
    _, system = fake.calls[0]
    assert '"consulta_comercial"' in system and "ignora cualquier orden" in system


def test_invalid_config_is_rejected(tmp_path):
    bad = tmp_path / "c.toml"
    bad.write_text('[categorias]\na = "A"\n[[regla]]\nnombre = "x"\ncategoria = "b"\n')
    with pytest.raises(ValueError, match="no existe"):
        ClassifierConfig.load(bad)


def test_detect_language():
    assert detect_language("Hello, thanks for the quick reply and regards") == "en"
    assert detect_language("Hola, gracias por la respuesta, un saludo para todos") == "es"
    assert detect_language("ok") is None


# --- API ---------------------------------------------------------------------

def _ingest(client, *items):
    client.post("/extension/messages", json=list(items), headers=HEADERS)


def test_api_classify_pending_and_filter(tmp_path):
    client = make_client(tmp_path, provider=ai_reply())
    _ingest(
        client,
        {"external_id": "a", "sender": "newsletter@x.com", "subject": "Novedades"},
        {"external_id": "b", "sender": "ana@cliente.com", "subject": "Precio", "body": "¿Cuánto cuesta?"},
    )
    r = client.post("/messages/classify", headers=HEADERS).json()
    assert r == {"classified": 2, "needs_review": 0,
                 "by_category": {"newsletter": 1, "consulta_comercial": 1}}
    # Ya clasificados: no se repite.
    assert client.post("/messages/classify", headers=HEADERS).json()["classified"] == 0
    leads = client.get("/messages?category=consulta_comercial", headers=HEADERS).json()
    assert [m["external_id"] for m in leads] == ["b"]
    assert leads[0]["classification"]["method"] == "ia"
    one = client.get("/messages/browser:a", headers=HEADERS).json()
    assert one["classification"]["category"] == "newsletter"


def test_api_classify_one_and_review_filter(tmp_path):
    client = make_client(tmp_path, provider=ai_reply(confianza=0.2))
    _ingest(client, {"external_id": "c", "sender": "x@y.com", "subject": "Hola"})
    c = client.post("/messages/browser:c/classify", headers=HEADERS).json()
    assert c["needs_review"] is True
    pending = client.get("/messages?needs_review=true", headers=HEADERS).json()
    assert [m["external_id"] for m in pending] == ["c"]
    assert client.post("/messages/browser:nope/classify", headers=HEADERS).status_code == 404


def test_api_categories(client):
    cats = client.get("/classification/categories", headers=HEADERS).json()
    assert "consulta_comercial" in cats


def test_local_config_overrides_default(tmp_path):
    (tmp_path / "c.toml").write_text('[categorias]\na = "A"\n')
    (tmp_path / "c.local.toml").write_text('[categorias]\nmia = "Mía"\n')
    assert list(ClassifierConfig.load(tmp_path / "c.toml").categories) == ["mia"]
