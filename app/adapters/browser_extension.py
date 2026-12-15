"""Adaptador que trabaja a través de la extensión del navegador.

La extensión es quien ve la web del correo. Funciona en dos sentidos:

- La extensión envía los mensajes que lee a POST /extension/messages
  y este adaptador los guarda en SQLite.
- Cuando la aplicación quiere hacer algo en el buzón (crear un borrador),
  el adaptador encola una orden en `extension_commands`; la extensión la
  recoge con GET /extension/commands y confirma el resultado.

Así el adaptador no depende de qué web de correo sea: eso lo resuelve el
conector de sitio dentro de la extensión.
"""

from __future__ import annotations

from app.db import Database, dumps, loads
from app.models import IncomingMessage, MailMessage

ALLOWED_COMMANDS = {"create_draft", "fetch_messages"}


class BrowserExtensionAdapter:
    name = "browser"

    def __init__(self, db: Database):
        self.db = db

    # --- Lectura -----------------------------------------------------------

    def _row_to_message(self, row: dict) -> MailMessage:
        return MailMessage(
            id=row["id"],
            adapter=row["adapter"],
            external_id=row["external_id"],
            thread_id=row["thread_id"],
            sender=row["sender"],
            recipients=loads(row["recipients"], []),
            subject=row["subject"],
            body=row["body"],
            received_at=row["received_at"],
        )

    def list_messages(self, limit: int = 50) -> list[MailMessage]:
        rows = self.db.query(
            "SELECT * FROM messages WHERE adapter = ? "
            "ORDER BY COALESCE(received_at, ingested_at) DESC LIMIT ?",
            (self.name, limit),
        )
        return [self._row_to_message(r) for r in rows]

    def get_message(self, message_id: str) -> MailMessage | None:
        rows = self.db.query(
            "SELECT * FROM messages WHERE id = ? AND adapter = ?",
            (message_id, self.name),
        )
        return self._row_to_message(rows[0]) if rows else None

    def ingest(self, items: list[IncomingMessage]) -> int:
        """Guarda (o actualiza) los mensajes que envía la extensión."""
        for m in items:
            self.db.execute(
                """
                INSERT INTO messages
                    (id, adapter, external_id, thread_id, sender, recipients,
                     subject, body, received_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    thread_id = excluded.thread_id,
                    sender = excluded.sender,
                    recipients = excluded.recipients,
                    subject = excluded.subject,
                    -- La lista solo trae un extracto: no pisar un cuerpo completo
                    -- ya guardado con uno más corto.
                    body = CASE
                        WHEN length(COALESCE(excluded.body, '')) >= length(COALESCE(messages.body, ''))
                        THEN excluded.body ELSE messages.body END,
                    received_at = excluded.received_at
                """,
                (
                    f"{self.name}:{m.external_id}",
                    self.name,
                    m.external_id,
                    m.thread_id,
                    m.sender,
                    dumps(m.recipients),
                    m.subject,
                    m.body,
                    m.received_at,
                ),
            )
        return len(items)

    # --- Escritura (solo borradores) ---------------------------------------

    def enqueue(self, kind: str, payload: dict) -> int:
        if kind not in ALLOWED_COMMANDS:
            raise ValueError(f"Orden no permitida: {kind}")
        cur = self.db.execute(
            "INSERT INTO extension_commands (kind, payload) VALUES (?, ?)",
            (kind, dumps(payload)),
        )
        return int(cur.lastrowid)

    def create_draft(
        self,
        *,
        to: list[str],
        subject: str | None,
        body: str,
        in_reply_to: str | None = None,
    ) -> dict:
        external_reply = None
        if in_reply_to:
            msg = self.get_message(in_reply_to)
            external_reply = msg.external_id if msg else None
        command_id = self.enqueue(
            "create_draft",
            {
                "to": to,
                "subject": subject,
                "body": body,
                "in_reply_to": external_reply,
            },
        )
        return {"command_id": command_id, "status": "queued"}

    # --- Cola de órdenes ---------------------------------------------------

    def pending_commands(self, limit: int = 20) -> list[dict]:
        rows = self.db.query(
            "SELECT id, kind, payload, created_at FROM extension_commands "
            "WHERE status = 'pending' ORDER BY id LIMIT ?",
            (limit,),
        )
        return [{**r, "payload": loads(r["payload"], {})} for r in rows]

    def complete_command(self, command_id: int, ok: bool, result: dict | None) -> bool:
        cur = self.db.execute(
            "UPDATE extension_commands SET status = ?, result = ?, "
            "updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') "
            "WHERE id = ? AND status = 'pending'",
            ("done" if ok else "failed", dumps(result or {}), command_id),
        )
        return cur.rowcount > 0
