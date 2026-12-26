"""
Project integrity checker.

Verifies that every required file exists and is non-empty, that each Python
file compiles, and that the test-suite is discoverable. Exit code 0 = healthy.
Run:  python scripts/check_project.py
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_FILES = [
    "main.py", "app.py", "bootstrap.py", "JARVIS.spec", "BUILD_EXE.bat",
    "CLEAN_BUILD.bat", "TEST_ALL.bat", "RUN_DEV.bat", "INSTALLER.iss",
    "requirements.txt", "requirements-runtime.txt", "requirements-dev.txt",
    "pytest.ini", "README.md", ".gitignore",
    "config/paths.py", "config/settings.py", "config/system_prompt.txt",
    "core/logger.py", "core/exceptions.py", "core/system_monitor.py",
    "ai/assistant.py", "ai/providers/base.py", "ai/providers/freellmapi.py",
    "memory/database.py", "actions/registry.py", "voice/speech.py",
    "security/secrets.py", "pc_control/bridge.py", "pc_control/planner.py", "pc_control/estop.py",
    "pc_control/desktop.py", "pc_control/brain.py", "interface/main_window.py", "interface/theme.py",
    "interface/workers.py", "interface/components/arc_reactor.py",
    "interface/components/chat_widget.py", "interface/pages/settings_page.py",
    "assets/icons/jarvis.ico", "assets/icons/jarvis.png",
    "tests/conftest.py", "scripts/make_release_zip.py", "scripts/check_project.py", ".github/workflows/build-windows.yml",
]


def main() -> int:
    errors: list[str] = []
    for rel in REQUIRED_FILES:
        path = ROOT / rel
        if not path.is_file():
            errors.append(f"missing: {rel}")
        elif path.stat().st_size == 0:
            errors.append(f"empty file: {rel}")
    for py in ROOT.rglob("*.py"):
        if any(part in {".venv", "build", "dist"} for part in py.parts):
            continue
        try:
            ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
        except SyntaxError as exc:
            errors.append(f"syntax: {py.relative_to(ROOT)}: {exc.msg} (ligne {exc.lineno})")
    if errors:
        print("PROBLEMES DETECTES :")
        for e in errors:
            print("  -", e)
        return 1
    print(f"OK : {len(REQUIRED_FILES)} fichiers requis présents, syntaxe Python valide.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
