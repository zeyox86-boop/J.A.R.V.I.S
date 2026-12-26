"""
Planificateur : la boucle observer → décider → valider → confirmer → exécuter → vérifier.

Règles de fonctionnement :
* une action à la fois, chaque résultat est renvoyé au modèle ;
* une action n'est "vérifiée" que si son effet est constaté (fenêtre présente,
  fichier déplacé, écran modifié, réponse du modèle de vision) ;
* une action non vérifiée n'est jamais présentée comme réussie ;
* arrêt d'urgence contrôlé avant chaque étape ;
* toute trace est enregistrée dans la mémoire.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from PIL import Image

from . import apps, files, messaging
from .actions import ActionError, Action, validate
from .brain import Brain
from .config import AgentSettings
from .desktop import Desktop
from .estop import EmergencyStop, EmergencyStopped
from .logger import get_logger
from .memory import AgentMemory
from .ollama_client import OllamaError
from .security import (PolicyError, check_hotkey, check_path, check_window_title,
                       needs_confirmation)
from .vision import PlatformError, active_window_title, capture, change_ratio, list_windows
from .web import WebSession

log = get_logger("planner")

INPUT_KINDS = {"click", "double_click", "type_text", "press_key", "hotkey"}
ALLOWED_KEYS = {"enter", "tab", "esc", "backspace", "delete", "up", "down", "left", "right",
                "pagedown", "pageup", "home", "end", "space", "win", "ctrl", "alt", "shift",
                *(f"f{i}" for i in range(1, 13))}
SCREEN_CHANGE_MIN = 0.002   # 0,2 % des pixels : en dessous, l'écran est considéré inchangé
MAX_CONSECUTIVE_MODEL_ERRORS = 3


@dataclass
class Result:
    ok: bool
    detail: str
    verified: bool = False
    evidence: str = ""


@dataclass
class RunReport:
    run_id: int
    success: bool
    summary: str
    steps: list[dict[str, Any]] = field(default_factory=list)


class Agent:
    def __init__(self, settings: AgentSettings, brain: Brain, desktop: Desktop,
                 estop: EmergencyStop, memory: AgentMemory,
                 confirm: Callable[[str], bool], ask: Callable[[str], str],
                 notify: Callable[[str], None] = lambda _msg: None,
                 observe: Callable[[bool], tuple[dict[str, Any], Image.Image | None]] | None = None,
                 web: WebSession | None = None,
                 capture_fn: Callable[[], Image.Image | None] | None = None) -> None:
        self.s = settings
        self.brain = brain
        self.desktop = desktop
        self.estop = estop
        self.memory = memory
        self.confirm = confirm
        self.ask = ask
        self.notify = notify
        self.observe = observe or self._default_observe
        self.web = web or WebSession()
        self.capture_fn = capture_fn or self._safe_capture
        self.evidence_dir = Path(memory.path).parent / "evidence"

    # ================================================================ boucle
    def run(self, instruction: str) -> RunReport:
        instruction = instruction.strip()
        self.estop.reset()
        run_id = self.memory.start_run(instruction)
        context = self.memory.recent_context()
        steps: list[dict[str, Any]] = []
        failures: dict[str, int] = {}
        last: dict[str, Any] | None = None
        model_errors = 0
        verified_count = 0
        self.notify(f"Instruction : {instruction}")
        try:
            for idx in range(1, self.s.max_steps + 1):
                self.estop.raise_if_set()
                observation, shot = self.observe(self.brain.sees_screen)
                observation["dernier_resultat"] = last
                try:
                    raw = self.brain.next_action(instruction, observation, steps, context, shot)
                    model_errors = 0
                except OllamaError as exc:
                    model_errors += 1
                    last = {"ok": False, "detail": f"Erreur du modèle : {exc}"}
                    self.notify(f"Étape {idx} : erreur du modèle ({exc})")
                    if model_errors >= MAX_CONSECUTIVE_MODEL_ERRORS:
                        return self._finish(run_id, False, f"Arrêt : le modèle ne répond plus ({exc}).", steps)
                    continue

                thought = str(raw.get("thought", ""))[:300] if isinstance(raw, dict) else ""
                if thought:
                    log.info("Step %d thought: %s", idx, thought)
                try:
                    action = validate(raw)
                except ActionError as exc:
                    last = {"ok": False, "detail": f"Action invalide : {exc}"}
                    steps.append(self._record(run_id, idx, str(raw.get("kind", "?")), {},
                                              "invalide", str(exc)))
                    self.notify(f"Étape {idx} : action invalide ({exc})")
                    continue

                if action.kind == "done":
                    summary = str(action.args["summary"])
                    if verified_count == 0:
                        summary += " (aucune action n'a pu être vérifiée pendant cette tâche)"
                    return self._finish(run_id, verified_count > 0, summary, steps)

                if action.kind == "ask_user":
                    answer = self.ask(str(action.args["question"]))
                    last = {"ok": True, "detail": f"Réponse de l'utilisateur : {answer or '(aucune)'}"}
                    steps.append(self._record(run_id, idx, action.kind, action.args, "répondu", answer or ""))
                    continue

                if action.kind == "screenshot":
                    last = {"ok": True, "detail": "Capture de l'écran effectuée (voir l'observation)."}
                    steps.append(self._record(run_id, idx, action.kind, {}, "ok", last["detail"]))
                    continue

                if action.kind == "wait":
                    time.sleep(float(action.args["seconds"]))
                    last = {"ok": True, "detail": f"Attente de {action.args['seconds']} s terminée."}
                    steps.append(self._record(run_id, idx, action.kind, action.args, "ok", last["detail"]))
                    continue

                # ---------------------------------------------------- sécurité
                try:
                    self._policy(action, observation.get("active_window", ""))
                except PolicyError as exc:
                    last = {"ok": False, "detail": f"Refusé par la sécurité : {exc}"}
                    steps.append(self._record(run_id, idx, action.kind, action.args, "refusé", str(exc)))
                    self.notify(f"Étape {idx} : refusée ({exc})")
                    continue

                # ---------------------------------------------------- confirmation
                if needs_confirmation(action):
                    if not self.confirm(action.describe()):
                        last = {"ok": False, "detail": "Refusé par l'utilisateur."}
                        steps.append(self._record(run_id, idx, action.kind, action.args,
                                                  "annulé", "refusé par l'utilisateur"))
                        self.notify(f"Étape {idx} : annulée par l'utilisateur")
                        continue

                # ---------------------------------------------------- exécution
                key = f"{action.kind}:{json.dumps(action.args, sort_keys=True, ensure_ascii=False)}"
                before = self.capture_fn() if action.kind in INPUT_KINDS else None
                result = self._execute(action, instruction)
                if action.kind in INPUT_KINDS and result.ok and before is not None:
                    after = self.capture_fn()
                    if after is not None:
                        ratio = change_ratio(before, after)
                        result.verified = ratio >= SCREEN_CHANGE_MIN
                        result.detail += f" Écran modifié : {ratio:.2%}."
                if result.ok and result.verified:
                    verified_count += 1
                status = "vérifié" if (result.ok and result.verified) else (
                    "non vérifié" if result.ok else "échec")
                steps.append(self._record(run_id, idx, action.kind, action.args, status, result.detail))
                self.notify(f"Étape {idx} : {action.describe()} → {status}. {result.detail}")
                last = {"ok": result.ok and result.verified, "detail": result.detail}
                if result.evidence:
                    last["preuve"] = result.evidence

                if not (result.ok and result.verified):
                    failures[key] = failures.get(key, 0) + 1
                    if failures[key] > self.s.max_retries:
                        return self._finish(
                            run_id, False,
                            f"Arrêt : « {action.describe()} » n'a pas pu être vérifié après "
                            f"{self.s.max_retries + 1} tentatives. {result.detail}", steps)
                time.sleep(self.s.step_pause_s)

            return self._finish(run_id, False, f"Limite de {self.s.max_steps} actions atteinte.", steps)
        except EmergencyStopped as exc:
            self.notify("ARRÊT D'URGENCE : agent stoppé.")
            return self._finish(run_id, False, f"Arrêt d'urgence : {exc}", steps)
        except Exception as exc:  # noqa: BLE001 - dernier filet, enregistré
            log.exception("Unexpected agent error")
            return self._finish(run_id, False, f"Erreur interne : {exc}", steps)

    # ================================================================ helpers
    def _finish(self, run_id: int, success: bool, summary: str, steps: list[dict[str, Any]]) -> RunReport:
        status = "réussi" if success else "échoué"
        self.memory.finish_run(run_id, status, summary)
        self.notify(("Terminé : " if success else "Non terminé : ") + summary)
        return RunReport(run_id, success, summary, steps)

    def _record(self, run_id: int, idx: int, kind: str, args: dict[str, Any],
                status: str, detail: str) -> dict[str, Any]:
        self.memory.log_step(run_id, idx, kind, args, status, detail)
        return {"idx": idx, "kind": kind, "args": args, "status": status, "detail": detail[:300]}

    def _policy(self, action: Action, active_title: str) -> None:
        a = action.args
        if action.kind in INPUT_KINDS or action.kind == "send_message":
            check_window_title(active_title, action)
        if action.kind == "hotkey":
            check_hotkey(a["keys"])
            for key in a["keys"]:
                if key.lower() not in ALLOWED_KEYS and len(key) != 1:
                    raise PolicyError(f"Touche non autorisée : {key}")
        if action.kind == "press_key" and a["key"].lower() not in ALLOWED_KEYS:
            raise PolicyError(f"Touche non autorisée : {a['key']}")
        if action.kind in {"create_folder", "delete_file", "rename_file"}:
            check_path(a["path"], self.s.allowed_file_roots)
        if action.kind == "move_file":
            check_path(a["src"], self.s.allowed_file_roots)
            check_path(a["dst"], self.s.allowed_file_roots)

    def _execute(self, action: Action, instruction: str) -> Result:
        a = action.args
        try:
            if action.kind == "open_app":
                ok, detail = apps.open_application(self.desktop, a["name"], self.s.action_timeout_s)
                return Result(ok, detail, verified=ok)
            if action.kind == "focus_window":
                ok = self.desktop.focus_window(a["title"])
                active = active_window_title()
                verified = ok and a["title"].lower() in active.lower()
                return Result(ok, f"Fenêtre au premier plan : « {active} »", verified=verified)
            if action.kind == "close_window":
                ok = self.desktop.close_window(a["title"])
                gone = ok and not any(a["title"].lower() in w.title.lower() for w in list_windows())
                return Result(ok, "Fermeture demandée ; fenêtre disparue." if gone
                              else "Fenêtre encore présente (enregistrement en attente ?)", verified=gone)
            if action.kind in {"click", "double_click"}:
                self.desktop.click(a["x"], a["y"], a.get("button", "left"),
                                   double=(action.kind == "double_click"))
                return Result(True, f"Clic exécuté en ({a['x']}, {a['y']}).")
            if action.kind == "type_text":
                self.desktop.type_text(a["text"])
                return Result(True, f"{len(a['text'])} caractère(s) saisi(s).")
            if action.kind == "press_key":
                self.desktop.press(a["key"].lower())
                return Result(True, f"Touche « {a['key']} » appuyée.")
            if action.kind == "hotkey":
                self.desktop.hotkey([k.lower() for k in a["keys"]])
                return Result(True, "Raccourci exécuté.")
            if action.kind == "create_folder":
                ok, detail = files.create_folder(a["path"], self.s.allowed_file_roots)
                return Result(ok, detail, verified=ok)
            if action.kind == "move_file":
                ok, detail = files.move(a["src"], a["dst"], self.s.allowed_file_roots)
                return Result(ok, detail, verified=ok)
            if action.kind == "rename_file":
                ok, detail = files.rename(a["path"], a["new_name"], self.s.allowed_file_roots)
                return Result(ok, detail, verified=ok)
            if action.kind == "search_files":
                ok, detail = files.search(a["query"], self.s.allowed_file_roots, a.get("root"))
                return Result(ok, detail, verified=ok)
            if action.kind == "delete_file":
                ok, detail = files.delete_to_recycle_bin(a["path"], self.s.allowed_file_roots)
                return Result(ok, detail, verified=ok)
            if action.kind == "web_open":
                ok, detail = self.web.open(a["url"], self.s.allowed_web_domains)
                return Result(ok, detail, verified=ok)
            if action.kind == "send_message":
                ok, detail, evidence = messaging.send_message(
                    self.desktop, a["app"], a["contact"], a["text"], self.evidence_dir)
                verdict = self._vision_check_message(a["contact"], a["text"], evidence)
                if verdict is not None:
                    detail += f" Vérification visuelle : {verdict}"
                    return Result(ok, detail, verified=ok and verdict.upper().startswith("OUI"),
                                  evidence=evidence)
                return Result(ok, detail, verified=False, evidence=evidence)
            return Result(False, f"Action non implémentée : {action.kind}")
        except EmergencyStopped:
            raise
        except PolicyError as exc:
            return Result(False, f"Refusé par la sécurité : {exc}")
        except PlatformError as exc:
            return Result(False, f"Non disponible sur ce système : {exc}")
        except Exception as exc:  # noqa: BLE001 - reported to the model, never hidden
            if type(exc).__name__ == "FailSafeException":
                # pyautogui: the mouse went into a screen corner. Treat it as an emergency stop.
                self.estop.trigger("Souris placée dans un coin de l'écran (fail-safe)")
                raise EmergencyStopped(self.estop.reason) from exc
            log.warning("Action %s failed: %s", action.kind, exc)
            return Result(False, f"Échec de « {action.kind} » : {exc}")

    def _vision_check_message(self, contact: str, text: str, evidence: str) -> str | None:
        if not self.brain.sees_screen or not evidence:
            return None
        try:
            shot = Image.open(evidence)
            return self.brain.verify_visually(
                f"Cette capture montre une conversation. Le message « {text} » envoyé à « {contact} » "
                "est-il visible comme dernier message envoyé ? Réponds par OUI ou NON, puis une phrase.",
                shot)
        except Exception as exc:  # noqa: BLE001
            return f"contrôle impossible ({exc})"

    def _default_observe(self, want_screen: bool) -> tuple[dict[str, Any], Image.Image | None]:
        try:
            titles = [w.title for w in list_windows()][:15]
            active = active_window_title()
            platform_note = ""
        except PlatformError as exc:
            titles, active, platform_note = [], "", str(exc)
        obs: dict[str, Any] = {
            "fenetre_active": active,
            "fenetres_ouvertes": titles,
            "remarque": platform_note,
        }
        shot = self.capture_fn() if want_screen else None
        return obs, shot

    def _safe_capture(self) -> Image.Image | None:
        try:
            return capture()
        except Exception as exc:  # noqa: BLE001
            log.warning("Screen capture unavailable: %s", exc)
            return None
