from __future__ import annotations

from pydantic import BaseModel, Field


class Classification(BaseModel):
    category: str
    intent: str | None = None
    language: str | None = None
    urgency: str = "normal"
    confidence: float = Field(ge=0, le=1)
    method: str  # reglas | ia | ninguno
    reasons: list[str] = Field(default_factory=list)
    needs_review: bool = False


class MailMessage(BaseModel):
    id: str
    adapter: str
    external_id: str
    thread_id: str | None = None
    sender: str | None = None
    recipients: list[str] = Field(default_factory=list)
    subject: str | None = None
    body: str | None = None
    received_at: str | None = None
    classification: Classification | None = None


class IncomingMessage(BaseModel):
    """Mensaje tal como lo envía la extensión del navegador."""

    external_id: str
    thread_id: str | None = None
    sender: str | None = None
    recipients: list[str] = Field(default_factory=list)
    subject: str | None = None
    body: str | None = None
    received_at: str | None = None


class Draft(BaseModel):
    id: int
    message_id: str | None
    skill: str | None
    provider: str
    to_addrs: list[str]
    subject: str | None
    body: str
    status: str
    created_at: str


class DraftRequest(BaseModel):
    skill: str = "borrador-respuesta"
    instructions: str | None = None
    push_to_mailbox: bool = False


class CommandResult(BaseModel):
    ok: bool
    result: dict | None = None
