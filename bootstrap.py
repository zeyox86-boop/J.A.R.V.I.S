"""
J.A.R.V.I.S. AI - Service wiring
================================

Builds every backend service once, in dependency order, and returns them in
a single container. Nothing here touches the Qt GUI.
"""
from __future__ import annotations

from dataclasses import dataclass

from actions.registry import ActionManager
from ai.assistant import check_prompt_file, load_system_prompt
from config import paths
from config.settings import SettingsManager, get_settings
from core.logger import get_logger
from memory.database import MemoryStore
from security.secrets import SecretStore, get_secret_store

log = get_logger("bootstrap")


@dataclass
class Services:
    settings: SettingsManager
    secrets: SecretStore
    memory: MemoryStore
    actions: ActionManager
    system_prompt: str


def build_services() -> Services:
    paths.ensure_dirs()
    settings = get_settings()
    check_prompt_file(settings.settings.system_prompt_file)
    system_prompt = load_system_prompt(settings.settings.system_prompt_file)
    secrets = get_secret_store()
    memory = MemoryStore()
    actions = ActionManager(memory=memory)
    log.info("Services ready (secret backend: %s)", secrets.backend)
    return Services(settings, secrets, memory, actions, system_prompt)
