"""
Mémoire de l'agent (SQLite, data/agent_memory.db).

Chaque instruction, chaque action exécutée et son résultat sont enregistrés.
Les derniers résumés servent de contexte aux nouvelles demandes.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from .config import DATA_DIR


class AgentMemory:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (DATA_DIR / "agent_memory.db")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at REAL NOT NULL,
                instruction TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'en cours',
                summary TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS steps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
                idx INTEGER NOT NULL,
                kind TEXT NOT NULL,
                args_json TEXT NOT NULL,
                status TEXT NOT NULL,
                detail TEXT NOT NULL,
                created_at REAL NOT NULL
            );
        """)
        self._conn.commit()

    def start_run(self, instruction: str) -> int:
        with self._lock:
            cur = self._conn.execute("INSERT INTO runs (created_at, instruction) VALUES (?, ?)",
                                     (time.time(), instruction))
            self._conn.commit()
            return int(cur.lastrowid)

    def log_step(self, run_id: int, idx: int, kind: str, args: dict[str, Any],
                 status: str, detail: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO steps (run_id, idx, kind, args_json, status, detail, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (run_id, idx, kind, json.dumps(args, ensure_ascii=False), status, detail[:1000],
                 time.time()))
            self._conn.commit()

    def finish_run(self, run_id: int, status: str, summary: str) -> None:
        with self._lock:
            self._conn.execute("UPDATE runs SET status = ?, summary = ? WHERE id = ?",
                               (status, summary[:2000], run_id))
            self._conn.commit()

    def recent_context(self, limit: int = 6) -> list[str]:
        """Dernières instructions terminées avec leur résumé, du plus ancien au plus récent."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT instruction, status, summary FROM runs WHERE status != 'en cours' "
                "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [f"Instruction « {ins} » — {status} — {summary}" for ins, status, summary in reversed(rows)]

    def run_steps(self, run_id: int) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT idx, kind, args_json, status, detail FROM steps WHERE run_id = ? ORDER BY idx",
                (run_id,)).fetchall()
        return [{"idx": i, "kind": k, "args": json.loads(a), "status": s, "detail": d}
                for i, k, a, s, d in rows]

    def close(self) -> None:
        with self._lock:
            self._conn.close()
