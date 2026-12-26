"""Journalisation de l'agent : fichier tournant dans logs/, secrets masqués."""
from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler

from .config import LOG_DIR

_SECRET = re.compile(r"(api[_-]?key|token|password|mot de passe|secret)\s*[:=]\s*\S+", re.I)
_CONFIGURED = False


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        record.msg = _SECRET.sub(lambda m: m.group(1) + "=***", msg)
        record.args = ()
        return True


def get_logger(name: str) -> logging.Logger:
    global _CONFIGURED
    root = logging.getLogger("jarvis_agent")
    if not _CONFIGURED:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(LOG_DIR / "agent.log", maxBytes=2_000_000,
                                      backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"))
        handler.addFilter(RedactingFilter())
        root.addHandler(handler)
        root.setLevel(logging.INFO)
        _CONFIGURED = True
    return root.getChild(name)
