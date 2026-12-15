"""Skills de los agentes escritas en Markdown.

Formato de un fichero `skills/<nombre>.md`:

    ---
    name: borrador-respuesta
    description: Redacta una respuesta a un correo recibido
    ---
    Instrucciones para el modelo...

La cabecera es opcional; si falta, el nombre es el del fichero.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    instructions: str


def _parse(path: Path) -> Skill:
    text = path.read_text(encoding="utf-8")
    meta: dict[str, str] = {}
    body = text
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            for line in parts[1].strip().splitlines():
                if ":" in line:
                    key, value = line.split(":", 1)
                    meta[key.strip()] = value.strip()
            body = parts[2]
    return Skill(
        name=meta.get("name", path.stem),
        description=meta.get("description", ""),
        instructions=body.strip(),
    )


def load_skills(directory: Path) -> dict[str, Skill]:
    if not directory.is_dir():
        return {}
    skills = (_parse(p) for p in sorted(directory.glob("*.md")))
    return {s.name: s for s in skills}
