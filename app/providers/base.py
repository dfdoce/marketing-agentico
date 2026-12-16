"""Capa de proveedores de IA intercambiables.

Proveedores disponibles (MA_AI_PROVIDER):

- none:        sin IA. Devuelve una plantilla para rellenar a mano.
- ollama:      modelo local vía Ollama. En un PC de 16 GB conviene un modelo
               pequeño (1-3B). Si mañana se migra a un servidor, basta con
               cambiar MA_OLLAMA_URL y MA_OLLAMA_MODEL.
- claude_cli:  Claude Code instalado en este ordenador (`claude -p`), con la
               suscripción del usuario. Pensado para uso individual y
               supervisado.
- claude_api:  API de Anthropic con clave (MA_ANTHROPIC_API_KEY). Es la vía
               adecuada para automatización desatendida.

Cada proveedor declara si los datos salen del equipo. Si salen y
MA_ALLOW_EXTERNAL no está activado, se lanza ExternalDataBlocked antes de
enviar nada.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable
from urllib.parse import urlparse

from app.config import Settings


class ExternalDataBlocked(RuntimeError):
    """El proveedor enviaría datos fuera del equipo y no está permitido."""


@runtime_checkable
class AIProvider(Protocol):
    name: str

    @property
    def sends_data_off_device(self) -> bool:
        ...

    def generate(self, prompt: str, *, system: str | None = None, json_output: bool = False) -> str:
        """Devuelve el texto generado. Con json_output=True se pide un objeto
        JSON (los proveedores que lo soportan lo fuerzan; el resto lo recibe
        en las instrucciones)."""
        ...


LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def is_local_url(url: str) -> bool:
    return (urlparse(url).hostname or "") in LOCAL_HOSTS


def guard(provider: AIProvider, settings: Settings) -> None:
    if provider.sends_data_off_device and not settings.allow_external:
        raise ExternalDataBlocked(
            f"El proveedor '{provider.name}' envía datos fuera de este equipo. "
            "Actívalo explícitamente con MA_ALLOW_EXTERNAL=true."
        )


def build_provider(settings: Settings) -> AIProvider:
    from .claude_api import ClaudeAPIProvider
    from .claude_cli import ClaudeCLIProvider
    from .null import NullProvider
    from .ollama import OllamaProvider

    kind = settings.ai_provider.strip().lower()
    if kind == "none":
        return NullProvider()
    if kind == "ollama":
        return OllamaProvider(settings.ollama_url, settings.ollama_model)
    if kind == "claude_cli":
        return ClaudeCLIProvider(settings.claude_cli_path, settings.claude_timeout_s)
    if kind == "claude_api":
        return ClaudeAPIProvider(settings.anthropic_api_key, settings.claude_model)
    raise ValueError(f"Proveedor de IA desconocido: {settings.ai_provider}")
