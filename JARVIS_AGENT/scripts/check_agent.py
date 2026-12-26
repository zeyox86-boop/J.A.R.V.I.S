"""Vérifie que les fichiers du projet existent et que le code Python est valide (ast.parse)."""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQUIRED = [
    "install.bat", "start.bat", "TEST_AGENT.bat", "README.md", "requirements.txt",
    "requirements-voice.txt", "requirements-dev.txt", ".gitignore",
    "jarvis_agent/__init__.py", "jarvis_agent/__main__.py", "jarvis_agent/app.py",
    "jarvis_agent/config.py", "jarvis_agent/actions.py", "jarvis_agent/security.py",
    "jarvis_agent/estop.py", "jarvis_agent/logger.py", "jarvis_agent/vision.py",
    "jarvis_agent/desktop.py", "jarvis_agent/apps.py", "jarvis_agent/files.py",
    "jarvis_agent/messaging.py", "jarvis_agent/web.py", "jarvis_agent/ollama_client.py",
    "jarvis_agent/brain.py", "jarvis_agent/memory.py", "jarvis_agent/voice.py",
    "jarvis_agent/planner.py", "jarvis_agent/cli.py", "jarvis_agent/gui.py",
    "jarvis_agent/prompts/system_prompt_fr.txt",
]


def main() -> int:
    errors = []
    for rel in REQUIRED:
        path = ROOT / rel
        if not path.is_file():
            errors.append(f"manquant : {rel}")
        elif path.stat().st_size == 0:
            errors.append(f"fichier vide : {rel}")
    for py in ROOT.rglob("*.py"):
        if ".venv" in py.parts:
            continue
        try:
            ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
        except SyntaxError as exc:
            errors.append(f"syntaxe : {py.relative_to(ROOT)} ligne {exc.lineno}")
    if errors:
        print("ECHEC :")
        for e in errors:
            print("  -", e)
        return 1
    print(f"OK : {len(REQUIRED)} fichiers requis présents, syntaxe Python valide.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
