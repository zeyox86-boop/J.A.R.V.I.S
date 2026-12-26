"""
J.A.R.V.I.S. AI - Multi-provider router
=======================================

* Detects real local services (FreeLLMAPI, Ollama) with HTTP probes.
* Reads API keys from the secure store / environment for every cloud provider.
* Routes each request to the active provider, and falls back to the other usable
  providers when one fails (401, 429, 5xx, timeout) if fallback is enabled.
* Keeps a real status per provider (last test result, latency, error message).
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Iterator

import requests

from ai.providers.base import AIProvider, ChatMessage, ChatResult, ConnectionReport
from ai.providers.freellmapi import FreeLLMAPIProvider
from ai.providers.openai_compat import OpenAICompatibleProvider
from ai.providers.registry import PROVIDERS, ProviderSpec, find_spec
from config.settings import SettingsManager
from core.exceptions import ProviderError
from core.logger import get_logger
from security.secrets import SecretStore

log = get_logger("ai.router")

# Known local FreeLLMAPI endpoints (desktop app first, then self-hosted default).
LOCAL_FREELLMAPI_CANDIDATES: tuple[str, ...] = ("http://127.0.0.1:31415/v1",
                                                "http://localhost:3001/v1")
PROBE_TIMEOUT_S = 1.5
# A running OpenAI-compatible server answers /models with 200, or 401/403 when it
# requires a key. Anything else (or no connection) means "not present".
PRESENT_STATUS_CODES = frozenset({200, 401, 403})
AUTO = "auto"


@dataclass
class ProviderStatus:
    pid: str
    label: str
    requires_key: bool = True
    configured: bool = False
    key_source: str = ""
    local_up: bool | None = None      # None = never probed
    reachable: bool | None = None     # None = never tested
    detail: str = "Non testé"
    latency_ms: int = 0
    models: list[str] = field(default_factory=list)

    def describe(self) -> tuple[str, str]:
        """Return (text, tone) where tone is ok / warn / off."""
        if self.reachable is True:
            return f"Connecté · {self.latency_ms} ms", "ok"
        if self.reachable is False:
            return f"Erreur : {self.detail[:80]}", "off"
        if self.local_up and (self.configured or not self.requires_key):
            return "Détecté localement", "ok"
        if self.local_up:
            return "Serveur détecté · clé requise", "warn"
        if self.configured:
            return "Clé présente · non testé", "warn"
        return "Non configuré", "off"


class ProviderManager:
    def __init__(self, settings: SettingsManager, secrets: SecretStore) -> None:
        self.settings = settings
        self.secrets = secrets
        self._lock = threading.Lock()
        self.status: dict[str, ProviderStatus] = {
            spec.id: ProviderStatus(spec.id, spec.label, requires_key=spec.requires_key)
            for spec in PROVIDERS
        }
        self.last_label = ""
        self.refresh_configuration()

    # ------------------------------------------------------------ configuration
    @staticmethod
    def spec(pid: str) -> ProviderSpec:
        spec = find_spec(pid)
        if spec is None:
            raise ProviderError(f"Fournisseur inconnu : {pid}")
        return spec

    def label(self, pid: str) -> str:
        return self.spec(pid).label

    def base_url(self, pid: str) -> str:
        s = self.settings.settings
        if pid == "freellmapi":
            return s.api_base_url
        return s.provider_base_urls.get(pid) or self.spec(pid).base_url

    def model_for(self, pid: str) -> str:
        s = self.settings.settings
        if pid == "freellmapi":
            return s.api_model or AUTO
        return s.provider_models.get(pid, "")

    def refresh_configuration(self) -> None:
        """Re-read key presence (env / secure store) for every provider."""
        for spec in PROVIDERS:
            st = self.status[spec.id]
            st.requires_key = spec.requires_key
            if spec.requires_key:
                st.key_source = self.secrets.key_source(spec.id)
                st.configured = bool(st.key_source)
            else:
                st.key_source = "local, sans clé" if spec.local else ""
                st.configured = bool(st.local_up)

    def build(self, pid: str) -> OpenAICompatibleProvider:
        spec = self.spec(pid)
        s = self.settings.settings
        key = self.secrets.get_secret(pid) if spec.requires_key else None
        common = dict(model=self.model_for(pid), timeout_s=s.api_timeout_s,
                      max_retries=s.api_max_retries, temperature=s.api_temperature,
                      max_tokens=s.api_max_tokens)
        if pid == "freellmapi":
            return FreeLLMAPIProvider(self.base_url(pid), key, **common)
        return OpenAICompatibleProvider(
            self.base_url(pid), key, name=spec.label, requires_key=spec.requires_key,
            filter_available=spec.filter_available, **common)

    # ---------------------------------------------------------------- detection
    @staticmethod
    def probe(base_url: str) -> bool:
        """True when an OpenAI-compatible server answers at base_url (no key sent)."""
        try:
            resp = requests.get(f"{base_url.rstrip('/')}/models", timeout=PROBE_TIMEOUT_S)
        except requests.RequestException:
            return False
        return resp.status_code in PRESENT_STATUS_CODES

    def detect_local(self) -> dict[str, bool]:
        """Probe FreeLLMAPI and Ollama. Updates api_base_url when a FreeLLMAPI server is found."""
        with self._lock:
            results: dict[str, bool] = {}
            current = self.settings.settings.api_base_url
            candidates: list[str] = []
            for url in (current, *LOCAL_FREELLMAPI_CANDIDATES):
                if url and url not in candidates:
                    candidates.append(url)
            found = next((url for url in candidates if self.probe(url)), None)
            results["freellmapi"] = found is not None
            self.status["freellmapi"].local_up = found is not None
            if found and found != current:
                self.settings.update(api_base_url=found)
                log.info("FreeLLMAPI detected at %s; settings updated.", found)

            ollama_url = self.base_url("ollama")
            ollama_up = self.probe(ollama_url)
            results["ollama"] = ollama_up
            self.status["ollama"].local_up = ollama_up
            self.refresh_configuration()
            return results

    # ------------------------------------------------------------------ testing
    def test(self, pid: str) -> ConnectionReport:
        st = self.status[pid]
        provider = self.build(pid)
        report = provider.test_connection()
        st.reachable = report.ok
        st.detail = report.message
        st.latency_ms = report.latency_ms
        if report.ok:
            try:
                st.models = provider.list_models()
            except ProviderError:
                st.models = []
        return report

    # ------------------------------------------------------------------ routing
    def usable(self, pid: str) -> bool:
        st = self.status[pid]
        if self.spec(pid).requires_key:
            return st.configured
        return bool(st.local_up)

    def order(self) -> list[str]:
        s = self.settings.settings
        ids = [spec.id for spec in PROVIDERS]
        active = s.active_provider
        if active and active != AUTO and active in self.status:
            rest = [p for p in ids if p != active and self.usable(p)] if s.provider_fallback else []
            return [active] + rest
        return [p for p in ids if self.usable(p)]

    def current_id(self) -> str:
        order = self.order()
        if order:
            return order[0]
        active = self.settings.settings.active_provider
        return active if active in self.status else "freellmapi"

    def _mark(self, pid: str, ok: bool, detail: str) -> None:
        st = self.status[pid]
        st.reachable = ok
        st.detail = detail

    def chat(self, messages: list[ChatMessage]) -> tuple[ChatResult, str]:
        order = self.order()
        if not order:
            raise ProviderError("Aucun fournisseur d'IA n'est configuré. Ajoutez une clé API "
                                "dans Paramètres ou démarrez FreeLLMAPI / Ollama.")
        errors: list[str] = []
        for pid in order:
            try:
                result = self.build(pid).chat(messages)
            except ProviderError as exc:
                self._mark(pid, False, str(exc))
                errors.append(f"{self.label(pid)} : {exc}")
                log.warning("Provider %s failed: %s", pid, exc)
                continue
            self._mark(pid, True, "Dernière requête réussie")
            self.last_label = result.routed_via or self.label(pid)
            return result, pid
        raise ProviderError("Tous les fournisseurs ont échoué — " + " | ".join(errors))

    def stream(self, messages: list[ChatMessage]) -> Iterator[str]:
        order = self.order()
        if not order:
            raise ProviderError("Aucun fournisseur d'IA n'est configuré. Ajoutez une clé API "
                                "dans Paramètres ou démarrez FreeLLMAPI / Ollama.")
        errors: list[str] = []
        for pid in order:
            provider = self.build(pid)
            started = False
            try:
                for piece in provider.stream_chat(messages):
                    started = True
                    yield piece
            except ProviderError as exc:
                self._mark(pid, False, str(exc))
                if started:
                    # Output already shown to the user: switching provider would mix answers.
                    raise
                errors.append(f"{self.label(pid)} : {exc}")
                continue
            self._mark(pid, True, "Dernière requête réussie")
            self.last_label = provider.last_routed_via or self.label(pid)
            return
        raise ProviderError("Tous les fournisseurs ont échoué — " + " | ".join(errors))


class RoutedProvider(AIProvider):
    """AIProvider facade used by the Assistant: routes through the ProviderManager."""

    name = "Routeur JARVIS"

    def __init__(self, manager: ProviderManager) -> None:
        self.manager = manager
        self.last_routed_via = ""

    def test_connection(self) -> ConnectionReport:
        return self.manager.test(self.manager.current_id())

    def list_models(self) -> list[str]:
        return self.manager.build(self.manager.current_id()).list_models()

    def chat(self, messages: list[ChatMessage]) -> ChatResult:
        result, _pid = self.manager.chat(messages)
        self.last_routed_via = result.routed_via or self.manager.last_label
        return result

    def stream_chat(self, messages: list[ChatMessage]) -> Iterator[str]:
        yield from self.manager.stream(messages)
        self.last_routed_via = self.manager.last_label
