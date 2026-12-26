"""
Observation de l'écran.

* Capture réelle de l'écran (PIL ImageGrab).
* Liste réelle des fenêtres visibles et de la fenêtre active (API Windows user32).
* Mesure réelle des changements entre deux captures (pour vérifier qu'une action a eu un effet).

Sur un système autre que Windows, les fonctions de fenêtres lèvent PlatformError
au lieu de renvoyer des valeurs inventées.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageGrab, ImageStat


class PlatformError(RuntimeError):
    """Fonction disponible uniquement sous Windows."""


@dataclass(frozen=True)
class WindowInfo:
    hwnd: int
    title: str


def _require_windows() -> None:
    if sys.platform != "win32":
        raise PlatformError("Fonction de fenêtres disponible uniquement sous Windows.")


def _user32():
    import ctypes
    return ctypes.WinDLL("user32", use_last_error=True)


def capture(path: Path | None = None) -> Image.Image:
    """Capture tous les écrans. Si ``path`` est donné, l'image est aussi enregistrée."""
    image = ImageGrab.grab(all_screens=False)
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path)
    return image


def screen_size() -> tuple[int, int]:
    return ImageGrab.grab().size


def list_windows() -> list[WindowInfo]:
    """Fenêtres visibles avec un titre, dans l'ordre Z (la première est la plus haute)."""
    _require_windows()
    import ctypes
    from ctypes import wintypes

    user32 = _user32()
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    found: list[WindowInfo] = []

    def callback(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                if buf.value.strip():
                    found.append(WindowInfo(int(hwnd), buf.value))
        return True

    user32.EnumWindows(enum_proc(callback), 0)
    return found


def active_window_title() -> str:
    _require_windows()
    import ctypes

    user32 = _user32()
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def find_window(fragment: str) -> WindowInfo | None:
    """Première fenêtre dont le titre contient ``fragment`` (sans tenir compte de la casse)."""
    needle = fragment.strip().lower()
    if not needle:
        return None
    for win in list_windows():
        if needle in win.title.lower():
            return win
    return None


def change_ratio(before: Image.Image, after: Image.Image) -> float:
    """Part de l'image (0 à 1) qui a changé de façon visible entre deux captures."""
    size = (320, 200)
    a = before.convert("L").resize(size)
    b = after.convert("L").resize(size)
    diff = ImageChops.difference(a, b)
    histogram = diff.histogram()          # counts per grey level (0..255)
    changed = sum(histogram[25:])
    return changed / float(size[0] * size[1])


def mean_brightness(image: Image.Image) -> float:
    return ImageStat.Stat(image.convert("L")).mean[0]
