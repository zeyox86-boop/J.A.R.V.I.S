"""
J.A.R.V.I.S. AI - Professional logging
======================================

* Writes to %LOCALAPPDATA%/JARVIS_AI/logs (or ~/.jarvis_ai/logs).
* Rotating file handler (size based) plus a console handler.
* NEVER logs secrets: API keys, passwords, tokens are redacted on the fly.
* Provides a sanitise() helper used everywhere secrets might be printed.
"""
from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler

from config import paths

# Matches common secret patterns: bearer tokens, api keys, freellmapi-... etc.
_SECRET_RE = re.compile(
    r"(?i)(Bearer\s+[A-Za-z0-9\-_.]{8,}|"
    r"freellmapi-[A-Za-z0-9]+|"
    r"sk-[A-Za-z0-9]{8,}|"
    r"AIza[0-9A-Za-z\-_]{20,}|"
    r"api[_-]?key['\"]?\s*[:=]\s*['\"]?[A-Za-z0-9\-_.]{8,})"
)

_REDACT = "***REDACTED***"


def sanitise(value: str | None) -> str:
    """Return *value* with any embedded secret replaced by a redaction marker."""
    if not value:
        return value or ""
    return _SECRET_RE.sub(_REDACT, str(value))


def redact_kwargs(kwargs: dict) -> dict:
    """Redact values for keys that are obviously secrets."""
    secret_keys = ("api_key", "key", "token", "password", "secret", "authorization")
    out = {}
    for k, v in kwargs.items():
        if isinstance(v, str) and any(s in k.lower() for s in secret_keys):
            out[k] = "***REDACTED***"
        else:
            out[k] = v
    return out


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = sanitise(record.msg)
        if record.args:
            # Only redact string args to avoid breaking %-formatting of numbers
            record.args = tuple(
                sanitise(a) if isinstance(a, str) else a for a in record.args
            )
        return True


def _build_logger() -> logging.Logger:
    log_dir = paths.get_logs_dir()
    log_file = log_dir / "jarvis.log"

    logger = logging.getLogger("JARVIS")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()
    logger.propagate = False

    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    try:
        file_handler = RotatingFileHandler(
            log_file, maxBytes=2_000_000, backupCount=5, encoding="utf-8"
        )
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(fmt)
        file_handler.addFilter(RedactingFilter())
        logger.addHandler(file_handler)
    except Exception as exc:  # pragma: no cover - defensive
        print(f"[JARVIS logger] could not attach file handler: {exc}")

    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    console.setFormatter(fmt)
    console.addFilter(RedactingFilter())
    logger.addHandler(console)

    return logger


# Module level singleton used across the application.
log = _build_logger()


def get_logger(name: str = "JARVIS") -> logging.Logger:
    if name == "JARVIS":
        return log
    child = log.getChild(name)
    return child


__all__ = ["log", "get_logger", "sanitise", "redact_kwargs"]
