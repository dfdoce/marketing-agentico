"""Arranca la API en segundo plano (lo usa el instalador de Windows).

Escribe la salida en data/logs/servicio.log porque pythonw no tiene consola.
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

log_dir = ROOT / "data" / "logs"
log_dir.mkdir(parents=True, exist_ok=True)
log = open(log_dir / "servicio.log", "a", encoding="utf-8", buffering=1)
sys.stdout = sys.stderr = log

import uvicorn  # noqa: E402

from app.config import load_dotenv  # noqa: E402

port = int(os.environ.get("MA_PORT") or load_dotenv().get("MA_PORT") or 8765)
uvicorn.run("app.main:create_app", factory=True, host="127.0.0.1", port=port, log_config=None)
