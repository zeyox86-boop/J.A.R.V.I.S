"""
Commandes directes : des phrases courantes exécutées tout de suite, sans IA.

« ouvre Chrome », « monte le son », « cherche la météo sur Google », « écris bonjour »…
Elles ne demandent pas Ollama et ne font que ce que la phrase dit. Tout ce qui
n'est pas reconnu ici est laissé à l'agent (planner) ou au chat.

Les mêmes règles de sécurité que l'agent s'appliquent (security.py) : pas de
terminal, pas de saisie dans une fenêtre de mot de passe, confirmation avant de
fermer une fenêtre.
"""
from __future__ import annotations

import os
import re
import sys
import unicodedata
import webbrowser
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable
from urllib.parse import quote_plus

from . import apps, files
from .actions import Action
from .config import load_settings
from .desktop import Desktop
from .security import (PolicyError, SENSITIVE_WINDOW_WORDS, TERMINAL_WINDOW_WORDS,
                       check_window_title)
from .vision import PlatformError, active_window_title, capture, find_window

Outcome = tuple[bool, str]


@dataclass(frozen=True)
class QuickCommand:
    label: str                               # ce qui va être fait, en clair
    run: Callable[[Desktop], Outcome]
    needs_pc: bool = True                    # exige le mode « Contrôle PC »
    confirm: str = ""                        # question à poser avant d'exécuter


SITES = {
    "youtube": "https://www.youtube.com", "google": "https://www.google.com",
    "gmail": "https://mail.google.com", "netflix": "https://www.netflix.com",
    "twitch": "https://www.twitch.tv", "wikipedia": "https://fr.wikipedia.org",
    "github": "https://github.com", "google maps": "https://maps.google.com",
}
FOLDERS = {
    "telechargements": "Downloads", "documents": "Documents", "bureau": "Desktop",
    "images": "Pictures", "musique": "Music", "videos": "Videos",
}
_OPEN = r"(?:ouvre|ouvrir|ouvre-moi|lance|lancer|demarre|demarrer)"
_PREFIX = re.compile(
    r"^\s*(?:(?:ok|hey|dis|salut)[\s,]+)?(?:jarvis[\s,]+)?"
    r"(?:(?:s'il te plait|s'il vous plait|stp|svp)[\s,]+)?"
    r"(?:(?:est-ce que )?(?:tu peux|peux-tu|peux tu|tu pourrais|pourrais-tu|pouvez-vous)\s+)?")
_SUFFIX = re.compile(r"(?:[\s,]+(?:s'il te plait|s'il vous plait|stp|svp|merci|jarvis))*[\s.!?…]*$")
_ACTION_START = re.compile(
    r"^(?:ouvr\w*|ferm\w*|lanc\w*|demarr\w*|cliqu\w*|ecri\w*|tape\w*|envoi\w*|envoy\w*|cherche\w*|"
    r"recherche\w*|cre[ee]\w*|deplace\w*|renomm\w*|supprim\w*|copie\w*|colle\w*|mets|va sur|"
    r"appuie|selectionne\w*|reduis|agrandis|telecharge\w*)\b")


def _fold(text: str) -> str:
    """Minuscules sans accents, de même longueur que l'original (les positions restent valables)."""
    out = []
    for ch in text.replace("’", "'"):
        base = unicodedata.normalize("NFD", ch)[0].lower()
        out.append(base[0] if base else ch)
    return "".join(out)


def _strip(text: str) -> tuple[str, str]:
    """(commande d'origine, version sans accents) sans « Jarvis », politesses ni ponctuation."""
    original = text.strip().replace("’", "'")
    folded = _fold(original)
    start = _PREFIX.match(folded).end()
    end = _SUFFIX.search(folded, start).start()
    return original[start:end], folded[start:end]


def is_action_request(text: str) -> bool:
    """La phrase demande-t-elle d'agir sur le PC ? (sinon : question pour le chat)."""
    folded = _strip(text)[1]
    if re.match(r"(?:ecri|cree)\w*(?:[- ]moi)? (?:un|une) (?!dossier|fichier)", folded):
        return False        # « écris-moi un poème » est une demande pour le chat
    return bool(_ACTION_START.match(folded))


# ------------------------------------------------------------------ exécutants
def _keys(label: str, done: str, *keys: str, times: int = 1) -> QuickCommand:
    def run(desktop: Desktop) -> Outcome:
        for _ in range(times):
            if len(keys) == 1:
                desktop.press(keys[0])
            else:
                desktop.hotkey(list(keys))
        return True, done
    return QuickCommand(label, run)


