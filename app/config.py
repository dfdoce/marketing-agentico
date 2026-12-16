"""Configuración leída de variables de entorno (prefijo MA_).

Por defecto nada sale del equipo: el proveedor de IA es "none" y
MA_ALLOW_EXTERNAL está desactivado. Para usar un proveedor que envíe
datos fuera del equipo (Claude, o Ollama en otro servidor) hay que
activar MA_ALLOW_EXTERNAL=true de forma explícita.

Si existe un fichero `.env` en el directorio de trabajo, se lee también
(las variables de entorno ya definidas tienen prioridad).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "si", "sí", "on"}


def load_dotenv(path: Path = Path(".env")) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


@dataclass(frozen=True)
class Settings:
    db_path: Path = Path("data/marketing.sqlite3")
    skills_dir: Path = Path("skills")
    classification_config: Path = Path("config/clasificacion.toml")
    # Token compartido con la extensión del navegador (cabecera X-Bridge-Token).
    bridge_token: str = ""
    # Proveedor de IA: none | ollama | claude_cli | claude_api
    ai_provider: str = "none"
    # Permite que un proveedor envíe datos fuera de este equipo.
    allow_external: bool = False
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:1.5b"
    claude_cli_path: str = "claude"
    claude_timeout_s: int = 120
    anthropic_api_key: str = ""
    claude_model: str = "claude-sonnet-5-5"

    @classmethod
    def from_env(cls, dotenv: Path = Path(".env")) -> "Settings":
        env = {**load_dotenv(dotenv), **os.environ}
        return cls(
            db_path=Path(env.get("MA_DB_PATH", "data/marketing.sqlite3")),
            skills_dir=Path(env.get("MA_SKILLS_DIR", "skills")),
            classification_config=Path(env.get("MA_CLASSIFICATION_CONFIG", "config/clasificacion.toml")),
            bridge_token=env.get("MA_BRIDGE_TOKEN", ""),
            ai_provider=env.get("MA_AI_PROVIDER", "none"),
            allow_external=_bool(env.get("MA_ALLOW_EXTERNAL")),
            ollama_url=env.get("MA_OLLAMA_URL", "http://127.0.0.1:11434"),
            ollama_model=env.get("MA_OLLAMA_MODEL", "qwen2.5:1.5b"),
            claude_cli_path=env.get("MA_CLAUDE_CLI", "claude"),
            claude_timeout_s=int(env.get("MA_CLAUDE_TIMEOUT_S", "120")),
            anthropic_api_key=env.get("MA_ANTHROPIC_API_KEY", ""),
            claude_model=env.get("MA_CLAUDE_MODEL", "claude-sonnet-5-5"),
        )
