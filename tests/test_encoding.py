"""Regression test: accents in streamed replies must not become mojibake."""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from ai.providers.base import ChatMessage
from ai.providers.openai_compat import OpenAICompatibleProvider

REPLY = "Comment puis-je vous être utile aujourd'hui ? Très bien, déjà à côté."


class _SSEHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep test output quiet
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        body = ""
        for word in REPLY.split(" "):
            body += 'data: {"choices":[{"delta":{"content":"%s "}}]}\n\n' % word
        body += "data: [DONE]\n\n"
        data = body.encode("utf-8")
        self.send_response(200)
        # Deliberately NO charset: this is the case where requests falls back to latin-1.
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture(scope="module")
def sse_url():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _SSEHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/v1"
    srv.shutdown()
    srv.server_close()


def test_streamed_accents_are_decoded_as_utf8(sse_url):
    provider = OpenAICompatibleProvider(sse_url, api_key="x", model="m", timeout_s=5, name="Test")
    text = "".join(provider.stream_chat([ChatMessage("user", "salut")]))
    assert text.strip() == REPLY
    assert "Ã" not in text and "Â" not in text
