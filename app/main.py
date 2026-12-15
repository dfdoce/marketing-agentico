"""API principal.

Ejecutar en local (solo escucha en este equipo):

    uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8765
"""

from __future__ import annotations

import secrets

from fastapi import Depends, FastAPI, Header, HTTPException

from app.adapters import BrowserExtensionAdapter
from app.config import Settings
from app.db import Database, dumps, loads
from app.models import CommandResult, Draft, DraftRequest, IncomingMessage, MailMessage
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

    @app.get("/messages", response_model=list[MailMessage], dependencies=auth)
    def list_messages(limit: int = 50) -> list[MailMessage]:
        return adapter.list_messages(limit=min(max(limit, 1), 500))

    @app.get("/messages/{message_id}", response_model=MailMessage, dependencies=auth)
    def get_message(message_id: str) -> MailMessage:
        msg = adapter.get_message(message_id)
        if not msg:
            raise HTTPException(404, "Mensaje no encontrado")
        return msg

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

