"""
Schéma des actions que l'IA peut demander.

L'IA ne produit jamais de code ni de commande shell : elle choisit une action
parmi la liste ci-dessous, avec des arguments typés. Chaque action est validée
ici avant toute exécution.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

MAX_TEXT = 2000


class ActionError(ValueError):
    """Action mal formée ou hors schéma."""


# kind -> {argument: (type, required)}
SCHEMA: dict[str, dict[str, tuple[type, bool]]] = {
    "open_app":      {"name": (str, True)},
    "focus_window":  {"title": (str, True)},
    "close_window":  {"title": (str, True)},
    "click":         {"x": (int, True), "y": (int, True), "button": (str, False)},
    "double_click":  {"x": (int, True), "y": (int, True)},
    "type_text":     {"text": (str, True)},
    "press_key":     {"key": (str, True)},
    "hotkey":        {"keys": (list, True)},
    "wait":          {"seconds": (float, True)},
    "screenshot":    {},
    "create_folder": {"path": (str, True)},
    "move_file":     {"src": (str, True), "dst": (str, True)},
    "rename_file":   {"path": (str, True), "new_name": (str, True)},
    "search_files":  {"query": (str, True), "root": (str, False)},
    "delete_file":   {"path": (str, True)},
    "web_open":      {"url": (str, True)},
    "send_message":  {"app": (str, True), "contact": (str, True), "text": (str, True)},
    "ask_user":      {"question": (str, True)},
    "done":          {"summary": (str, True)},
}

# Actions that must always be confirmed by the user before they run.
CONFIRM_KINDS = {"close_window", "delete_file", "send_message"}

# Actions whose result can be verified directly by the executor.
OBSERVE_KINDS = {"screenshot", "wait", "ask_user", "done"}


@dataclass
class Action:
    kind: str
    args: dict[str, Any] = field(default_factory=dict)

    def describe(self) -> str:
        """Phrase lisible par l'utilisateur, en français."""
        a = self.args
        texts = {
            "open_app": f"Ouvrir l'application « {a.get('name')} »",
            "focus_window": f"Mettre au premier plan la fenêtre contenant « {a.get('title')} »",
            "close_window": f"FERMER la fenêtre « {a.get('title')} »",
            "click": f"Cliquer en ({a.get('x')}, {a.get('y')})",
            "double_click": f"Double-cliquer en ({a.get('x')}, {a.get('y')})",
            "type_text": f"Écrire au clavier : « {a.get('text')} »",
            "press_key": f"Appuyer sur la touche « {a.get('key')} »",
            "hotkey": "Raccourci clavier : " + " + ".join(str(k) for k in a.get("keys", [])),
            "wait": f"Attendre {a.get('seconds')} s",
            "screenshot": "Capturer l'écran",
            "create_folder": f"Créer le dossier « {a.get('path')} »",
            "move_file": f"Déplacer « {a.get('src')} » vers « {a.get('dst')} »",
            "rename_file": f"Renommer « {a.get('path')} » en « {a.get('new_name')} »",
            "search_files": f"Rechercher « {a.get('query')} »",
            "delete_file": f"SUPPRIMER « {a.get('path')} » (envoi à la Corbeille)",
            "web_open": f"Ouvrir le site {a.get('url')}",
            "send_message": (f"ENVOYER un message à « {a.get('contact')} » via {a.get('app')} :\n"
                             f"    « {a.get('text')} »"),
            "ask_user": f"Question : {a.get('question')}",
            "done": f"Terminé : {a.get('summary')}",
        }
        return texts.get(self.kind, self.kind)


def validate(raw: Any) -> Action:
    """Transforme un dictionnaire renvoyé par l'IA en Action vérifiée."""
    if not isinstance(raw, dict):
        raise ActionError("L'action doit être un objet JSON.")
    kind = raw.get("kind")
    if kind not in SCHEMA:
        raise ActionError(f"Action inconnue : {kind!r}. Actions possibles : {', '.join(SCHEMA)}.")
    args_raw = raw.get("args", {})
    if not isinstance(args_raw, dict):
        raise ActionError("« args » doit être un objet JSON.")

    clean: dict[str, Any] = {}
    for name, (expected, required) in SCHEMA[kind].items():
        if name not in args_raw:
            if required:
                raise ActionError(f"Argument obligatoire manquant pour {kind} : « {name} ».")
            continue
        value = args_raw[name]
        if expected is float:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ActionError(f"« {name} » doit être un nombre.")
            value = float(value)
        elif expected is int:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ActionError(f"« {name} » doit être un entier.")
            value = int(value)
        elif not isinstance(value, expected):
            raise ActionError(f"« {name} » doit être de type {expected.__name__}.")
        clean[name] = value

    _check_ranges(kind, clean)
    return Action(kind=kind, args=clean)


def _check_ranges(kind: str, args: dict[str, Any]) -> None:
    for key, value in args.items():
        if isinstance(value, str) and len(value) > MAX_TEXT:
            raise ActionError(f"« {key} » dépasse {MAX_TEXT} caractères.")
    if kind == "wait" and not 0 <= args["seconds"] <= 30:
        raise ActionError("La durée d'attente doit être entre 0 et 30 secondes.")
    if kind in {"click", "double_click"}:
        if args["x"] < 0 or args["y"] < 0:
            raise ActionError("Les coordonnées doivent être positives.")
        if args.get("button", "left") not in {"left", "right", "middle"}:
            raise ActionError("Bouton de souris inconnu (left, right ou middle).")
    if kind == "hotkey":
        keys = args["keys"]
        if not 1 <= len(keys) <= 4 or not all(isinstance(k, str) and k for k in keys):
            raise ActionError("Un raccourci contient entre 1 et 4 touches (chaînes non vides).")
    if kind == "send_message" and not args["text"].strip():
        raise ActionError("Le message ne peut pas être vide.")
