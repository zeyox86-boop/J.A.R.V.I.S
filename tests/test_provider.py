"""
FreeLLMAPI protocol tests against a REAL local HTTP server that implements the
documented OpenAI-compatible endpoints. No mocking of the HTTP layer.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from ai.providers.base import ChatMessage
from ai.providers.freellmapi import FreeLLMAPIProvider
from core.exceptions import ProviderAuthError, ProviderError, ProviderRateLimitError

VALID_KEY = "freellmapi-testkey123456"


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # silence test output
        pass

    def _auth_ok(self):
        return self.headers.get("Authorization") == f"Bearer {VALID_KEY}"

    def do_GET(self):
        if not self._auth_ok():
            self._send(401, {"error": {"message": "invalid key"}})
            return
        if self.path.startswith("/v1/models"):
            self._send(200, {"object": "list", "data": [{"id": "auto"}, {"id": "gemini-2.5-flash"}]})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        if not self._auth_ok():
            self._send(401, {"error": {"message": "invalid key"}})
            return
        if body.get("model") == "quota":
            self._send(429, {"error": {"type": "quota_exceeded"}}, headers={"Retry-After": "42"})
            return
        if body.get("model") == "boom":
            self._send(500, {"error": "upstream"})
            return
        if body.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("X-Routed-Via", "test-provider/fake-model")
            self.end_headers()
            for piece in ["Bonjour", ", ", "Monsieur."]:
                chunk = {"choices": [{"delta": {"content": piece}}]}
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
            return
        self._send(200, {
            "model": "gemini-2.5-flash",
            "choices": [{"message": {"role": "assistant", "content": "Bien reçu, Monsieur."},
                         "finish_reason": "stop"}],
            "usage": {"total_tokens": 12},
        }, headers={"X-Routed-Via": "google/gemini-2.5-flash"})

    def _send(self, code, payload, headers=None):
        data = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture(scope="module")
def server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/v1"
    srv.shutdown()
    srv.server_close()


def make(base, key=VALID_KEY, model="auto", retries=0):
    return FreeLLMAPIProvider(base, key, model=model, timeout_s=5, max_retries=retries)


def test_connection_ok(server):
    report = make(server).test_connection()
    assert report.ok
    assert report.models_count == 2
    assert report.status_code == 200


def test_wrong_key_reports_401(server):
    report = make(server, key="freellmapi-wrongkey999").test_connection()
    assert not report.ok and report.status_code == 401


def test_missing_key_raises_before_network(server):
    with pytest.raises(ProviderAuthError):
        make(server, key="").list_models()


def test_chat_returns_text_and_routing(server):
    p = make(server)
    result = p.chat([ChatMessage("user", "salut")])
    assert result.text == "Bien reçu, Monsieur."
    assert result.routed_via == "google/gemini-2.5-flash"
    assert result.usage["total_tokens"] == 12


def test_streaming_sse(server):
    p = make(server)
    pieces = list(p.stream_chat([ChatMessage("user", "salut")]))
    assert "".join(pieces) == "Bonjour, Monsieur."
    assert p.last_routed_via == "test-provider/fake-model"


def test_rate_limit_429(server):
    with pytest.raises(ProviderRateLimitError) as info:
        make(server, model="quota").chat([ChatMessage("user", "x")])
    assert "42" in str(info.value)


def test_server_error_500_retried_then_raised(server):
    with pytest.raises(ProviderError) as info:
        make(server, model="boom", retries=1).chat([ChatMessage("user", "x")])
    assert info.value.status_code == 500


def test_unreachable_host_gives_clear_error():
    p = FreeLLMAPIProvider("http://127.0.0.1:9/v1", VALID_KEY, timeout_s=2, max_retries=0)
    report = p.test_connection()
    assert not report.ok
    assert "Impossible de joindre" in report.message
