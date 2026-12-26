import os

from core.system_monitor import SystemMonitor, format_value


def test_snapshot_values_are_real_or_none():
    mon = SystemMonitor()
    snap = mon.snapshot()
    for v in (snap.cpu_percent, snap.ram_percent, snap.disk_percent):
        assert v is None or 0.0 <= v <= 100.0
    assert snap.timestamp > 0


def test_format_value_none_is_NA():
    assert format_value(None) == "N/A"
    assert format_value(12.345, digits=1) == "12.3%"


def test_cpu_second_sample_available_on_linux():
    if not os.path.exists("/proc/stat"):
        return
    import time
    mon = SystemMonitor()
    mon.cpu.sample()
    time.sleep(0.5)  # CPU counters need elapsed time; None is correct without a delta
    value = mon.cpu.sample()
    assert value is not None and 0.0 <= value <= 100.0


def test_theme_and_reactor_import_and_render(qtbot=None):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from interface.components.arc_reactor import ArcReactorWidget
    w = ArcReactorWidget(animated=False)
    w.set_state("thinking")
    w.set_activity(55.0)
    assert w.state == "thinking"
    w.resize(300, 300)
    pix = w.grab()
    assert not pix.isNull() and pix.width() == 300


def test_main_window_builds_offscreen(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from config.settings import SettingsManager
    from security.secrets import SecretStore
    from memory.database import MemoryStore
    from actions.registry import ActionManager
    from interface.main_window import MainWindow
    settings = SettingsManager(tmp_path / "s.json")
    settings.update(auto_detect_local=False)  # no network probes during the test
    mem = MemoryStore(tmp_path / "m.db")
    secrets = SecretStore()
    secrets.backend = "none"
    win = MainWindow(settings, secrets, mem, ActionManager(memory=mem), "prompt")
    assert win.windowTitle().startswith("J.A.R.V.I.S.")
    assert win.pages.count() == 2          # HUD page + settings page
    assert win.settings_page.combo_provider.count() == 12
    win.close()
    mem.close()
