"""
Gestion des fichiers, limitée aux dossiers autorisés dans les paramètres.

* La suppression envoie dans la Corbeille (jamais de suppression définitive).
* Chaque opération est vérifiée sur le disque après exécution.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from .logger import get_logger
from .security import check_path

log = get_logger("files")

MAX_SEARCH_RESULTS = 50


def create_folder(path: str, roots: list[str]) -> tuple[bool, str]:
    target = check_path(path, roots)
    target.mkdir(parents=True, exist_ok=True)
    ok = target.is_dir()
    return ok, f"Dossier créé : {target}" if ok else f"Création échouée : {target}"


def move(src: str, dst: str, roots: list[str]) -> tuple[bool, str]:
    source = check_path(src, roots)
    dest = check_path(dst, roots)
    if not source.exists():
        return False, f"Source introuvable : {source}"
    if dest.exists():
        return False, f"La destination existe déjà : {dest}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(source), str(dest))
    ok = dest.exists() and not source.exists()
    return ok, f"Déplacé vers {dest}" if ok else "Déplacement non vérifié"


def rename(path: str, new_name: str, roots: list[str]) -> tuple[bool, str]:
    if any(sep in new_name for sep in ("/", "\\")) or new_name in {"", ".", ".."}:
        return False, "Le nouveau nom ne doit pas contenir de séparateur de dossier."
    source = check_path(path, roots)
    if not source.exists():
        return False, f"Élément introuvable : {source}"
    dest = source.with_name(new_name)
    check_path(str(dest), roots)
    if dest.exists():
        return False, f"Un élément « {new_name} » existe déjà."
    source.rename(dest)
    ok = dest.exists() and not source.exists()
    return ok, f"Renommé en {dest.name}" if ok else "Renommage non vérifié"


def search(query: str, roots: list[str], root: str | None = None) -> tuple[bool, str]:
    """Recherche par nom (sous-chaîne, sans casse) dans les dossiers autorisés."""
    needle = query.strip().lower()
    if not needle:
        return False, "Requête vide."
    starts = [check_path(root, roots)] if root else [Path(r).expanduser() for r in roots]
    hits: list[str] = []
    for start in starts:
        if not start.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(start):
            for name in dirnames + filenames:
                if needle in name.lower():
                    hits.append(os.path.join(dirpath, name))
                    if len(hits) >= MAX_SEARCH_RESULTS:
                        break
            if len(hits) >= MAX_SEARCH_RESULTS:
                break
    if not hits:
        return True, f"Aucun élément contenant « {query} »."
    listing = "\n".join(hits)
    return True, f"{len(hits)} résultat(s) :\n{listing}"


def delete_to_recycle_bin(path: str, roots: list[str]) -> tuple[bool, str]:
    target = check_path(path, roots)
    if not target.exists():
        return False, f"Élément introuvable : {target}"
    try:
        from send2trash import send2trash  # type: ignore
    except Exception as exc:  # noqa: BLE001
        return False, f"Suppression refusée : send2trash indisponible ({exc}). Rien n'a été supprimé."
    send2trash(str(target))
    ok = not target.exists()
    return ok, f"Envoyé à la Corbeille : {target}" if ok else "Suppression non vérifiée"
