"""
Interface graphique CustomTkinter.

* Le moteur tourne dans un thread séparé ; l'interface ne se bloque jamais.
* Les confirmations (envoi de message, suppression, fermeture) sont demandées dans une
  boîte de dialogue : l'agent attend la réponse et n'agit pas sans elle.
* Le bouton ARRÊT D'URGENCE et Ctrl+Alt+X interrompent l'agent dès l'étape suivante.
"""
from __future__ import annotations

import queue
import threading
from tkinter import messagebox, simpledialog

import customtkinter as ctk

from .app import build_runtime, shutdown
from .voice import VoiceError, listen, speak

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

BG = "#050b14"
CYAN = "#7fe9ff"


class AgentWindow(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title("J.A.R.V.I.S. Agent — contrôle de Windows")
        self.geometry("980x680")
        self.configure(fg_color=BG)
        self._busy = False
        self.runtime = None
        self._speech_lock = threading.Lock()
        self._calls: queue.Queue = queue.Queue()
        self._build()
        self.after(50, self._poll)
        self.after(100, self._boot)

    # ----------------------------------------------------------- thread bridge
    def _post(self, fn, *args) -> None:
        """Appelable depuis n'importe quel thread : fn s'exécute dans le thread graphique."""
        self._calls.put((fn, args))

    def _poll(self) -> None:
        while True:
            try:
                fn, args = self._calls.get_nowait()
            except queue.Empty:
                break
            fn(*args)
        self.after(50, self._poll)

    # ----------------------------------------------------------- interface
    def _build(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self.status_box = ctk.CTkTextbox(self, height=150, fg_color="#0b1a2a", text_color=CYAN)
        self.status_box.grid(row=0, column=0, padx=14, pady=(14, 6), sticky="ew")
        self.status_box.configure(state="disabled")

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=1, column=0, padx=14, pady=6, sticky="ew")
        top.grid_columnconfigure(0, weight=1)
        self.entry = ctk.CTkEntry(top, placeholder_text="Décrivez la tâche à accomplir…")
        self.entry.grid(row=0, column=0, padx=(0, 8), sticky="ew")
        self.entry.bind("<Return>", lambda _e: self.submit())
        self.run_btn = ctk.CTkButton(top, text="Exécuter", width=110, command=self.submit)
        self.run_btn.grid(row=0, column=1, padx=4)
        self.voice_btn = ctk.CTkButton(top, text="Parler", width=90, command=self.voice_input)
        self.voice_btn.grid(row=0, column=2, padx=4)
        self.stop_btn = ctk.CTkButton(top, text="ARRÊT D'URGENCE", width=160,
                                      fg_color="#8b1a1a", hover_color="#b32424",
                                      command=self.emergency_stop)
        self.stop_btn.grid(row=0, column=3, padx=(4, 0))

        self.log = ctk.CTkTextbox(self, fg_color="#07111d", text_color="#d7f7ff")
        self.log.grid(row=2, column=0, padx=14, pady=(6, 14), sticky="nsew")
        self.log.configure(state="disabled")

    def _write(self, box: ctk.CTkTextbox, text: str) -> None:
        box.configure(state="normal")
        box.insert("end", text + "\n")
        box.see("end")
        box.configure(state="disabled")

    def log_line(self, text: str) -> None:
        self._write(self.log, text)

    def _set_status_text(self, lines: list[str]) -> None:
        self.status_box.configure(state="normal")
        self.status_box.delete("1.0", "end")
        self.status_box.insert("end", "\n".join(lines))
        self.status_box.configure(state="disabled")

    # ----------------------------------------------------------- démarrage
    def _boot(self) -> None:
        def confirm(text: str) -> bool:
            return self._ui_call(lambda: messagebox.askyesno(
                "Confirmation requise", text + "\n\nAutoriser cette action ?", parent=self))

        def ask(question: str) -> str:
            self._say(question)
            value = self._ui_call(lambda: simpledialog.askstring(
                "JARVIS demande", question, parent=self))
            return value or ""

        def notify(message: str) -> None:
            self._post(self.log_line, message)

        try:
            self.runtime = build_runtime(confirm, ask, notify)
        except Exception as exc:  # noqa: BLE001 - shown to the user
            self._set_status_text([f"Démarrage impossible : {exc}"])
            return
        s = self.runtime.status
        lines = [
            f"Plateforme : {s.platform_text}",
            f"Ollama     : {s.ollama_text}",
            f"Modèle     : {s.model_text}",
            f"Arrêt      : {s.estop_text}",
        ] + [f"Voix {k:<11}: {t}" for k, (_ok, t) in s.voice.items()]
        self._set_status_text(lines)
        self.log_line("Prêt. Décrivez une tâche précise, par exemple : « Ouvre le Bloc-notes et écris bonjour ».")
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def _ui_call(self, fn):
        """Exécute fn dans le thread graphique et renvoie son résultat à l'appelant (thread agent)."""
        box: dict = {}
        done = threading.Event()

        def run():
            try:
                box["value"] = fn()
            finally:
                done.set()

        self._post(run)
        done.wait()
        return box.get("value")

    # ----------------------------------------------------------- actions
    def submit(self) -> None:
        text = self.entry.get().strip()
        if not text or self._busy:
            return
        if self.runtime is None or not self.runtime.status.ready:
            self.log_line("Agent non prêt : vérifiez Ollama et le modèle (voir l'état en haut).")
            return
        self.entry.delete(0, "end")
        self._start(text)

    def _start(self, text: str) -> None:
        self._busy = True
        self.run_btn.configure(state="disabled")
        self.log_line(f"\n> {text}")

        def job():
            try:
                report = self.runtime.agent.run(text)
                self._post(self._finished, report)
            except Exception as exc:  # noqa: BLE001
                self._post(self.log_line, f"Erreur : {exc}")
                self._post(self._finished, None)

        threading.Thread(target=job, daemon=True).start()

    def _finished(self, report) -> None:
        self._busy = False
        self.run_btn.configure(state="normal")
        if report is None:
            return
        verdict = "RÉUSSI" if report.success else "NON TERMINÉ"
        self.log_line(f"[{verdict}] {report.summary}")
        spoken = report.summary if report.success else f"Je n'ai pas pu terminer. {report.summary}"
        self._say(spoken)

    def _say(self, text: str) -> None:
        """Lit ``text`` à voix haute dans un thread ; les lectures ne se chevauchent jamais."""
        if self.runtime is None or not self.runtime.settings.tts_enabled or not text.strip():
            return
        threading.Thread(target=self._speak, args=(text,), daemon=True).start()

    def _speak(self, text: str) -> None:
        with self._speech_lock:
            try:
                speak(text, self.runtime.estop)
            except VoiceError as exc:
                self._post(self.log_line, f"Voix : {exc}")

    def voice_input(self) -> None:
        if self._busy or self.runtime is None:
            return
        self.voice_btn.configure(state="disabled", text="Écoute…")

        def job():
            try:
                text = listen(self.runtime.settings.stt_engine, self.runtime.settings.language,
                              self.runtime.settings.whisper_model)
                self._post(self._voice_done, text, "")
            except VoiceError as exc:
                self._post(self._voice_done, "", str(exc))

        threading.Thread(target=job, daemon=True).start()

    def _voice_done(self, text: str, error: str) -> None:
        self.voice_btn.configure(state="normal", text="Parler")
        if error:
            self.log_line(f"Voix : {error}")
            return
        self.log_line(f"Entendu : {text}")
        self.entry.delete(0, "end")
        self.entry.insert(0, text)
        self.submit()

    def emergency_stop(self) -> None:
        if self.runtime is not None:
            self.runtime.estop.trigger("Arrêt d'urgence demandé depuis la fenêtre")
        self.log_line("ARRÊT D'URGENCE demandé : l'agent s'arrête à la prochaine étape.")

    def on_close(self) -> None:
        if self.runtime is not None:
            self.runtime.estop.trigger("Fermeture de la fenêtre")
            shutdown(self.runtime)
        self.destroy()


def run_gui() -> int:
    app = AgentWindow()
    app.mainloop()
    return 0
