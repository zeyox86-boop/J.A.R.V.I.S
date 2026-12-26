"""
Multi-provider tests. Local services are real HTTP servers (see test_provider.py),
key sources are real environment variables; no network call leaves the machine.
"""
import threading
from http.server import ThreadingHTTPServer

import pytest

from ai.providers.base import ChatMessage
from ai.providers.registry import PROVIDERS, find_spec, env_vars_for
from ai.router import ProviderManager, ProviderStatus, RoutedProvider
from tests.audio_test_helpers import sine_pcm
from config.settings import SettingsManager
from core.exceptions import ProviderError
from security.secrets import SecretStore
from tests.test_provider import VALID_KEY, _Handler
from voice.speech import audio_levels


@pytest.fixture(scope="module")
def server_url():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/v1"
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def manager(tmp_path, monkeypatch):
    for spec in PROVIDERS:
        for var in spec.key_env:
            monkeypatch.delenv(var, raising=False)
    settings = SettingsManager(tmp_path / "s.json")
    settings.update(auto_detect_local=False)
    return ProviderManager(settings, SecretStore())


# ---------------------------------------------------------------- registry
def test_registry_is_complete_and_valid():
    ids = [p.id for p in PROVIDERS]
    assert len(ids) == len(set(ids)) >= 12
    for spec in PROVIDERS:
        assert spec.label and spec.base_url.startswith(("https://", "http://"))
    assert find_spec("groq").base_url == "https://api.groq.com/openai/v1"
    assert find_spec("google").base_url == "https://generativelanguage.googleapis.com/v1beta/openai/"
    assert find_spec("nope") is None


def test_freellmapi_still_present_with_key_option():
    spec = find_spec("freellmapi")
    assert spec is not None and spec.requires_key
    assert "JARVIS_FREELLMAPI_KEY" in env_vars_for("freellmapi")


# ---------------------------------------------------------------- key sources
def test_env_key_detected_and_reported(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_testvalue123456")
    store = SecretStore()
    assert store.get_secret("groq") == "gsk_testvalue123456"
    assert "GROQ_API_KEY" in store.key_source("groq")


def test_missing_key_is_not_configured(manager):
    manager.refresh_configuration()
    assert manager.status["groq"].configured is False
    assert manager.status["groq"].describe()[1] == "off"


def test_keyless_local_provider_needs_detection(manager):
    manager.refresh_configuration()
    assert manager.status["ollama"].configured is False  # nothing detected yet


# ---------------------------------------------------------------- detection
def test_probe_real_server(server_url):
    assert ProviderManager.probe(server_url)
    assert not ProviderManager.probe("http://127.0.0.1:9/v1")


def test_detection_updates_freellmapi_url(manager, server_url, monkeypatch):
    import ai.router as router
    monkeypatch.setattr(router, "LOCAL_FREELLMAPI_CANDIDATES", (server_url,))
    manager.settings.update(api_base_url="http://127.0.0.1:9/v1")
    found = manager.detect_local()
    assert found["freellmapi"] is True
    assert manager.settings.settings.api_base_url == server_url
    assert manager.status["freellmapi"].local_up is True


def test_detection_reports_absence(manager, monkeypatch):
    import ai.router as router
    monkeypatch.setattr(router, "LOCAL_FREELLMAPI_CANDIDATES", ())
    manager.settings.update(api_base_url="http://127.0.0.1:9/v1")
    assert manager.detect_local()["freellmapi"] is False


# ---------------------------------------------------------------- routing
def test_fallback_from_unconfigured_provider(manager, server_url, monkeypatch):
    monkeypatch.setenv("JARVIS_FREELLMAPI_KEY", VALID_KEY)
    manager.settings.update(api_base_url=server_url, active_provider="groq",
                            provider_fallback=True)
    manager.refresh_configuration()
    provider = RoutedProvider(manager)
    result = provider.chat([ChatMessage("user", "salut")])
    assert result.text == "Bien reçu, Monsieur."
    assert manager.status["freellmapi"].reachable is True
    assert manager.status["groq"].reachable is False


def test_no_fallback_reports_active_error(manager, server_url, monkeypatch):
    monkeypatch.setenv("JARVIS_FREELLMAPI_KEY", VALID_KEY)
    manager.settings.update(api_base_url=server_url, active_provider="groq",
                            provider_fallback=False)
    manager.refresh_configuration()
    with pytest.raises(ProviderError) as info:
        manager.chat([ChatMessage("user", "x")])
    assert "Groq" in str(info.value)


def test_auto_order_uses_usable_providers_only(manager, server_url, monkeypatch):
    monkeypatch.setenv("JARVIS_FREELLMAPI_KEY", VALID_KEY)
    manager.settings.update(api_base_url=server_url)
    manager.refresh_configuration()
    assert manager.order() == ["freellmapi"]


def test_no_provider_gives_clear_message(manager):
    manager.refresh_configuration()
    with pytest.raises(ProviderError) as info:
        manager.chat([ChatMessage("user", "x")])
    assert "Aucun fournisseur" in str(info.value)


def test_test_connection_without_key_does_not_touch_network(manager):
    report = manager.test("mistral")
    assert report.ok is False and "absente" in report.message


def test_status_describe_tones():
    st = ProviderStatus("x", "X", requires_key=True)
    assert st.describe()[1] == "off"
    st.configured = True
    assert st.describe()[1] == "warn"
    st.reachable, st.latency_ms = True, 42
    assert st.describe() == ("Connecté · 42 ms", "ok")


# ---------------------------------------------------------------- audio levels
def test_audio_levels_from_real_samples():
    raw = sine_pcm(amplitude=12000, samples=8000)
    levels = audio_levels(raw, sample_width=2, bars=20)
    assert len(levels) == 20
    assert max(levels) == pytest.approx(1.0)
    assert all(0.0 <= v <= 1.0 for v in levels)


def test_audio_levels_silence_and_empty():
    assert audio_levels(b"", 2, 10) == []
    assert audio_levels(b"\x00\x00" * 100, 2, 4) == [0.0, 0.0, 0.0, 0.0]
