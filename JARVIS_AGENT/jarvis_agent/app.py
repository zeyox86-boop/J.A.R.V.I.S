"""
Assemblage de l'agent : crée les composants et vérifie leur état réel.

Ce module ne fabrique aucun état : chaque indicateur (Ollama, modèle, arrêt d'urgence,
voix, plateforme) reflète une vérification effectuée à l'instant.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Callable

from .brain import Brain, load_prompt
from .config import PROMPT_FILE, AgentSettings, load_settings
from .desktop import Desktop
from .estop import EmergencyStop
from .logger import get_logger
from .memory import AgentMemory
from .ollama_client import OllamaClient, OllamaError
from .planner import Agent
from .voice import availability as voice_availability
from .web import WebSession

log = get_logger("app")


@dataclass
class Status:
    platform_ok: bool
    platform_text: str
    ollama_ok: bool
    ollama_text: str
    model_ok: bool
    model_text: str
    estop_ok: bool
    estop_text: str
    voice: dict[str, tuple[bool, str]] = field(default_factory=dict)

    @property
    def ready(self) -> bool:
        return self.platform_ok and self.ollama_ok and self.model_ok


@dataclass
class Runtime:
    settings: AgentSettings
    agent: Agent
    estop: EmergencyStop
    memory: AgentMemory
    status: Status
    web: WebSession


def check_status(settings: AgentSettings, estop: EmergencyStop) -> Status:
    platform_ok = sys.platform == "win32"
    platform_text = ("Windows : contrôle du bureau disponible" if platform_ok
                     else f"Plateforme {sys.platform} : contrôle du bureau indisponible")
    client = OllamaClient(settings.ollama_url)
    try:
        installed = client.models()
        ollama_ok, ollama_text = True, f"Ollama en ligne ({len(installed)} modèle(s))"
        model_ok = client.has_model(settings.model)
        model_text = (f"Modèle « {settings.model} » installé" if model_ok
                      else f"Modèle « {settings.model} » absent : lancez install.bat")
    except OllamaError as exc:
        ollama_ok, ollama_text = False, str(exc)
        model_ok, model_text = False, "Modèle non vérifiable (Ollama injoignable)"
    estop_ok, estop_text = estop.start_hotkey(settings.emergency_hotkey)
    return Status(platform_ok, platform_text, ollama_ok, ollama_text, model_ok, model_text,
                  estop_ok, estop_text, voice_availability())


def build_runtime(confirm: Callable[[str], bool], ask: Callable[[str], str],
                  notify: Callable[[str], None] = lambda _m: None,
                  settings: AgentSettings | None = None) -> Runtime:
    settings = settings or load_settings()
    estop = EmergencyStop()
    status = check_status(settings, estop)
    memory = AgentMemory()
    brain = Brain(OllamaClient(settings.ollama_url), settings.model, settings.vision_model,
                  load_prompt(PROMPT_FILE))
    desktop = Desktop(estop)
    web = WebSession()
    agent = Agent(settings, brain, desktop, estop, memory, confirm, ask, notify, web=web)
    log.info("Runtime built: ready=%s", status.ready)
    return Runtime(settings, agent, estop, memory, status, web)


def shutdown(runtime: Runtime) -> None:
    runtime.estop.stop_hotkey()
    runtime.web.close()
    runtime.memory.close()
