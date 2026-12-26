"""Câblage du contrôle du PC dans la fenêtre (offscreen) : consentement, arrêt, routage."""
from PySide6.QtWidgets import QApplication, QMessageBox


def _window(tmp_path):
    QApplication.instance() or QApplication([])
    from config.settings import SettingsManager
    from security.secrets import SecretStore
    from memory.database import MemoryStore
    from actions.registry import ActionManager
    from interface.main_window import MainWindow
    settings = SettingsManager(tmp_path / "s.json")
    settings.update(auto_detect_local=False)
    mem = MemoryStore(tmp_path / "m.db")
    secrets = SecretStore()
    secrets.backend = "none"
    return MainWindow(settings, secrets, mem, ActionManager(memory=mem), "prompt"), mem


def test_pc_mode_off_by_default_and_refused_without_consent(tmp_path, monkeypatch):
    win, mem = _window(tmp_path)
    try:
        assert win.chat.pc_toggle.isChecked() is False
        monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.No))
        win.chat.pc_toggle.setChecked(True)          # user clicks, then refuses the consent
        assert win.chat.pc_toggle.isChecked() is False
        assert win.pc.status is None                 # engine never started
    finally:
        win.close()
        mem.close()


def test_emergency_button_is_safe_without_engine(tmp_path):
    win, mem = _window(tmp_path)
    try:
        assert win.chat.estop_btn.isEnabled()
        win.chat.estop_btn.click()                   # must not raise with no engine running
        assert "ARRÊT D'URGENCE" in win.chat.view.toPlainText()
    finally:
        win.close()
        mem.close()


def test_message_is_routed_to_pc_when_mode_on(tmp_path):
    win, mem = _window(tmp_path)
    routed = []
    try:
        win.pc.run = lambda text: routed.append(text) or True   # no real desktop in tests
        win.chat.pc_toggle.blockSignals(True)
        win.chat.pc_toggle.setChecked(True)
        win.chat.pc_toggle.blockSignals(False)
        win.send_message("ouvre le Bloc-notes et écris bonjour")   # phrase composée : agent
        assert routed == ["ouvre le Bloc-notes et écris bonjour"]
        assert win.chat.send_btn.isEnabled() is False  # busy while the PC run is in progress
    finally:
        win.chat.set_busy(False)
        win.close()
        mem.close()


def test_pc_mode_not_restored_without_consent(tmp_path):
    win, mem = _window(tmp_path)
    try:
        win.settings.update(pc_control_enabled=True, pc_control_consented=False)
        win._restore_pc_mode()
        assert win.chat.pc_toggle.isChecked() is False
        assert win.pc.status is None
    finally:
        win.close()
        mem.close()
