"""Interface console : même moteur que la fenêtre, utilisable sans affichage graphique."""
from __future__ import annotations

from .app import build_runtime, shutdown

HELP = """Commandes :
  <texte>      donner une instruction à l'agent
  /voix        dicter une instruction (micro)
  /stop        arrêt d'urgence immédiat
  /etat        afficher l'état réel (Ollama, modèle, voix, raccourci d'arrêt)
  /historique  dernières instructions enregistrées
  /quit        quitter
Ctrl+C pendant une action = arrêt d'urgence."""


def run_cli() -> int:
    def confirm(text: str) -> bool:
        print(f"\n[CONFIRMATION REQUISE]\n{text}")
        answer = input("Confirmer ? (oui/non) > ").strip().lower()
        return answer in {"oui", "o", "yes", "y"}

    def ask(question: str) -> str:
        print(f"\n[JARVIS demande] {question}")
        return input("Réponse > ").strip()

    def notify(message: str) -> None:
        print(f"  · {message}")

    runtime = build_runtime(confirm, ask, notify)
    print_status(runtime.status)
    print(HELP)
    try:
        while True:
            try:
                line = input("\nInstruction > ").strip()
            except EOFError:
                break
            if not line:
                continue
            if line == "/quit":
                break
            if line == "/aide":
                print(HELP)
                continue
            if line == "/stop":
                runtime.estop.trigger("Arrêt demandé depuis la console")
                print("Arrêt d'urgence demandé.")
                continue
            if line == "/etat":
                print_status(runtime.status)
                continue
            if line == "/historique":
                for item in runtime.memory.recent_context(10):
                    print(" -", item)
                continue
            if line == "/voix":
                line = listen_once(runtime.settings) or ""
                if not line:
                    continue
                print(f"Vous (voix) : {line}")
            if not runtime.status.ready:
                print("Agent non prêt :", runtime.status.ollama_text, "|", runtime.status.model_text)
                continue
            try:
                report = runtime.agent.run(line)
            except KeyboardInterrupt:
                runtime.estop.trigger("Ctrl+C")
                print("\nArrêt d'urgence (Ctrl+C).")
                continue
            print(f"\nRésultat ({'réussi' if report.success else 'non terminé'}) : {report.summary}")
    except KeyboardInterrupt:
        print("\nAu revoir.")
    finally:
        shutdown(runtime)
    return 0


def print_status(status) -> None:
    print("\nÉtat réel :")
    print(f"  Plateforme : {status.platform_text}")
    print(f"  Ollama     : {status.ollama_text}")
    print(f"  Modèle     : {status.model_text}")
    print(f"  Arrêt      : {status.estop_text}")
    for name, (ok, text) in status.voice.items():
        print(f"  Voix {name:<11}: {text}")


def listen_once(settings) -> str:
    from .voice import VoiceError, listen
    try:
        text = listen(settings.stt_engine, settings.language, settings.whisper_model)
        print(f"Entendu : {text}")
        return text
    except VoiceError as exc:
        print(f"Voix : {exc}")
        return ""
