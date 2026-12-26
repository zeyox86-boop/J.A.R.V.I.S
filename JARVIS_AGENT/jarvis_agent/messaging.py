"""
Envoi de messages (WhatsApp, Discord, ou toute application de messagerie installée).

Déroulement réel :
1. l'application doit déjà être ouverte (sinon l'agent le signale, il ne devine rien) ;
2. elle est mise au premier plan et la vérification de sécurité est refaite ;
3. recherche du contact par le raccourci de recherche de l'application ;
4. saisie du message puis Entrée.

La réussite est vérifiée seulement dans la mesure où Windows peut le dire :
l'application est toujours au premier plan et une capture d'écran est conservée
comme preuve. Le message n'est confirmé comme visible que si un modèle de vision
(paramètre vision_model) le constate sur la capture.
"""
from __future__ import annotations

import time
from pathlib import Path

from .actions import Action
from .desktop import Desktop
from .logger import get_logger
from .security import check_app, check_window_title
from .vision import active_window_title, capture

log = get_logger("messaging")

SEARCH_SHORTCUT = {
    "whatsapp": ["ctrl", "f"],
    "discord": ["ctrl", "k"],
}


def send_message(desktop: Desktop, app: str, contact: str, text: str,
                 evidence_dir: Path) -> tuple[bool, str, str]:
    """Retourne (succès_des_étapes, détail, chemin_de_la_capture_de_preuve)."""
    check_app(app)
    key = app.strip().lower()
    if not desktop.focus_window(app):
        return False, f"« {app} » n'est pas ouverte. Ouvrez-la d'abord.", ""

    action = Action("send_message", {"app": app, "contact": contact, "text": text})
    check_window_title(active_window_title(), action)   # refait après le changement de focus

    shortcut = SEARCH_SHORTCUT.get(key, ["ctrl", "f"])
    desktop.hotkey(shortcut)
    time.sleep(0.6)
    desktop.type_text(contact)
    time.sleep(1.5)
    desktop.press("enter")          # premier résultat de recherche
    time.sleep(1.0)
    desktop.type_text(text)
    time.sleep(0.3)
    desktop.press("enter")
    time.sleep(1.0)

    stamp = time.strftime("%Y%m%d-%H%M%S")
    evidence = evidence_dir / f"message_{stamp}.png"
    capture(evidence)
    still_active = app.lower() in active_window_title().lower()
    if not still_active:
        return False, (f"Envoi effectué mais la fenêtre « {app} » n'est plus au premier plan : "
                       "vérifiez le résultat."), str(evidence)
    return True, (f"Message saisi et envoyé dans « {app} » à « {contact} ». "
                  "Réception non confirmée automatiquement."), str(evidence)
