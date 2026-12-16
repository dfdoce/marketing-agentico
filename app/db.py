"""Persistencia en SQLite (módulo sqlite3 de la librería estándar)."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id          TEXT PRIMARY KEY,          -- id del adaptador (ej. "browser:<id>")
    adapter     TEXT NOT NULL,
    external_id TEXT NOT NULL,
    thread_id   TEXT,
    sender      TEXT,
    recipients  TEXT NOT NULL DEFAULT '[]', -- JSON
    subject     TEXT,
    body        TEXT,
    received_at TEXT,
    ingested_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE IF NOT EXISTS drafts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id  TEXT REFERENCES messages(id),
    skill       TEXT,
    provider    TEXT NOT NULL,
    to_addrs    TEXT NOT NULL DEFAULT '[]', -- JSON
    subject     TEXT,
    body        TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'local', -- local | queued | in_mailbox | failed
    command_id  INTEGER REFERENCES extension_commands(id),
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

-- Resultado de clasificar cada mensaje (se sobrescribe al reclasificar).
CREATE TABLE IF NOT EXISTS classifications (
    message_id   TEXT PRIMARY KEY REFERENCES messages(id),
    category     TEXT NOT NULL,
    intent       TEXT,
    language     TEXT,
    urgency      TEXT NOT NULL,
    confidence   REAL NOT NULL,
    method       TEXT NOT NULL,             -- reglas | ia | ninguno
    reasons      TEXT NOT NULL DEFAULT '[]', -- JSON
    needs_review INTEGER NOT NULL DEFAULT 0,
    classified_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_classifications_category ON classifications(category);

-- Órdenes pendientes para la extensión del navegador.
CREATE TABLE IF NOT EXISTS extension_commands (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT NOT NULL,             -- create_draft | fetch_messages
    payload     TEXT NOT NULL,             -- JSON
    status      TEXT NOT NULL DEFAULT 'pending', -- pending | done | failed
    result      TEXT,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    updated_at  TEXT
);
"""


class Database:
    def __init__(self, path: Path | str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.execute("PRAGMA foreign_keys = ON")
            if self.path != ":memory:":
                self._conn.execute("PRAGMA journal_mode = WAL")
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    def execute(self, sql: str, params: tuple | dict = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur

    def query(self, sql: str, params: tuple | dict = ()) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def close(self) -> None:
        self._conn.close()


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def loads(value: str | None, default: Any = None) -> Any:
    if value is None:
        return default
    return json.loads(value)
