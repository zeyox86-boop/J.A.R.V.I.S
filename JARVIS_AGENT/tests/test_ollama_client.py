"""Real HTTP round-trips against a local server that speaks the Ollama API."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from PIL import Image

from jarvis_agent.ollama_client import OllamaClient, OllamaError

REPLY = {"thought": "ouvrir", "kind": "open_app", "args": {"name": "Bloc-notes"}}
SEEN = {}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        data = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/tags":
            self._send(200, {"models": [{"name": "qwen2.5:7b"}, {"name": "llava:latest"}]})
        else:
            self._send(404, {})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN["last"] = body
        if self.path == "/api/chat":
            if body.get("format") == "json":
                self._send(200, {"message": {"role": "assistant", "content": json.dumps(REPLY)}})
            else:
                self._send(200, {"message": {"role": "assistant", "content": "OUI, visible."}})
        else:
            self._send(404, {})


@pytest.fixture(scope="module")
def server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def test_models_and_has_model(server):
    c = OllamaClient(server)
    assert c.models() == ["qwen2.5:7b", "llava:latest"]
    assert c.has_model("qwen2.5:7b")
    assert c.has_model("llava")          # :latest matches the bare name
    assert not c.has_model("mistral")


def test_chat_json_sends_format_json_and_parses(server):
    c = OllamaClient(server)
    out = c.chat_json("qwen2.5:7b", [{"role": "user", "content": "x"}])
    assert out == REPLY
    assert SEEN["last"]["format"] == "json" and SEEN["last"]["stream"] is False


def test_vision_sends_image(server):
    c = OllamaClient(server)
    text = c.describe_image("llava", "Visible ?", Image.new("RGB", (4, 4), "white"))
    assert text.startswith("OUI")
    images = SEEN["last"]["messages"][0]["images"]
    assert isinstance(images[0], str) and len(images[0]) > 10


def test_unreachable_server_gives_clear_error():
    c = OllamaClient("http://127.0.0.1:9", timeout_s=2)
    with pytest.raises(OllamaError, match="injoignable"):
        c.models()
