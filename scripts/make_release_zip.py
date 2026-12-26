"""
Creates JARVIS_AI_V5_RELEASE.zip next to the project folder.

Includes: source code, scripts, configuration, tests, documentation, assets,
requirements and the PyInstaller/Inno Setup definitions.
If dist\\JARVIS\\JARVIS.exe exists (Windows build), it is included too, along
with the installer from release\\ when present. Nothing is fabricated: missing
artefacts are simply not added and reported.
"""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT.parent / "JARVIS_AI_V5_RELEASE.zip"
EXCLUDE_DIRS = {".venv", "__pycache__", ".pytest_cache", "build", "dist", "release", ".git"}
EXCLUDE_SUFFIX = {".pyc", ".pyo", ".zip"}


def collect() -> list[Path]:
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        rel_parts = path.relative_to(ROOT).parts
        if any(p in EXCLUDE_DIRS for p in rel_parts):
            continue
        if path.is_file() and path.suffix not in EXCLUDE_SUFFIX:
            files.append(path)
    exe = ROOT / "dist" / "JARVIS"
    if exe.is_dir():
        files += [p for p in exe.rglob("*") if p.is_file()]
    setup = list((ROOT / "release").glob("JARVIS_Setup_*.exe"))
    files += setup
    return files


def main() -> int:
    files = collect()
    if OUT.exists():
        OUT.unlink()
    with zipfile.ZipFile(OUT, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        # Keep the expected folder structure, including empty runtime folders.
        for folder in sorted(ROOT.rglob("*")):
            if folder.is_dir() and not any(p in EXCLUDE_DIRS for p in folder.relative_to(ROOT).parts):
                zf.writestr((Path("JARVIS_AI_V5") / folder.relative_to(ROOT)).as_posix() + "/", "")
        for empty in ("build", "dist", "release"):
            zf.writestr(f"JARVIS_AI_V5/{empty}/", "")
        for path in sorted(set(files)):
            arc = Path("JARVIS_AI_V5") / path.relative_to(ROOT)
            zf.write(path, arc.as_posix())
    print(f"ZIP cree : {OUT} ({len(files)} fichiers, {OUT.stat().st_size // 1024} Ko)")
    exe_present = (ROOT / "dist" / "JARVIS" / "JARVIS.exe").exists()
    print("JARVIS.exe inclus :", "oui" if exe_present else "non (compilation Windows non exécutée)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
