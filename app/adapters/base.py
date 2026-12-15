"""Interfaz común para los conectores de correo.

Cualquier buzón (Outlook Web, Gmail, IMAP, Microsoft Graph...) se conecta
implementando esta interfaz. El resto de la aplicación solo habla con ella.

En la fase 1 no hay envío: la interfaz solo permite leer y crear borradores.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.models import MailMessage


@runtime_checkable
class MailAdapter(Protocol):
    name: str

    def list_messages(self, limit: int = 50) -> list[MailMessage]:
        """Mensajes conocidos, del más reciente al más antiguo."""
        ...

    def get_message(self, message_id: str) -> MailMessage | None:
        ...

    def create_draft(
        self,
        *,
        to: list[str],
        subject: str | None,
        body: str,
        in_reply_to: str | None = None,
    ) -> dict:
        """Crea un borrador en el buzón (nunca lo envía).

        Devuelve un dict con información del borrador o de la orden encolada.
        """
        ...
