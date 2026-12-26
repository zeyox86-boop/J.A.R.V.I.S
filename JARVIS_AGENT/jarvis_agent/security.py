"""
Règles de sécurité appliquées avant chaque action.

* Les fichiers ne sont touchés que dans les dossiers autorisés.
* Aucun accès aux gestionnaires de mots de passe ni aux fenêtres de saisie de mot de passe.
* Pas de terminal, pas de Exécuter (Win+R), pas d'éditeur du registre ni de Gestionnaire de tâches.
* Les actions irréversibles ou qui envoient quelque chose demandent confirmation.
"""
from __future__ import annotations

import re
from pathlib import Path

from .actions import CONFIRM_KINDS, Action


class PolicyError(PermissionError):
    """Action refusée par la politique de sécurité."""


SENSITIVE_WINDOW_WORDS = (
    "mot de passe", "password", "mots de passe", "keepass", "bitwarden", "1password",
    "lastpass", "dashlane", "keychain", "gestionnaire d'identifiants", "credential",
    "authentification", "two-factor", "2fa", "code de vérification",
)

# Consoles and system tools: running them would mean running arbitrary commands.
TERMINAL_WINDOW_WORDS = (
    "invite de commandes", "command prompt", "cmd.exe", "powershell", "windows terminal",
    "terminal", "bash", "wsl",
)

DENIED_APPS = {
    "cmd", "powershell", "pwsh", "terminal", "wt", "regedit", "taskmgr", "mmc", "gpedit",
    "msconfig", "diskpart", "format", "control", "services", "eventvwr", "bcdedit",
    "reg", "sc", "net", "wscript", "cscript", "mshta", "rundll32", "certmgr",
}

DENIED_HOTKEYS = [
    {"ctrl", "alt", "delete"},
    {"win", "r"},          # Exécuter : lance n'importe quelle commande
    {"win", "x"},          # menu de démarrage avancé
    {"win", "l"},          # verrouillage de session
    {"ctrl", "shift", "esc"},  # Gestionnaire des tâches
]

CONFIRM_HOTKEYS = [{"alt", "f4"}]  # ferme la fenêtre active


def _norm(keys: list[str]) -> set[str]:
    aliases = {"control": "ctrl", "windows": "win", "super": "win", "escape": "esc",
               "return": "enter", "option": "alt"}
    return {aliases.get(k.strip().lower(), k.strip().lower()) for k in keys}


def check_window_title(active_title: str, action: Action) -> None:
    """Refuse toute saisie ou tout raccourci dans une fenêtre sensible."""
    title = (active_title or "").lower()
    if action.kind in {"type_text", "hotkey", "press_key", "click", "double_click", "send_message"}:
        if any(word in title for word in SENSITIVE_WINDOW_WORDS):
            raise PolicyError("Fenêtre sensible au premier plan (mot de passe / identifiants) : "
                              "action refusée.")
        if action.kind != "click" and any(word in title for word in TERMINAL_WINDOW_WORDS):
            raise PolicyError("Terminal au premier plan : la saisie est refusée pour éviter "
                              "l'exécution de commandes.")


def check_app(name: str) -> None:
    key = re.sub(r"\.exe$", "", name.strip().lower())
    if key in DENIED_APPS:
        raise PolicyError(f"L'application « {name} » est interdite à l'agent.")


def check_hotkey(keys: list[str]) -> None:
    pressed = _norm(keys)
    for combo in DENIED_HOTKEYS:
        if combo <= pressed:
            raise PolicyError("Raccourci interdit à l'agent : " + " + ".join(keys))


def check_path(path: str, roots: list[str]) -> Path:
    """Résout le chemin et vérifie qu'il est dans un dossier autorisé."""
    if not roots:
        raise PolicyError("Aucun dossier de fichiers n'est autorisé dans les paramètres.")
    resolved = Path(path).expanduser().resolve()
    for root in roots:
        base = Path(root).expanduser().resolve()
        if resolved == base or base in resolved.parents:
            return resolved
    raise PolicyError(f"Chemin hors des dossiers autorisés : {resolved}")


def needs_confirmation(action: Action) -> bool:
    if action.kind in CONFIRM_KINDS:
        return True
    if action.kind == "hotkey":
        pressed = _norm(action.args["keys"])
        return any(combo <= pressed for combo in CONFIRM_HOTKEYS)
    return False


def check_web_url(url: str, allowed_domains: list[str]) -> str:
    from urllib.parse import urlparse
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise PolicyError("Seules les adresses http(s) sont autorisées.")
    host = parsed.hostname.lower()
    for domain in allowed_domains:
        domain = domain.lower().lstrip(".")
        if host == domain or host.endswith("." + domain):
            return url.strip()
    raise PolicyError(f"Domaine non autorisé dans les paramètres : {host}")
