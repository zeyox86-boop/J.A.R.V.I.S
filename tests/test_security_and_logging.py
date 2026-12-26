from core.logger import sanitise, redact_kwargs
from core.exceptions import SecurityError
from security.secrets import SecretStore


def test_sanitise_redacts_bearer_and_keys():
    text = "Authorization: Bearer abcdefghijklmnop and freellmapi-ZZZZ1111"
    out = sanitise(text)
    assert "abcdefghijklmnop" not in out
    assert "freellmapi-ZZZZ1111" not in out
    assert "REDACTED" in out


def test_redact_kwargs_hides_secret_keys():
    out = redact_kwargs({"api_key": "x" * 20, "model": "auto"})
    assert out["api_key"] == "***REDACTED***"
    assert out["model"] == "auto"


def test_mask_never_shows_full_key():
    masked = SecretStore.mask("freellmapi-1234567890abcdef")
    assert "1234567890" not in masked
    assert masked.startswith("free") and masked.endswith("cdef")


def test_env_var_is_used_as_read_only_source(monkeypatch):
    monkeypatch.setenv("JARVIS_FREELLMAPI_KEY", "freellmapi-envkey123")
    assert SecretStore().get_secret() == "freellmapi-envkey123"


def test_store_refused_without_secure_backend(monkeypatch):
    import security.secrets as sec
    monkeypatch.setattr(sec, "IS_WINDOWS", False)
    store = SecretStore()
    store.backend = "none"
    import pytest
    with pytest.raises(SecurityError):
        store.store_secret("freellmapi-abc12345")


def test_empty_secret_rejected():
    import pytest
    with pytest.raises(SecurityError):
        SecretStore().store_secret("   ")
