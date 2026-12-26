"""Point d'entrée : ``python -m jarvis_agent`` (fenêtre) ou ``python -m jarvis_agent --cli``."""
from __future__ import annotations

import sys

from .logger import get_logger

log = get_logger("main")


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--cli" in args:
        from .cli import run_cli
        return run_cli()
    try:
        from .gui import run_gui
    except ImportError as exc:
        print(f"Interface graphique indisponible ({exc}). Lancement de la console.")
        from .cli import run_cli
        return run_cli()
    try:
        return run_gui()
    except Exception as exc:  # noqa: BLE001 - journalisé puis affiché
        log.exception("GUI crashed")
        print(f"Erreur fatale : {exc}. Consultez logs/agent.log.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
