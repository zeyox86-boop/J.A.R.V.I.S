"""
Real mouse/keyboard tests on a live display (Xvfb on Linux, the Windows desktop on Windows).
Skipped automatically when no display or no pyautogui is available.
"""
import os
import sys
import time

import pytest

from jarvis_agent.desktop import Desktop
from jarvis_agent.estop import EmergencyStop, EmergencyStopped
from jarvis_agent.vision import capture, change_ratio

pytestmark = pytest.mark.skipif(
    sys.platform not in ("win32", "linux") or (sys.platform == "linux" and not os.environ.get("DISPLAY")),
    reason="needs a graphical display")


def _tk_window():
    import tkinter as tk
    root = tk.Tk()
    root.geometry("+0+0")
    root.overrideredirect(True)
    clicked = {"n": 0}
    label = tk.Label(root, text="avant", width=30, height=6, bg="white")
    label.pack()
    button = tk.Button(root, text="Cliquez", width=20, height=3,
                       command=lambda: clicked.__setitem__("n", clicked["n"] + 1))
    button.pack()
    for _ in range(5):
        root.update()
        time.sleep(0.05)
    return root, button, label, clicked


def test_real_mouse_click_reaches_button():
    try:
        import pyautogui
        pyautogui.size()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"pyautogui unavailable: {exc}")
    root, button, _label, clicked = _tk_window()
    try:
        x = button.winfo_rootx() + button.winfo_width() // 2
        y = button.winfo_rooty() + button.winfo_height() // 2
        desktop = Desktop(EmergencyStop(), pause_s=0.05)
        desktop.click(x, y)
        for _ in range(10):
            root.update()
            time.sleep(0.02)
        assert clicked["n"] == 1, "the click did not reach the Tk button"
    finally:
        root.destroy()


def test_screen_change_is_measured_on_real_capture():
    try:
        before = capture()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"screen capture unavailable: {exc}")
    root, _button, label, _clicked = _tk_window()
    try:
        label.configure(bg="black", text="après")
        for _ in range(5):
            root.update()
            time.sleep(0.05)
        after = capture()
        ratio = change_ratio(before, after)
        assert ratio > 0.002, f"visible change not detected ({ratio:.4f})"
    finally:
        root.destroy()


def test_emergency_stop_blocks_input_before_it_happens():
    estop = EmergencyStop()
    desktop = Desktop(estop)
    estop.trigger("test")
    with pytest.raises(EmergencyStopped):
        desktop.click(1, 1)
    with pytest.raises(EmergencyStopped):
        desktop.type_text("ne doit pas être écrit")
