"""
J.A.R.V.I.S. AI - SQLite persistent memory
==========================================

Tables:
  conversations : one row per chat session
  messages      : every user/assistant message (with timestamps and routing info)
  facts         : long-term key/value memory explicitly saved by the user
  action_log    : audit trail of executed Windows actions

Every connection is opened per thread (sqlite3 objects are not shared across
threads). WAL mode is enabled for resilience.
"""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

from config import paths
from core.exceptions import MemoryError as JarvisMemoryError
from core.logger import get_logger

log = get_logger("memory")

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_info (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS conversations (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    title      TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role            TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content         TEXT NOT NULL,
    routed_via      TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, id);
CREATE TABLE IF NOT EXISTS facts (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS action_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    action     TEXT NOT NULL,
    params     TEXT NOT NULL DEFAULT '',
    success    INTEGER NOT NULL,
    result     TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class MemoryStore:
    def __init__(self, db_path: Path | None = None):
        self.db_path = Path(db_path) if db_path else paths.get_memory_db_path()
        self._local = threading.local()
        self._init_schema()

    # ------------------------------------------------------------------
    def _conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(self.db_path, timeout=10, check_same_thread=True)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA journal_mode = WAL")
            self._local.conn = conn
        return conn

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        conn = self._conn()
        try:
            yield conn
            conn.commit()
        except sqlite3.Error as exc:
            conn.rollback()
            raise JarvisMemoryError(f"Erreur base de données : {exc}") from exc

    def _init_schema(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._tx() as c:
            c.executescript(SCHEMA)
            c.execute("INSERT OR IGNORE INTO schema_info(key, value) VALUES ('version', ?)",
                      (str(SCHEMA_VERSION),))
        log.info("Memory database ready at %s", self.db_path)

    def close(self) -> None:
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            conn.close()
            self._local.conn = None

    # ------------------------------------------------------------------
    # Conversations & messages
    # ------------------------------------------------------------------
    def create_conversation(self, title: str = "Nouvelle conversation") -> int:
        now = _now()
        with self._tx() as c:
            cur = c.execute(
                "INSERT INTO conversations(title, created_at, updated_at) VALUES (?, ?, ?)",
                (title[:120], now, now))
            return int(cur.lastrowid)

    def list_conversations(self, limit: int = 100) -> list[dict]:
        with self._tx() as c:
            rows = c.execute(
                "SELECT id, title, created_at, updated_at FROM conversations "
                "ORDER BY updated_at DESC, id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]

    def rename_conversation(self, conv_id: int, title: str) -> None:
        with self._tx() as c:
            c.execute("UPDATE conversations SET title = ? WHERE id = ?", (title[:120], conv_id))

    def delete_conversation(self, conv_id: int) -> None:
        with self._tx() as c:
            c.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))

    def add_message(self, conv_id: int, role: str, content: str, routed_via: str = "") -> int:
        if role not in ("user", "assistant", "system"):
            raise JarvisMemoryError(f"Rôle invalide : {role}")
        now = _now()
        with self._tx() as c:
            cur = c.execute(
                "INSERT INTO messages(conversation_id, role, content, routed_via, created_at) "
                "VALUES (?, ?, ?, ?, ?)", (conv_id, role, content, routed_via, now))
            c.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conv_id))
            return int(cur.lastrowid)

    def get_messages(self, conv_id: int, limit: int | None = None) -> list[dict]:
        with self._tx() as c:
            if limit:
                rows = c.execute(
                    "SELECT * FROM (SELECT * FROM messages WHERE conversation_id = ? "
                    "ORDER BY id DESC LIMIT ?) ORDER BY id ASC", (conv_id, limit)).fetchall()
            else:
                rows = c.execute(
                    "SELECT * FROM messages WHERE conversation_id = ? ORDER BY id ASC",
                    (conv_id,)).fetchall()
            return [dict(r) for r in rows]

    def search_messages(self, text: str, limit: int = 50) -> list[dict]:
        with self._tx() as c:
            rows = c.execute(
                "SELECT m.id, m.conversation_id, m.role, m.content, m.created_at "
                "FROM messages m WHERE m.content LIKE ? ORDER BY m.id DESC LIMIT ?",
                (f"%{text}%", limit)).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Long-term facts
    # ------------------------------------------------------------------
    def remember(self, key: str, value: str) -> None:
        key = key.strip()[:120]
        if not key:
            raise JarvisMemoryError("La clé de mémoire ne peut pas être vide.")
        now = _now()
        with self._tx() as c:
            c.execute(
                "INSERT INTO facts(key, value, created_at, updated_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                (key, value, now, now))

    def recall(self, key: str) -> str | None:
        with self._tx() as c:
            row = c.execute("SELECT value FROM facts WHERE key = ?", (key,)).fetchone()
            return row["value"] if row else None

    def forget(self, key: str) -> bool:
        with self._tx() as c:
            cur = c.execute("DELETE FROM facts WHERE key = ?", (key,))
            return cur.rowcount > 0

    def list_facts(self) -> list[dict]:
        with self._tx() as c:
            return [dict(r) for r in c.execute(
                "SELECT key, value, updated_at FROM facts ORDER BY key").fetchall()]

    # ------------------------------------------------------------------
    # Action audit log
    # ------------------------------------------------------------------
    def log_action(self, action: str, params: str, success: bool, result: str) -> None:
        with self._tx() as c:
            c.execute(
                "INSERT INTO action_log(action, params, success, result, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (action, params[:1000], 1 if success else 0, result[:1000], _now()))

    def recent_actions(self, limit: int = 50) -> list[dict]:
        with self._tx() as c:
            return [dict(r) for r in c.execute(
                "SELECT * FROM action_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]

    def stats(self) -> dict:
        with self._tx() as c:
            def count(table: str) -> int:
                return int(c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            return {
                "conversations": count("conversations"),
                "messages": count("messages"),
                "facts": count("facts"),
                "actions": count("action_log"),
                "db_size_bytes": self.db_path.stat().st_size if self.db_path.exists() else 0,
            }


_store: MemoryStore | None = None
_store_lock = threading.Lock()


def get_memory() -> MemoryStore:
    global _store
    with _store_lock:
        if _store is None:
            _store = MemoryStore()
        return _store
