"""
Paramètres du contrôle du PC (module pc_control de JARVIS AI V5).

Les valeurs par défaut sont ici ; l'utilisateur peut les surcharger dans
``pc_control_settings.json`` dans les données utilisateur de JARVIS (créé automatiquement).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from config import paths as _paths  # V5 user-data locations (AppData on Windows)

DATA_DIR = _paths.get_data_dir()
LOG_DIR = _paths.get_logs_dir()
SETTINGS_FILE = _paths.get_data_dir() / "pc_control_settings.json"
PROMPT_FILE = Path(__file__).resolve().parent / "prompts" / "system_prompt_fr.txt"


def _default_roots() -> list[str]:
    home = Path.home()
    return [str(home / "Documents"), str(home / "Downloads"), str(home / "Desktop")]


@dataclass
class AgentSettings:
    ollama_url: str = "http://127.0.0.1:11434"
    model: str = "qwen2.5:7b"              # modèle texte, téléchargé par install.bat
    vision_model: str = ""                 # ex. "llava:7b" pour vérifier l'écran ; vide = désactivé
    max_steps: int = 25                    # nombre maximal d'actions par instruction
    max_retries: int = 2                   # nouvelles tentatives pour une action en échec
    step_pause_s: float = 0.6              # pause entre deux actions (laisse l'écran se mettre à jour)
    action_timeout_s: float = 8.0          # délai maximal pour vérifier qu'une fenêtre apparaît
    allowed_file_roots: list[str] = field(default_factory=_default_roots)
    allowed_web_domains: list[str] = field(default_factory=lambda: [
        "google.com", "wikipedia.org", "discord.com", "web.whatsapp.com",
    ])
    emergency_hotkey: str = "<ctrl>+<alt>+x"
    language: str = "fr-FR"
    stt_engine: str = "google"             # "google" (SpeechRecognition) ou "whisper" (faster-whisper)
    whisper_model: str = "small"
    tts_enabled: bool = True


def load_settings() -> AgentSettings:
    settings = AgentSettings()
    if SETTINGS_FILE.exists():
        try:
            raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        known = {f.name for f in fields(AgentSettings)}
        for key, value in raw.items():
            if key in known:
                setattr(settings, key, value)
    _clamp(settings)
    return settings


def save_settings(settings: AgentSettings) -> None:
    _clamp(settings)
    SETTINGS_FILE.write_text(json.dumps(asdict(settings), indent=2, ensure_ascii=False),
                             encoding="utf-8")


def _clamp(s: AgentSettings) -> None:
    s.max_steps = max(1, min(int(s.max_steps), 60))
    s.max_retries = max(0, min(int(s.max_retries), 5))
    s.step_pause_s = max(0.0, min(float(s.step_pause_s), 5.0))
    s.action_timeout_s = max(1.0, min(float(s.action_timeout_s), 30.0))
    s.allowed_file_roots = [str(Path(p).expanduser()) for p in s.allowed_file_roots if str(p).strip()]
