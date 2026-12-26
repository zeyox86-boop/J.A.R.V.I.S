"""End-to-end: Assistant -> FreeLLMAPI provider (real local HTTP) -> SQLite memory."""
import threading
from http.server import ThreadingHTTPServer

import pytest

from ai.assistant import Assistant, FALLBACK_PROMPT, load_system_prompt
from ai.providers.freellmapi import FreeLLMAPIProvider
from core.exceptions import ProviderAuthError
from tests.test_provider import VALID_KEY, _Handler


@pytest.fixture(scope="module")
def base_url():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/v1"
    srv.shutdown()
    srv.server_close()


def test_ask_persists_both_turns_with_routing(base_url, tmp_db):
    provider = FreeLLMAPIProvider(base_url, VALID_KEY, timeout_s=5, max_retries=0)
    bot = Assistant(provider, tmp_db, "Tu es J.A.R.V.I.S.")
    result = bot.ask("Bonjour")
    assert result.text == "Bien reçu, Monsieur."
    msgs = tmp_db.get_messages(bot.conversation_id)
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert msgs[1]["routed_via"] == "google/gemini-2.5-flash"


def test_stream_persists_full_answer(base_url, tmp_db):
    provider = FreeLLMAPIProvider(base_url, VALID_KEY, timeout_s=5, max_retries=0)
    bot = Assistant(provider, tmp_db, "prompt")
    text = "".join(bot.ask_stream("Salut"))
    assert text == "Bonjour, Monsieur."
    last = tmp_db.get_messages(bot.conversation_id)[-1]
    assert last["content"] == "Bonjour, Monsieur."


def test_auth_error_not_persisted(base_url, tmp_db):
    provider = FreeLLMAPIProvider(base_url, "freellmapi-badkey0000", timeout_s=5, max_retries=0)
    bot = Assistant(provider, tmp_db, "prompt")
    with pytest.raises(ProviderAuthError):
        bot.ask("test")
    assert tmp_db.get_messages(bot.conversation_id) == []


def test_system_prompt_loaded_from_file():
    text = load_system_prompt("system_prompt.txt")
    assert "J.A.R.V.I.S." in text and text != FALLBACK_PROMPT
