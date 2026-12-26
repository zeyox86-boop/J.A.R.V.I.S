import json

import pytest

from config.settings import AppSettings, SettingsManager, DEFAULT_BASE_URL
from core.exceptions import ConfigError


def test_defaults_created_on_first_load(tmp_path):
    path = tmp_path / "settings.json"
    mgr = SettingsManager(path)
    assert path.exists()
    assert mgr.settings.api_base_url == DEFAULT_BASE_URL
    assert mgr.settings.language == "fr-FR"


def test_update_roundtrip(tmp_path):
    path = tmp_path / "settings.json"
    mgr = SettingsManager(path)
    mgr.update(api_base_url="http://127.0.0.1:31415/v1/", api_model="auto", api_timeout_s=30)
    reloaded = SettingsManager(path)
    assert reloaded.settings.api_base_url == "http://127.0.0.1:31415/v1"  # trailing slash stripped
    assert reloaded.settings.api_timeout_s == 30


def test_invalid_url_rejected(tmp_path):
    mgr = SettingsManager(tmp_path / "s.json")
    with pytest.raises(ConfigError):
        mgr.update(api_base_url="ftp://bad")


def test_values_are_clamped(tmp_path):
    mgr = SettingsManager(tmp_path / "s.json")
    mgr.update(api_temperature=9.0, api_timeout_s=99999, voice_tts_volume=5)
    assert mgr.settings.api_temperature == 2.0
    assert mgr.settings.api_timeout_s == 600
    assert mgr.settings.voice_tts_volume == 1.0


def test_corrupt_file_resets_to_defaults(tmp_path):
    path = tmp_path / "s.json"
    path.write_text("{not json", encoding="utf-8")
    mgr = SettingsManager(path)
    assert mgr.settings == AppSettings()
    assert json.loads(path.read_text(encoding="utf-8"))["language"] == "fr-FR"


def test_api_key_never_persisted(tmp_path):
    path = tmp_path / "s.json"
    SettingsManager(path).update(api_model="auto")
    assert "freellmapi-" not in path.read_text(encoding="utf-8")
