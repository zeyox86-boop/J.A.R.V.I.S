"""
J.A.R.V.I.S. AI - Path management
=================================

Resolves all filesystem locations in a way that works from:
  * The development source tree (running ``python main.py``)
  * A PyInstaller one-folder bundle (``dist/JARVIS/JARVIS.exe``)
  * An installed copy under Program Files / user directory

The key rule (PROJECT SPEC PART 15):
  * Read-only resources  -> bundled with the app
  * User configuration   -> AppData / home, NOT the temp PyInstaller dir
  * User data (memory)   -> AppData / home, persisted across runs
  * Logs                 -> AppData / home, with rotation

On Windows the persistent roots are ``%LOCALAPPDATA%/JARVIS_AI``.
On other platforms we fall back to ``~/.jarvis_ai``.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


# --------------------------------------------------------------------------
# Base / bundled directory detection
# --------------------------------------------------------------------------
def _is_frozen() -> bool:
    """True when running inside a PyInstaller bundle."""
    return getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS")


def get_app_dir() -> Path:
    """
    Directory containing the executable / entry script.

    * Frozen one-folder bundle : the folder that holds ``JARVIS.exe``
    * Frozen one-file bundle    : ``sys._MEIPASS``
    * Source tree               : the folder that holds ``main.py``
    """
    if getattr(sys, "frozen", False):
        # PyInstaller one-folder: the exe sits next to _internal
        return Path(sys.executable).resolve().parent
    # Running from source: <project>/main.py  -> project root
    return Path(__file__).resolve().parent.parent


def get_resource_root() -> Path:
    """
    Root that holds the read-only ``assets`` and ``config`` defaults.

    When frozen, PyInstaller copies these next to the executable (onedir)
    or into ``sys._MEIPASS`` (onefile). When running from source we use the
    project tree itself.
    """
    if _is_frozen():
        # onefile keeps resources at sys._MEIPASS; onedir keeps them beside exe
        candidate = Path(sys.executable).resolve().parent
        if (candidate / "assets").exists() or (candidate / "config").exists():
            return candidate
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def get_assets_dir() -> Path:
    return get_resource_root() / "assets"


def get_bundled_config_dir() -> Path:
    return get_resource_root() / "config"


# --------------------------------------------------------------------------
# Persistent (user) directories
# --------------------------------------------------------------------------
def _user_data_root() -> Path:
    if sys.platform.startswith("win"):
        local = os.environ.get("LOCALAPPDATA")
        if local:
            base = Path(local)
        else:
            base = Path.home() / "AppData" / "Local"
    else:
        base = Path.home() / ".jarvis_ai"
    root = base / "JARVIS_AI"
    return root


def get_config_dir() -> Path:
    """User-editable configuration (settings.json, credentials pointers)."""
    d = _user_data_root() / "config"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_data_dir() -> Path:
    """Persistent user data: SQLite memory, exports."""
    d = _user_data_root() / "data"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_logs_dir() -> Path:
    d = _user_data_root() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_memory_db_path() -> Path:
    return get_data_dir() / "jarvis_memory.db"


def get_settings_path() -> Path:
    return get_config_dir() / "settings.json"


def get_exports_dir() -> Path:
    d = get_data_dir() / "exports"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_icon_path() -> Path:
    """Locate jarvis.ico regardless of run mode."""
    bundled = get_assets_dir() / "icons" / "jarvis.ico"
    if bundled.exists():
        return bundled
    # Fallback: search the project tree
    for cand in (Path(__file__).resolve().parent.parent / "assets" / "icons",):
        if (cand / "jarvis.ico").exists():
            return cand / "jarvis.ico"
    return bundled


def ensure_dirs() -> None:
    """Create every persistent directory up front."""
    for fn in (get_config_dir, get_data_dir, get_logs_dir, get_exports_dir):
        fn()


if __name__ == "__main__":
    print("app_dir       :", get_app_dir())
    print("resource_root :", get_resource_root())
    print("assets        :", get_assets_dir())
    print("config        :", get_config_dir())
    print("data          :", get_data_dir())
    print("logs          :", get_logs_dir())
    print("memory_db     :", get_memory_db_path())
