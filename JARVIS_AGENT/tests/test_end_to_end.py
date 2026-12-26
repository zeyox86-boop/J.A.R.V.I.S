"""
End-to-end: real HTTP (Ollama-compatible server) -> Brain -> Agent -> real files on disk.
The model answers are scripted by the test server; everything else is the real code path.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from jarvis_agent.brain import Brain, load_prompt
from jarvis_agent.config import PROMPT_FILE, AgentSettings
from jarvis_agent.estop import EmergencyStop
from jarvis_agent.memory import AgentMemory
from jarvis_agent.ollama_client import OllamaClient
from jarvis_agent.planner import Agent
from jarvis_agent.desktop import Desktop


def make_server(replies):
    state = {"replies": list(replies), "requests": []}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            body = {"models": [{"name": "qwen2.5:7b"}]}
            self._send(body)

        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state["requests"].append(req)
            reply = state["replies"].pop(0) if state["replies"] else {"kind": "done", "args": {"summary": "fin"}}
            self._send({"message": {"role": "assistant", "content": json.dumps(reply)}})

        def _send(self, obj):
            data = json.dumps(obj).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, state


def test_full_chain_creates_real_folder(tmp_path):
    docs = tmp_path / "Documents"
    docs.mkdir()
    target = docs / "Projets 2026"
    srv, state = make_server([
        {"thought": "créer le dossier", "kind": "create_folder", "args": {"path": str(target)}},
        {"thought": "vérifié", "kind": "done", "args": {"summary": "Dossier « Projets 2026 » créé."}},
    ])
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}"
        settings = AgentSettings(ollama_url=url, model="qwen2.5:7b", step_pause_s=0,
                                 allowed_file_roots=[str(docs)])
        estop = EmergencyStop()
        memory = AgentMemory(tmp_path / "mem.db")
        brain = Brain(OllamaClient(url), "qwen2.5:7b", "", load_prompt(PROMPT_FILE))
        agent = Agent(settings, brain, Desktop(estop), estop, memory,
                      confirm=lambda _t: True, ask=lambda _q: "",
                      observe=lambda _s: ({"fenetre_active": "", "fenetres_ouvertes": []}, None))
        report = agent.run("crée un dossier Projets 2026 dans Documents")
    finally:
        srv.shutdown()
        srv.server_close()

    assert report.success is True
    assert target.is_dir()
    # the model received the system prompt, the instruction and the observation
    first = state["requests"][0]
    assert first["model"] == "qwen2.5:7b" and first["format"] == "json"
    assert first["messages"][0]["role"] == "system" and "J.A.R.V.I.S." in first["messages"][0]["content"]
    user_payload = json.loads(first["messages"][-1]["content"])
    assert user_payload["instruction_utilisateur"].startswith("crée un dossier")
    # the second request contains the verified result of the first action
    second = json.loads(state["requests"][1]["messages"][-1]["content"])
    assert second["etapes_precedentes"][0]["status"] == "vérifié"
    assert second["voit_l_ecran"] is False


def test_system_prompt_is_loaded_from_editable_file():
    text = load_prompt(PROMPT_FILE)
    assert "JSON" in text and "create_folder" in text and "done" in text
