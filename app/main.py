"""API principal.

Ejecutar en local (solo escucha en este equipo):

    uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8765
"""

from __future__ import annotations

import secrets

from fastapi import Depends, FastAPI, Header, HTTPException

from app.adapters import BrowserExtensionAdapter
from app.classify import Classifier, ClassifierConfig
from app.config import Settings
from app.db import Database, dumps, loads
from app.models import Classification, CommandResult, Draft, DraftRequest, IncomingMessage, MailMessage
from app.providers import AIProvider, ExternalDataBlocked, build_provider
from app.providers.base import guard
from app.skills import load_skills


def create_app(settings: Settings | None = None, provider: AIProvider | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    db = Database(settings.db_path)
    adapter = BrowserExtensionAdapter(db)
    ai = provider or build_provider(settings)

    app = FastAPI(title="marketing-agentico", version="0.1.0")
    app.state.settings = settings
    app.state.db = db
    app.state.adapter = adapter
    app.state.provider = ai

    def require_token(x_bridge_token: str = Header(default="")) -> None:
        if not settings.bridge_token:
            raise HTTPException(503, "Configura MA_BRIDGE_TOKEN antes de usar la API")
        if not secrets.compare_digest(x_bridge_token, settings.bridge_token):
            raise HTTPException(401, "Token incorrecto")

    auth = [Depends(require_token)]

    @app.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "adapter": adapter.name,
            "ai_provider": ai.name,
            "ai_sends_data_off_device": ai.sends_data_off_device,
            "allow_external": settings.allow_external,
        }

    # --- Lectura --------------------------------------------------------------

    def _attach_classifications(messages: list[MailMessage]) -> list[MailMessage]:
        if not messages:
            return messages
        marks = ",".join("?" for _ in messages)
        rows = db.query(f"SELECT * FROM classifications WHERE message_id IN ({marks})", tuple(m.id for m in messages))
        by_id = {r["message_id"]: r for r in rows}
        for m in messages:
            r = by_id.get(m.id)
            if r:
                m.classification = Classification(
                    **{**r, "reasons": loads(r["reasons"], []), "needs_review": bool(r["needs_review"])}
                )
        return messages

    @app.get("/messages", response_model=list[MailMessage], dependencies=auth)
    def list_messages(
        limit: int = 50, category: str | None = None, needs_review: bool | None = None
    ) -> list[MailMessage]:
        limit = min(max(limit, 1), 500)
        filtering = category is not None or needs_review is not None
        msgs = _attach_classifications(adapter.list_messages(limit=500 if filtering else limit))
        if category is not None:
            msgs = [m for m in msgs if m.classification and m.classification.category == category]
        if needs_review is not None:
            msgs = [m for m in msgs if m.classification and m.classification.needs_review == needs_review]
        return msgs[:limit]

    @app.get("/messages/{message_id}", response_model=MailMessage, dependencies=auth)
    def get_message(message_id: str) -> MailMessage:
        msg = adapter.get_message(message_id)
        if not msg:
            raise HTTPException(404, "Mensaje no encontrado")
        return _attach_classifications([msg])[0]

    # --- Clasificación ----------------------------------------------------------

    def _classifier() -> Classifier:
        try:
            config = ClassifierConfig.load(settings.classification_config)
        except (OSError, ValueError) as exc:
            raise HTTPException(500, f"Configuración de clasificación no válida: {exc}") from exc
        return Classifier(config, ai, settings.allow_external)

    def _store_classification(message_id: str, c: Classification) -> None:
        db.execute(
            """
            INSERT INTO classifications
                (message_id, category, intent, language, urgency, confidence, method, reasons, needs_review)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(message_id) DO UPDATE SET
                category = excluded.category, intent = excluded.intent,
                language = excluded.language, urgency = excluded.urgency,
                confidence = excluded.confidence, method = excluded.method,
                reasons = excluded.reasons, needs_review = excluded.needs_review,
                classified_at = strftime('%Y-%m-%dT%H:%M:%fZ','now')
            """,
            (message_id, c.category, c.intent, c.language, c.urgency, c.confidence,
             c.method, dumps(c.reasons), int(c.needs_review)),
        )

    @app.get("/classification/categories", dependencies=auth)
    def classification_categories() -> dict[str, str]:
        return _classifier().config.categories

    @app.post("/messages/classify", dependencies=auth)
    def classify_many(limit: int = 50, only_pending: bool = True) -> dict:
        """Clasifica los mensajes guardados (por defecto, solo los que no lo están)."""
        classifier = _classifier()
        limit = min(max(limit, 1), 500)
        sql = "SELECT m.id FROM messages m"
        if only_pending:
            sql += " LEFT JOIN classifications c ON c.message_id = m.id WHERE c.message_id IS NULL"
        sql += " ORDER BY COALESCE(m.received_at, m.ingested_at) DESC LIMIT ?"
        ids = [r["id"] for r in db.query(sql, (limit,))]
        review = 0
        by_category: dict[str, int] = {}
        for mid in ids:
            msg = adapter.get_message(mid)
            if not msg:
                continue
            c = classifier.classify(msg)
            _store_classification(mid, c)
            review += int(c.needs_review)
            by_category[c.category] = by_category.get(c.category, 0) + 1
        return {"classified": len(ids), "needs_review": review, "by_category": by_category}

    @app.post("/messages/{message_id}/classify", response_model=Classification, dependencies=auth)
    def classify_one(message_id: str) -> Classification:
        msg = adapter.get_message(message_id)
        if not msg:
            raise HTTPException(404, "Mensaje no encontrado")
        c = _classifier().classify(msg)
        _store_classification(message_id, c)
        return c

    # --- Borradores -----------------------------------------------------------

    def _row_to_draft(row: dict) -> Draft:
        return Draft(**{**row, "to_addrs": loads(row["to_addrs"], [])})

    @app.post("/messages/{message_id}/draft", response_model=Draft, dependencies=auth)
    def draft_reply(message_id: str, req: DraftRequest) -> Draft:
        msg = adapter.get_message(message_id)
        if not msg:
            raise HTTPException(404, "Mensaje no encontrado")
        skills = load_skills(settings.skills_dir)
        skill = skills.get(req.skill)
        if not skill:
            raise HTTPException(400, f"Skill desconocida: {req.skill}")
        try:
            guard(ai, settings)
        except ExternalDataBlocked as exc:
            raise HTTPException(403, str(exc)) from exc

        prompt = (
            f"De: {msg.sender or ''}\nAsunto: {msg.subject or ''}\n\n{msg.body or ''}"
        )
        if req.instructions:
            prompt += f"\n\nIndicaciones adicionales: {req.instructions}"
        try:
            body = ai.generate(prompt, system=skill.instructions)
        except Exception as exc:  # error del proveedor (red, CLI, modelo)
            raise HTTPException(502, f"Error del proveedor de IA: {exc}") from exc

        subject = msg.subject or ""
        if subject and not subject.lower().startswith(("re:", "re ")):
            subject = f"RE: {subject}"
        to = [msg.sender] if msg.sender else []

        cur = db.execute(
            "INSERT INTO drafts (message_id, skill, provider, to_addrs, subject, body) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (msg.id, skill.name, ai.name, dumps(to), subject, body),
        )
        draft_id = int(cur.lastrowid)
        if req.push_to_mailbox:
            queued = adapter.create_draft(to=to, subject=subject, body=body, in_reply_to=msg.id)
            db.execute(
                "UPDATE drafts SET status = 'queued', command_id = ? WHERE id = ?",
                (queued["command_id"], draft_id),
            )
        return _row_to_draft(db.query("SELECT * FROM drafts WHERE id = ?", (draft_id,))[0])

    @app.get("/drafts", response_model=list[Draft], dependencies=auth)
    def list_drafts(limit: int = 50) -> list[Draft]:
        rows = db.query("SELECT * FROM drafts ORDER BY id DESC LIMIT ?", (min(max(limit, 1), 500),))
        return [_row_to_draft(r) for r in rows]

    @app.get("/skills", dependencies=auth)
    def list_skills() -> list[dict]:
        return [
            {"name": s.name, "description": s.description}
            for s in load_skills(settings.skills_dir).values()
        ]

    # --- Extensión del navegador ----------------------------------------------

    @app.post("/extension/messages", dependencies=auth)
    def extension_ingest(items: list[IncomingMessage]) -> dict:
        return {"ingested": adapter.ingest(items)}

    @app.post("/mailbox/sync", dependencies=auth)
    def mailbox_sync(limit: int = 50) -> dict:
        """Pide a la extensión que lea la bandeja en su próxima consulta."""
        command_id = adapter.enqueue("fetch_messages", {"limit": min(max(limit, 1), 200)})
        return {"command_id": command_id, "status": "queued"}

    @app.get("/extension/commands", dependencies=auth)
    def extension_commands() -> list[dict]:
        return adapter.pending_commands()

    @app.post("/extension/commands/{command_id}/result", dependencies=auth)
    def extension_command_result(command_id: int, res: CommandResult) -> dict:
        if not adapter.complete_command(command_id, res.ok, res.result):
            raise HTTPException(404, "Orden no encontrada o ya completada")
        db.execute(
            "UPDATE drafts SET status = ? WHERE command_id = ?",
            ("in_mailbox" if res.ok else "failed", command_id),
        )
        return {"ok": True}

    return app