def _guard_focus(kind: str) -> None:
    """Refuse de taper dans JARVIS lui-même, un terminal ou une fenêtre de mot de passe."""
    title = active_window_title()
    if "j.a.r.v.i.s" in title.lower():
        raise PolicyError("Le curseur est dans ma propre fenêtre. Cliquez d'abord là où je dois écrire, "
                          "puis appelez-moi avec « Jarvis ».")
    check_window_title(title, Action(kind=kind))


def _input(label: str, done: str, kind: str, act: Callable[[Desktop], None]) -> QuickCommand:
    def run(desktop: Desktop) -> Outcome:
        _guard_focus(kind)
        act(desktop)
        return True, done
    return QuickCommand(label, run)


def _web(label: str, url: str) -> QuickCommand:
    def run(_desktop: Desktop) -> Outcome:
        ok = bool(webbrowser.open(url, new=2))
        return ok, f"{label} : ouvert dans votre navigateur." if ok else "Aucun navigateur n'a pu être lancé."
    return QuickCommand(label, run)


def _folder(name: str, sub: str) -> QuickCommand:
    def run(_desktop: Desktop) -> Outcome:
        path = Path.home() / sub
        if not path.is_dir():
            return False, f"Dossier introuvable : {path}"
        if sys.platform != "win32":
            raise PlatformError("Ouverture des dossiers disponible uniquement sous Windows.")
        os.startfile(str(path))  # type: ignore[attr-defined]  # noqa: S606
        return True, f"J'ouvre le dossier {name}."
    return QuickCommand(f"Ouvrir le dossier {name}", run)


def _screenshot(desktop: Desktop) -> Outcome:
    desktop.estop.raise_if_set()
    image = capture()
    folder = Path.home() / "Pictures" / "JARVIS"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"capture_{datetime.now():%Y%m%d_%H%M%S}.png"
    image.save(target)
    return target.is_file(), f"Capture enregistrée dans Images, dossier JARVIS : {target.name}"


def _open_app(name: str) -> QuickCommand:
    def run(desktop: Desktop) -> Outcome:
        lowered = name.lower()
        if any(w in lowered for w in TERMINAL_WINDOW_WORDS + SENSITIVE_WINDOW_WORDS):
            raise PolicyError(f"L'application « {name} » est interdite à JARVIS.")
        ok, detail = apps.open_application(desktop, name, load_settings().action_timeout_s)
        return ok, f"{name} est ouvert." if ok else detail
    return QuickCommand(f"Ouvrir {name}", run)


def _close(name: str) -> QuickCommand:
    def run(desktop: Desktop) -> Outcome:
        win = find_window(name)
        if win is None:
            return False, f"Je ne trouve aucune fenêtre « {name} »."
        if "j.a.r.v.i.s" in win.title.lower():
            return False, "Pour me fermer, utilisez la croix de ma fenêtre."
        ok = desktop.close_window(name)
        return ok, f"Fermeture de {name} demandée." if ok else f"Impossible de fermer {name}."
    return QuickCommand(f"Fermer {name}", run, confirm=f"FERMER la fenêtre « {name} »")


def _new_folder(name: str, sub: str) -> QuickCommand:
    def run(desktop: Desktop) -> Outcome:
        desktop.estop.raise_if_set()
        return files.create_folder(str(Path.home() / sub / name), load_settings().allowed_file_roots)
    return QuickCommand(f"Créer le dossier {name}", run)


