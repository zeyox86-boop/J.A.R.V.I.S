"""The planner loop with a scripted brain and a fake desktop (no real input is sent)."""
from PIL import Image

from jarvis_agent.config import AgentSettings
from jarvis_agent.estop import EmergencyStop
from jarvis_agent.memory import AgentMemory
from jarvis_agent.ollama_client import OllamaError
from jarvis_agent.planner import Agent


class ScriptedBrain:
    sees_screen = False

    def __init__(self, script):
        self.script = list(script)
        self.calls = 0
        self.last_steps = None

    def next_action(self, instruction, observation, steps, context, screenshot=None):
        self.calls += 1
        self.last_steps = list(steps)
        item = self.script.pop(0) if self.script else {"kind": "done", "args": {"summary": "fin"}}
        if isinstance(item, Exception):
            raise item
        if callable(item):
            return item()
        return item

    def verify_visually(self, question, shot):
        return None


class FakeDesktop:
    def __init__(self, estop):
        self.estop = estop
        self.calls = []

    def _rec(self, name, *args):
        self.estop.raise_if_set()
        self.calls.append((name, args))

    def click(self, x, y, button="left", double=False):
        self._rec("click", x, y, button, double)

    def type_text(self, text):
        self._rec("type_text", text)

    def press(self, key):
        self._rec("press", key)

    def hotkey(self, keys):
        self._rec("hotkey", tuple(keys))

    def focus_window(self, title):
        self._rec("focus", title)
        return False

    def close_window(self, title):
        self._rec("close", title)
        return False


def make_agent(tmp_path, script, *, confirm=lambda _t: True, ask=lambda _q: "oui",
               changes=None, max_steps=10, max_retries=2, observe=None):
    settings = AgentSettings(max_steps=max_steps, max_retries=max_retries, step_pause_s=0.0,
                             allowed_file_roots=[str(tmp_path / "Documents")],
                             allowed_web_domains=["google.com"])
    (tmp_path / "Documents").mkdir(exist_ok=True)
    estop = EmergencyStop()
    desktop = FakeDesktop(estop)
    memory = AgentMemory(tmp_path / "mem.db")
    brain = ScriptedBrain(script)
    # Screens: the change sequence decides whether each input action changed the screen.
    frames = []
    for changed in (changes or []):
        frames.append(Image.new("RGB", (64, 64), "black"))
        frames.append(Image.new("RGB", (64, 64), "white" if changed else "black"))
    seq = iter(frames) if frames else None
    capture = (lambda: next(seq)) if seq else (lambda: Image.new("RGB", (64, 64), "black"))
    agent = Agent(settings, brain, desktop, estop, memory, confirm, ask,
                  observe=observe or (lambda _s: ({"fenetre_active": "Bureau", "fenetres_ouvertes": []}, None)),
                  capture_fn=capture)
    return agent, brain, desktop, estop, memory


def test_happy_path_create_folder_then_done(tmp_path):
    target = tmp_path / "Documents" / "Projets"
    script = [{"kind": "create_folder", "args": {"path": str(target)}},
              {"kind": "done", "args": {"summary": "Dossier créé et vérifié."}}]
    agent, *_ = make_agent(tmp_path, script)
    report = agent.run("crée le dossier Projets dans Documents")
    assert report.success is True
    assert target.is_dir()
    assert report.steps[0]["status"] == "vérifié"


def test_invalid_action_is_reported_then_recovers(tmp_path):
    script = [{"kind": "click", "args": {"x": "abc", "y": 1}},
              {"kind": "done", "args": {"summary": "ok"}}]
    agent, brain, desktop, *_ = make_agent(tmp_path, script)
    report = agent.run("essai")
    assert report.steps[0]["status"] == "invalide"
    assert desktop.calls == []           # nothing was sent to the keyboard or mouse
    assert brain.last_steps[0]["status"] == "invalide"   # the model sees its own mistake
    assert report.success is False       # no verified action: honest outcome
    assert "aucune action" in report.summary


def test_sensitive_send_is_not_executed_when_refused(tmp_path):
    script = [{"kind": "send_message", "args": {"app": "WhatsApp", "contact": "Léa", "text": "salut"}},
              {"kind": "done", "args": {"summary": "fini"}}]
    agent, _brain, desktop, *_ = make_agent(tmp_path, script, confirm=lambda _t: False)
    report = agent.run("envoie salut à Léa")
    assert report.steps[0]["status"] == "annulé"
    assert desktop.calls == []


def test_confirmation_text_shows_contact_and_message(tmp_path):
    asked = []
    script = [{"kind": "close_window", "args": {"title": "Document1 - Word"}},
              {"kind": "done", "args": {"summary": "fini"}}]
    agent, *_ = make_agent(tmp_path, script, confirm=lambda t: asked.append(t) or False)
    agent.run("ferme le document")
    assert asked and "FERMER" in asked[0] and "Document1" in asked[0]


