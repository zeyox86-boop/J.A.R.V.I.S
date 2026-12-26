"""
J.A.R.V.I.S. AI - Settings manager
==================================

Settings are persisted as JSON in the user config directory. The API key is
NEVER stored in this file; it lives in the secure credential store
(see security/secrets.py).
"""
from __future__ import annotations

import copy
import json
import threading
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

from config import paths
from core.exceptions import ConfigError
from core.logger import get_logger

log = get_logger("config")

DEFAULT_BASE_URL = "http://localhost:3001/v1"
DEFAULT_MODEL = "auto"


@dataclass
class AppSettings:
    language: str = "fr-FR"
    theme: str = "stark_blue"
    api_base_url: str = DEFAULT_BASE_URL
    api_model: str = DEFAULT_MODEL
    api_timeout_s: int = 60
    api_max_retries: int = 2
    api_temperature: float = 0.7
    api_max_tokens: int = 1024
    api_stream: bool = True
    system_prompt_file: str = "system_prompt.txt"
    voice_enabled: bool = True             # JARVIS speaks its answers (pyttsx3)
    voice_tts_rate: int = 175
    voice_tts_volume: float = 1.0
    voice_name: str = ""                       # "" = automatic French voice; or part of a voice name
    voice_stt_timeout_s: int = 6
    voice_wake_word: str = "jarvis"
    memory_context_messages: int = 12
    memory_enabled: bool = True
    confirm_sensitive_actions: bool = True
    start_maximized: bool = False
    reactor_animation: bool = True
    log_level: str = "INFO"
    # Multi-provider routing
    active_provider: str = "auto"              # "auto" or a provider id from the registry
    provider_fallback: bool = True             # try other usable providers on failure
    provider_models: dict = field(default_factory=dict)      # id -> model (empty = first listed)
    provider_base_urls: dict = field(default_factory=dict)   # id -> custom base URL
    auto_detect_local: bool = True             # probe FreeLLMAPI / Ollama at startup
    continuous_listening: bool = False         # HUD: listen again after each answer
    muted: bool = False                        # HUD: no speech output
    wake_word_enabled: bool = True             # say "Jarvis" to open the bubble and talk
    pc_control_consented: bool = False         # user accepted the PC-control consent once
    pc_control_enabled: bool = False           # PC-control mode was on when JARVIS last closed
    extra: dict = field(default_factory=dict)


class SettingsManager:
    """Thread-safe load/save of AppSettings with validation."""

    _lock = threading.Lock()

    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else paths.get_settings_path()
        self.settings = AppSettings()
        self.load()

    # ------------------------------------------------------------------
    def load(self) -> AppSettings:
        with self._lock:
            defaults = AppSettings()
            if not self.path.exists():
                self.settings = defaults
                self._write(defaults)
                return self.settings
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                log.error("Invalid settings file, resetting to defaults: %s", exc)
                self.settings = defaults
                self._write(defaults)
                return self.settings
            merged = asdict(defaults)
            for key, value in raw.items():
                if key in merged:
                    merged[key] = value
            self.settings = self._validate(AppSettings(**merged))
            return self.settings

    def save(self) -> None:
        with self._lock:
            self.settings = self._validate(self.settings)
            self._write(self.settings)

    def update(self, **changes: Any) -> AppSettings:
        with self._lock:
            data = asdict(self.settings)
            for key, value in changes.items():
                if key not in data:
                    raise ConfigError(f"Unknown setting: {key}")
                data[key] = value
            self.settings = self._validate(AppSettings(**data))
            self._write(self.settings)
            return self.settings

    def as_dict(self) -> dict:
        return copy.deepcopy(asdict(self.settings))

    # ------------------------------------------------------------------
    def _write(self, s: AppSettings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(s), indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    @staticmethod
    def _validate(s: AppSettings) -> AppSettings:
        if s.language not in ("fr-FR", "en-US"):
            s.language = "fr-FR"
        s.api_base_url = (s.api_base_url or DEFAULT_BASE_URL).strip().rstrip("/")
        if not s.api_base_url.startswith(("http://", "https://")):
            raise ConfigError("api_base_url must start with http:// or https://")
        s.api_model = (s.api_model or DEFAULT_MODEL).strip()
        s.api_timeout_s = max(5, min(int(s.api_timeout_s), 600))
        s.api_max_retries = max(0, min(int(s.api_max_retries), 5))
        s.api_temperature = max(0.0, min(float(s.api_temperature), 2.0))
        s.api_max_tokens = max(1, min(int(s.api_max_tokens), 32768))
        s.voice_tts_rate = max(50, min(int(s.voice_tts_rate), 400))
        s.voice_tts_volume = max(0.0, min(float(s.voice_tts_volume), 1.0))
        s.voice_stt_timeout_s = max(1, min(int(s.voice_stt_timeout_s), 30))
        s.memory_context_messages = max(0, min(int(s.memory_context_messages), 100))
        if s.log_level not in ("DEBUG", "INFO", "WARNING", "ERROR"):
            s.log_level = "INFO"
        return s


_manager: SettingsManager | None = None


def get_settings() -> SettingsManager:
    global _manager
    if _manager is None:
        _manager = SettingsManager()
    return _manager