# ------------------------------------------------------------------ analyse
def parse(text: str) -> QuickCommand | None:
    """Commande directe reconnue dans ``text``, ou None."""
    original, t = _strip(text)
    if not t:
        return None

    def part(match: re.Match, group: str) -> str:
        return original[match.start(group):match.end(group)].strip(" \"«»")

    def full(pattern: str) -> re.Match | None:
        return re.fullmatch(pattern, t)

    if full(r"(?:quelle heure est[- ]il|il est quelle heure|donne(?:-| )moi l'heure)"):
        return QuickCommand("Heure", lambda _d: (True, f"Il est {datetime.now():%H:%M}."), needs_pc=False)
    if full(r"(?:quel jour (?:sommes[- ]nous|on est)|on est quel jour|quelle est la date)(?: aujourd'hui)?"):
        return QuickCommand("Date", lambda _d: (True, f"Nous sommes le {datetime.now():%d/%m/%Y}."),
                            needs_pc=False)

    if full(r"(?:monte|monter|augmente|augmenter) (?:le )?(?:son|volume)"):
        return _keys("Monter le volume", "Volume augmenté.", "volumeup", times=5)
    if full(r"(?:baisse|baisser|diminue|diminuer) (?:le )?(?:son|volume)"):
        return _keys("Baisser le volume", "Volume baissé.", "volumedown", times=5)
    if full(r"(?:coupe|couper|remets|remettre|reactive) (?:le )?(?:son|volume)"):
        return _keys("Couper ou remettre le son", "Son basculé.", "volumemute")
    if full(r"(?:mets (?:en )?pause|pause|lecture|play|mets play|reprends (?=la ))(?: ?(?:la )?(?:musique|video|chanson))?"):
        return _keys("Lecture / pause", "C'est fait.", "playpause")
    if full(r"(?:(?:mets )?(?:la )?)?(?:musique|chanson|piste|video) suivante"):
        return _keys("Piste suivante", "Piste suivante.", "nexttrack")
    if full(r"(?:(?:mets )?(?:la )?)?(?:musique|chanson|piste|video) precedente"):
        return _keys("Piste précédente", "Piste précédente.", "prevtrack")

    if full(r"(?:prends|prendre|fais|faire) (?:une )?capture(?: d'ecran)?"):
        return QuickCommand("Capture d'écran", _screenshot)
    if full(r"(?:affiche|montre)(?:-moi)? le bureau|reduis (?:tout|toutes les fenetres)"):
        return _keys("Afficher le bureau", "Voici le bureau.", "win", "d")

    m = full(r"(?:ecris|ecrire|tape|taper) (?P<x>.+)")
    if m and not re.match(r"(?:moi\b|un\b|une\b)|.*\b(?:et|puis) (?:appuie|envoie|ferme|ouvre|enregistre)\b",
                          m.group("x")):
        words = part(m, "x")
        return _input(f"Écrire « {words} »", "C'est écrit.", "type_text", lambda d: d.type_text(words))
    if full(r"appuie sur (?:la touche )?entree"):
        return _input("Appuyer sur Entrée", "Validé.", "press_key", lambda d: d.press("enter"))
    for pattern, label, keys in (
            (r"copie(?: ca| la selection)?", "Copier", ["ctrl", "c"]),
            (r"colle(?: ca)?", "Coller", ["ctrl", "v"]),
            (r"selectionne tout", "Tout sélectionner", ["ctrl", "a"]),
            (r"annule ca", "Annuler", ["ctrl", "z"]),
            (r"enregistre(?: le fichier| le document)?|sauvegarde", "Enregistrer", ["ctrl", "s"])):
        if full(pattern):
            return _input(label, "C'est fait.", "hotkey", lambda d, k=keys: d.hotkey(list(k)))

    m = (full(r"(?:cherche|recherche)(?:-moi)? (?P<q>.+) sur (?P<s>google|youtube)")
         or full(r"(?:cherche|recherche)(?:-moi)? sur (?P<s>google|youtube) (?P<q>.+)"))
    if m:
        query, site = part(m, "q"), m.group("s")
        base = ("https://www.youtube.com/results?search_query=" if site == "youtube"
                else "https://www.google.com/search?q=")
        return _web(f"Recherche « {query} » sur {site.capitalize()}", base + quote_plus(query))

    m = full(r"(?:cree|creer|fais|faire) (?:un )?(?:nouveau )?dossier (?:appele |nomme )?(?P<n>[^/\\]+?)"
             r"(?: (?:sur le|dans le|dans mes|dans les) (?P<w>bureau|documents|telechargements))?")
    if m:
        name = part(m, "n")
        if name not in {".", ".."} and not re.search(r'[<>:"|?*]', name):
            return _new_folder(name, FOLDERS[m.group("w") or "bureau"])

    m = full(_OPEN + r" (?:le dossier |mes |les |le |la )?(?P<f>telechargements|documents|bureau|images|musique|videos)")
    if m:
        return _folder(part(m, "f"), FOLDERS[m.group("f")])
    m = full(rf"(?:{_OPEN}|va sur) (?:le site (?:de )?)?(?P<s>{'|'.join(SITES)})")
    if m:
        return _web(m.group("s").title(), SITES[m.group("s")])

    # phrases composées (« ouvre X et écris… ») : laissées à l'agent
    if re.search(r"\b(?:et|puis|ensuite)\b|,", t):
        return None
    m = full(r"(?:ferme|fermer) (?:la fenetre (?:de |du )?|l'application |le |la |l')?(?P<a>[^,]+)")
    if m and len(m.group("a").split()) <= 3 and m.group("a") not in {"tout", "fenetre", "porte"}:
        return _close(part(m, "a"))
    m = full(_OPEN + r" (?:l'application |le logiciel |le |la |l')?(?P<a>.+)")
    if m and len(m.group("a").split()) <= 3 and not re.match(
            r"(?:un|une|mon|ma|ce|cette)\b|.*\b(?:fichier|dossier|site|page|mail)\b", m.group("a")):
        return _open_app(part(m, "a"))
    return None