def test_policy_refuses_delete_outside_allowed_folders(tmp_path):
    outside = tmp_path / "system.ini"
    outside.write_text("x")
    script = [{"kind": "delete_file", "args": {"path": str(outside)}},
              {"kind": "done", "args": {"summary": "fini"}}]
    agent, *_ = make_agent(tmp_path, script, confirm=lambda _t: True)
    report = agent.run("supprime system.ini")
    assert report.steps[0]["status"] == "refusé"
    assert outside.exists()


def test_forbidden_hotkey_refused(tmp_path):
    script = [{"kind": "hotkey", "args": {"keys": ["win", "r"]}},
              {"kind": "done", "args": {"summary": "fini"}}]
    agent, _b, desktop, *_ = make_agent(tmp_path, script)
    report = agent.run("ouvre exécuter")
    assert report.steps[0]["status"] == "refusé"
    assert desktop.calls == []


def test_unknown_key_refused(tmp_path):
    script = [{"kind": "press_key", "args": {"key": "printscreen"}},
              {"kind": "done", "args": {"summary": "fini"}}]
    agent, _b, desktop, *_ = make_agent(tmp_path, script)
    report = agent.run("touche")
    assert report.steps[0]["status"] == "refusé" and desktop.calls == []


def test_click_without_screen_change_is_not_verified(tmp_path):
    script = [{"kind": "click", "args": {"x": 5, "y": 5}}] * 10
    agent, *_ = make_agent(tmp_path, script, changes=[False] * 10, max_retries=2)
    report = agent.run("clique")
    assert report.success is False
    assert all(s["status"] == "non vérifié" for s in report.steps)
    assert len(report.steps) == 3          # max_retries + 1 attempts, then honest stop
    assert "n'a pas pu être vérifié" in report.summary


def test_click_with_visible_change_is_verified(tmp_path):
    script = [{"kind": "click", "args": {"x": 5, "y": 5}},
              {"kind": "done", "args": {"summary": "Bouton activé."}}]
    agent, *_ = make_agent(tmp_path, script, changes=[True])
    report = agent.run("clique le bouton")
    assert report.steps[0]["status"] == "vérifié"
    assert report.success is True


def test_model_errors_stop_the_run(tmp_path):
    script = [OllamaError("down"), OllamaError("down"), OllamaError("down")]
    agent, *_ = make_agent(tmp_path, script)
    report = agent.run("n'importe quoi")
    assert report.success is False and "le modèle ne répond plus" in report.summary


def test_emergency_stop_during_run(tmp_path):
    holder = {}

    def stop_now():
        holder["estop"].trigger("test")
        return {"kind": "wait", "args": {"seconds": 0}}

    script = [stop_now, {"kind": "done", "args": {"summary": "jamais"}}]
    agent, _b, _d, estop, _m = make_agent(tmp_path, script)
    holder["estop"] = estop
    report = agent.run("longue tâche")
    assert report.success is False
    assert "Arrêt d'urgence" in report.summary


def test_ask_user_answer_is_given_to_the_model(tmp_path):
    seen = []
    script = [{"kind": "ask_user", "args": {"question": "Quel fichier ?"}},
              {"kind": "done", "args": {"summary": "fini"}}]
    agent, brain, *_ = make_agent(tmp_path, script, ask=lambda q: seen.append(q) or "rapport.docx")
    agent.run("ouvre le rapport")
    assert seen == ["Quel fichier ?"]
    assert "rapport.docx" in brain.last_steps[0]["detail"] or any(
        "rapport.docx" in s["detail"] for s in brain.last_steps)


def test_step_limit(tmp_path):
    script = [{"kind": "screenshot", "args": {}}] * 20
    agent, *_ = make_agent(tmp_path, script, max_steps=3)
    report = agent.run("boucle")
    assert report.success is False and "Limite de 3 actions" in report.summary


def test_every_run_is_recorded_in_memory(tmp_path):
    script = [{"kind": "done", "args": {"summary": "Terminé proprement."}}]
    agent, _b, _d, _e, memory = make_agent(tmp_path, script)
    report = agent.run("tâche mémorisée")
    assert memory.recent_context(3) == ["Instruction « tâche mémorisée » — échoué — "
                                        "Terminé proprement. (aucune action n'a pu être vérifiée pendant cette tâche)"]
    assert report.run_id >= 1


def test_failsafe_corner_is_an_emergency_stop(tmp_path):
    class FailSafeException(Exception):
        pass

    class CornerDesktop(FakeDesktop):
        def click(self, x, y, button="left", double=False):
            raise FailSafeException("corner")

    script = [{"kind": "click", "args": {"x": 1, "y": 1}},
              {"kind": "done", "args": {"summary": "jamais"}}]
    agent, _b, _d, estop, _m = make_agent(tmp_path, script)
    agent.desktop = CornerDesktop(estop)
    report = agent.run("clique")
    assert report.success is False and estop.triggered
    assert "Arrêt d'urgence" in report.summary
