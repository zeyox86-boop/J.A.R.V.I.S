"""
J.A.R.V.I.S. AI - Settings page
===============================

Configuration of FreeLLMAPI (URL, model, timeouts), voice, memory, actions,
and the secure API-key section. The key is written to the OS credential store
and only ever displayed masked.
"""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from config import paths
from config.settings import SettingsManager
from core.exceptions import ConfigError, SecurityError
from core.logger import get_logger
from security.secrets import SecretStore

log = get_logger("ui.settings")


class SettingsPage(QWidget):
    settings_saved = Signal()
    key_changed = Signal()
    test_requested = Signal()

    def __init__(self, settings: SettingsManager, secrets: SecretStore, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.secrets = secrets

        root = QVBoxLayout(self)

        # ---------------- FreeLLMAPI ----------------
        api_box = QGroupBox("FreeLLMAPI")
        api_form = QFormLayout(api_box)
        self.base_url = QLineEdit()
        self.base_url.setPlaceholderText("http://localhost:3001/v1")
        self.model = QLineEdit()
        self.model.setPlaceholderText("auto")
        self.timeout = QSpinBox()
        self.timeout.setRange(5, 600)
        self.timeout.setSuffix(" s")
        self.retries = QSpinBox()
        self.retries.setRange(0, 5)
        self.temperature = QDoubleSpinBox()
        self.temperature.setRange(0.0, 2.0)
        self.temperature.setSingleStep(0.1)
        self.max_tokens = QSpinBox()
        self.max_tokens.setRange(1, 32768)
        self.stream = QCheckBox("Réponses en streaming (SSE)")
        api_form.addRow("URL de base", self.base_url)
        api_form.addRow("Modèle", self.model)
        api_form.addRow("Délai maximum", self.timeout)
        api_form.addRow("Tentatives", self.retries)
        api_form.addRow("Température", self.temperature)
        api_form.addRow("Tokens max", self.max_tokens)
        api_form.addRow("", self.stream)

        # ---------------- Secure key ----------------
        key_box = QGroupBox("Clé API (stockage sécurisé)")
        key_layout = QVBoxLayout(key_box)
        self.key_status = QLabel()
        self.key_status.setProperty("role", "dim")
        self.key_input = QLineEdit()
        self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_input.setPlaceholderText("freellmapi-… (clé unifiée du tableau de bord)")
        key_row = QHBoxLayout()
        self.save_key_btn = QPushButton("Enregistrer la clé")
        self.delete_key_btn = QPushButton("Supprimer")
        self.delete_key_btn.setProperty("role", "danger")
        self.test_btn = QPushButton("Tester la connexion")
        key_row.addWidget(self.save_key_btn)
        key_row.addWidget(self.delete_key_btn)
        key_row.addWidget(self.test_btn)
        key_layout.addWidget(self.key_status)
        key_layout.addWidget(self.key_input)
        key_layout.addLayout(key_row)
        self.backend_label = QLabel(f"Coffre : {self.secrets.describe_backend()}")
        self.backend_label.setProperty("role", "dim")
        key_layout.addWidget(self.backend_label)

        # ---------------- Behaviour ----------------
        beh_box = QGroupBox("Comportement")
        beh_form = QFormLayout(beh_box)
        self.language = QComboBox()
        self.language.addItems(["fr-FR", "en-US"])
        self.voice_enabled = QCheckBox("Activer la voix (synthèse à chaque réponse)")
        self.tts_rate = QSpinBox()
        self.tts_rate.setRange(50, 400)
        self.memory_enabled = QCheckBox("Mémoire de conversation persistante")
        self.memory_ctx = QSpinBox()
        self.memory_ctx.setRange(0, 100)
        self.confirm_sensitive = QCheckBox("Confirmer les actions sensibles")
        self.reactor_anim = QCheckBox("Animation du réacteur")
        beh_form.addRow("Langue", self.language)
        beh_form.addRow("", self.voice_enabled)
        beh_form.addRow("Vitesse de voix", self.tts_rate)
        beh_form.addRow("", self.memory_enabled)
        beh_form.addRow("Messages de contexte", self.memory_ctx)
        beh_form.addRow("", self.confirm_sensitive)
        beh_form.addRow("", self.reactor_anim)

        # ---------------- Paths ----------------
        path_box = QGroupBox("Emplacements")
        path_layout = QVBoxLayout(path_box)
        path_layout.addWidget(QLabel(f"Configuration : {paths.get_config_dir()}"))
        path_layout.addWidget(QLabel(f"Données (mémoire) : {paths.get_data_dir()}"))
        path_layout.addWidget(QLabel(f"Journaux : {paths.get_logs_dir()}"))
        path_layout.addWidget(QLabel("Prompt système : config/system_prompt.txt (modifiable à chaud)"))

        self.save_btn = QPushButton("Enregistrer les paramètres")
        self.save_btn.clicked.connect(self.save)
        self.reset_btn = QPushButton("Rétablir les valeurs par défaut")
        self.reset_btn.clicked.connect(self.reset_defaults)
        bottom = QHBoxLayout()
        bottom.addWidget(self.reset_btn)
        bottom.addStretch(1)
        bottom.addWidget(self.save_btn)

        root.addWidget(api_box)
        root.addWidget(key_box)
        root.addWidget(beh_box)
        root.addWidget(path_box)
        root.addStretch(1)
        root.addLayout(bottom)

        self.save_key_btn.clicked.connect(self.save_key)
        self.delete_key_btn.clicked.connect(self.delete_key)
        self.test_btn.clicked.connect(self.test_requested.emit)

        self.load_from_settings()
        self.refresh_key_status()

    # ------------------------------------------------------------------
    def load_from_settings(self) -> None:
        s = self.settings.settings
        self.base_url.setText(s.api_base_url)
        self.model.setText(s.api_model)
        self.timeout.setValue(s.api_timeout_s)
        self.retries.setValue(s.api_max_retries)
        self.temperature.setValue(s.api_temperature)
        self.max_tokens.setValue(s.api_max_tokens)
        self.stream.setChecked(s.api_stream)
        self.language.setCurrentText(s.language)
        self.voice_enabled.setChecked(s.voice_enabled)
        self.tts_rate.setValue(s.voice_tts_rate)
        self.memory_enabled.setChecked(s.memory_enabled)
        self.memory_ctx.setValue(s.memory_context_messages)
        self.confirm_sensitive.setChecked(s.confirm_sensitive_actions)
        self.reactor_anim.setChecked(s.reactor_animation)

    def refresh_key_status(self) -> None:
        has = self.secrets.has_secret()
        masked = SecretStore.mask(self.secrets.get_secret()) if has else "(aucune clé)"
        self.key_status.setText(f"Clé enregistrée : {masked}" if has else
                                "Aucune clé enregistrée. Ajoutez votre clé FreeLLMAPI ci-dessous.")
        self.key_input.clear()

    def save(self) -> bool:
        try:
            self.settings.update(
                api_base_url=self.base_url.text().strip(),
                api_model=self.model.text().strip() or "auto",
                api_timeout_s=self.timeout.value(),
                api_max_retries=self.retries.value(),
                api_temperature=self.temperature.value(),
                api_max_tokens=self.max_tokens.value(),
                api_stream=self.stream.isChecked(),
                language=self.language.currentText(),
                voice_enabled=self.voice_enabled.isChecked(),
                voice_tts_rate=self.tts_rate.value(),
                memory_enabled=self.memory_enabled.isChecked(),
                memory_context_messages=self.memory_ctx.value(),
                confirm_sensitive_actions=self.confirm_sensitive.isChecked(),
                reactor_animation=self.reactor_anim.isChecked(),
            )
        except ConfigError as exc:
            QMessageBox.warning(self, "Paramètres invalides", str(exc))
            return False
        log.info("Settings saved.")
        self.settings_saved.emit()
        return True

    def reset_defaults(self) -> None:
        from config.settings import AppSettings
        self.settings.settings = AppSettings()
        self.settings.save()
        self.load_from_settings()
        self.settings_saved.emit()

    def save_key(self) -> None:
        value = self.key_input.text().strip()
        if not value:
            QMessageBox.information(self, "Clé API", "Saisissez une clé avant d'enregistrer.")
            return
        try:
            self.secrets.store_secret(value)
        except SecurityError as exc:
            QMessageBox.critical(self, "Stockage sécurisé", str(exc))
            return
        self.refresh_key_status()
        self.key_changed.emit()

    def delete_key(self) -> None:
        answer = QMessageBox.question(self, "Supprimer la clé",
                                      "Supprimer la clé FreeLLMAPI enregistrée ?")
        if answer == QMessageBox.StandardButton.Yes:
            self.secrets.delete_secret()
            self.refresh_key_status()
            self.key_changed.emit()
