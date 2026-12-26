"""Smoke test of the CustomTkinter window on a live display (skipped without one)."""
import os
import sys

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform == "linux" and not os.environ.get("DISPLAY"), reason="needs a display")


def test_window_builds_and_shows_real_status():
    try:
        import customtkinter
        customtkinter.CTk
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"customtkinter unavailable: {exc}")
    from jarvis_agent.gui import AgentWindow

    app = AgentWindow()
    try:
        for _ in range(10):
            app.update()
        app._boot()
        text = app.status_box.get("1.0", "end")
        assert "Plateforme" in text and "Ollama" in text and "Modèle" in text
        assert "Voix tts" in text
        assert app.runtime is not None
        assert app.runtime.status.ready is False or sys.platform == "win32"
    finally:
        if app.runtime is not None:
            from jarvis_agent.app import shutdown
            shutdown(app.runtime)
        app.destroy()
