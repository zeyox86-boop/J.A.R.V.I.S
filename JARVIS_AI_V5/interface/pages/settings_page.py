"""
J.A.R.V.I.S. AI - Settings page
===============================

* FreeLLMAPI : URL, modèle, délais, détection automatique (conservé tel quel).
* Fournisseurs : une clé par fournisseur, stockée dans le coffre sécurisé,
  avec la source réelle affichée (coffre Windows, DPAPI ou variable d'environnement).
* Routage : fournisseur actif (automatique ou fixe) et bascule en cas d'erreur.
* Comportement et emplacements.

Keys are only ever displayed masked and are never written to settings.json.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGridLayout,
    QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
    QScrollArea, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ai.providers.registry import PROVIDERS, find_spec
from config import paths
from config.settings import AppSettings, SettingsManager
from core.exceptions import ConfigError, SecurityError
from core.logger import get_logger
from security.secrets import SecretStore

log = get_logger("ui.settings")

TONE_COLORS = {"ok": "#3cffa0", "warn": "#ffb000", "off": "#ff3c46"}


class SettingsPage(QWidget):
    settings_saved = Signal()
    key_changed = Signal(str)        # provider id whose key was stored or removed
    test_requested = Signal(str)     # provider id
    detect_requested = Signal()

    def __init__(self, settings: SettingsManager, secrets: SecretStore, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.secrets = secrets

        content = QWidget()
        content.setObjectName("settingsContent")
        content.setStyleSheet("QWidget#settingsContent { background-color: #050b14; }")
        root = QVBoxLayout(content)

        # ---------------- FreeLLMAPI (kept as before) ----------------
        api_box = QGroupBox("FreeLLMAPI")
        api_form = QFormLayout(api_box)
        self.base_url = QLineEdit()
        self.base_url.setPlaceholderText("http://127.0.0.1:31415/v1")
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
        self.detect_btn = QPushButton("Détecter automatiquement")
        self.detect_btn.clicked.connect(self.detect_requested.emit)
        api_form.addRow("URL de base", self.base_url)
        api_form.addRow("Modèle", self.model)
        api_form.addRow("Délai maximum", self.timeout)
        api_form.addRow("Tentatives", self.retries)
        api_form.addRow("Température", self.temperature)
        api_form.addRow("Tokens max", self.max_tokens)
        api_form.addRow("", self.stream)
        api_form.addRow("", self.detect_btn)
        root.addWidget(api_box)

        # ---------------- Providers ----------------
        prov_box = QGroupBox("Fournisseurs d'IA")
        prov_layout = QVBoxLayout(prov_box)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Fournisseur", "Statut", "Source de la clé", "Modèle", "Adresse"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setMinimumHeight(260)
        self.table.itemSelectionChanged.connect(self._on_row_selected)
        prov_layout.addWidget(self.table)

        form = QGridLayout()
        self.combo_provider = QComboBox()
        for spec in PROVIDERS:
            self.combo_provider.addItem(spec.label, spec.id)
        self.combo_provider.currentIndexChanged.connect(self._load_provider_fields)
        self.key_input = QLineEdit()
        self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_input.setPlaceholderText("Coller la clé API ici (jamais affichée en clair)")
        self.provider_model = QLineEdit()
        self.provider_model.setPlaceholderText("vide = premier modèle renvoyé par le fournisseur")
        self.provider_url = QLineEdit()
        self.key_hint = QLabel()
        self.key_hint.setProperty("role", "dim")
        self.key_hint.setWordWrap(True)
        form.addWidget(QLabel("Fournisseur"), 0, 0)
        form.addWidget(self.combo_provider, 0, 1)
        form.addWidget(QLabel("Clé API"), 1, 0)
        form.addWidget(self.key_input, 1, 1)
        form.addWidget(QLabel("Modèle"), 2, 0)
        form.addWidget(self.provider_model, 2, 1)
        form.addWidget(QLabel("Adresse (optionnel)"), 3, 0)
        form.addWidget(self.provider_url, 3, 1)
        form.addWidget(self.key_hint, 4, 0, 1, 2)
        prov_layout.addLayout(form)

        btn_row = QHBoxLayout()
        self.save_key_btn = QPushButton("Enregistrer la clé")
        self.save_key_btn.clicked.connect(self.save_key)
        self.delete_key_btn = QPushButton("Supprimer la clé")
        self.delete_key_btn.setProperty("role", "danger")
        self.delete_key_btn.clicked.connect(self.delete_key)
        self.save_provider_btn = QPushButton("Enregistrer modèle et adresse")
        self.save_provider_btn.clicked.connect(self.save_provider_fields)
        self.test_btn = QPushButton("Tester ce fournisseur")
        self.test_btn.clicked.connect(lambda: self.test_requested.emit(self.current_provider_id()))
        for b in (self.save_key_btn, self.delete_key_btn, self.save_provider_btn, self.test_btn):
            btn_row.addWidget(b)
        prov_layout.addLayout(btn_row)
        self.backend_label = QLabel(f"Coffre : {self.secrets.describe_backend()}")
        self.backend_label.setProperty("role", "dim")
        prov_layout.addWidget(self.backend_label)
        root.addWidget(prov_box)

        # ---------------- Routing ----------------
        route_box = QGroupBox("Routage")
        route_form = QFormLayout(route_box)
        self.combo_active = QComboBox()
        self.fallback_chk = QCheckBox("Basculer automatiquement vers un autre fournisseur en cas d'erreur")
        route_form.addRow("Fournisseur utilisé", self.combo_active)
        route_form.addRow("", self.fallback_chk)
        root.addWidget(route_box)

        # ---------------- Behaviour ----------------
        beh_box = QGroupBox("Comportement")
        beh_form = QFormLayout(beh_box)
        self.language = QComboBox()
        self.language.addItems(["fr-FR", "en-US"])
        self.voice_enabled = QCheckBox("Lecture vocale des réponses")
        self.tts_rate = QSpinBox()
        self.tts_rate.setRange(50, 400)
        self.memory_enabled = QCheckBox("Mémoire de conversation persistante")
        self.memory_ctx = QSpinBox()
        self.memory_ctx.setRange(0, 100)
        self.confirm_sensitive = QCheckBox("Confirmer les actions sensibles")
        self.reactor_anim = QCheckBox("Animation du réacteur")
        self.auto_detect = QCheckBox("Détecter FreeLLMAPI et Ollama au démarrage")
        beh_form.addRow("Langue", self.language)
        beh_form.addRow("", self.voice_enabled)
        beh_form.addRow("Vitesse de voix", self.tts_rate)
        beh_form.addRow("", self.memory_enabled)
        beh_form.addRow("Messages de contexte", self.memory_ctx)
        beh_form.addRow("", self.confirm_sensitive)
        beh_form.addRow("", self.reactor_anim)
        beh_form.addRow("", self.auto_detect)
        root.addWidget(beh_box)

        # ---------------- Paths ----------------
        path_box = QGroupBox("Emplacements")
        path_layout = QVBoxLayout(path_box)
        path_layout.addWidget(QLabel(f"Configuration : {paths.get_config_dir()}"))
        path_layout.addWidget(QLabel(f"Données (mémoire) : {paths.get_data_dir()}"))
        path_layout.addWidget(QLabel(f"Journaux : {paths.get_logs_dir()}"))
        path_layout.addWidget(QLabel("Prompt système : config/system_prompt.txt (modifiable à chaud)"))
        root.addWidget(path_box)
        root.addStretch(1)

        self.save_btn = QPushButton("Enregistrer les paramètres")
        self.save_btn.clicked.connect(self.save)
        self.reset_btn = QPushButton("Rétablir les valeurs par défaut")
        self.reset_btn.clicked.connect(self.reset_defaults)
        bottom = QHBoxLayout()
        bottom.addWidget(self.reset_btn)
        bottom.addStretch(1)
        bottom.addWidget(self.save_btn)
        root.addLayout(bottom)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        scroll.viewport().setStyleSheet("background-color: #050b14;")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        self.load_from_settings()
        self._update_key_hint()

    # ------------------------------------------------------------ helpers
    def current_provider_id(self) -> str:
        return self.combo_provider.currentData() or "freellmapi"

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
        self.auto_detect.setChecked(s.auto_detect_local)
        self.fallback_chk.setChecked(s.provider_fallback)
        self._select_combo_data(self.combo_active, s.active_provider)
        self._load_provider_fields()

    @staticmethod
    def _select_combo_data(combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        combo.setCurrentIndex(index if index >= 0 else 0)

    def set_provider_rows(self, rows: list[dict]) -> None:
        """rows: dicts with pid, label, status, tone, source, model, url (real values only)."""
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            first = QTableWidgetItem(row["label"])
            first.setData(Qt.ItemDataRole.UserRole, row["pid"])
            status = QTableWidgetItem(row["status"])
            status.setForeground(_color(TONE_COLORS.get(row["tone"], "#bfefff")))
            self.table.setItem(r, 0, first)
            self.table.setItem(r, 1, status)
            self.table.setItem(r, 2, QTableWidgetItem(row["source"] or "—"))
            self.table.setItem(r, 3, QTableWidgetItem(row["model"] or "premier modèle disponible"))
            self.table.setItem(r, 4, QTableWidgetItem(row["url"]))
        self._update_key_hint()

    def set_active_options(self, options: list[tuple[str, str]]) -> None:
        current = self.settings.settings.active_provider
        self.combo_active.blockSignals(True)
        self.combo_active.clear()
        for pid, label in options:
            self.combo_active.addItem(label, pid)
        self._select_combo_data(self.combo_active, current)
        self.combo_active.blockSignals(False)

    def _on_row_selected(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            return
        pid = self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        index = self.combo_provider.findData(pid)
        if index >= 0:
            self.combo_provider.setCurrentIndex(index)

    def _load_provider_fields(self) -> None:
        pid = self.current_provider_id()
        s = self.settings.settings
        spec = find_spec(pid)
        if pid == "freellmapi":
            self.provider_model.setText(s.api_model if s.api_model != "auto" else "")
            self.provider_url.setText(s.api_base_url)
        else:
            self.provider_model.setText(s.provider_models.get(pid, ""))
            self.provider_url.setText(s.provider_base_urls.get(pid, ""))
        self.provider_url.setPlaceholderText(spec.base_url if spec else "")
        self.key_input.clear()
        self._update_key_hint()

    def _update_key_hint(self) -> None:
        pid = self.current_provider_id()
        spec = find_spec(pid)
        if spec is None:
            self.key_hint.setText("")
            return
        if not spec.requires_key:
            self.key_hint.setText(f"{spec.label} ne nécessite pas de clé : le serveur est détecté automatiquement "
                                  f"sur {spec.base_url}. {spec.note}")
            self.save_key_btn.setEnabled(False)
            self.delete_key_btn.setEnabled(False)
            return
        self.save_key_btn.setEnabled(True)
        source = self.secrets.key_source(pid)
        if source:
            self.key_hint.setText(f"Clé présente — source : {source} — valeur : "
                                  f"{SecretStore.mask(self.secrets.get_secret(pid))}")
        else:
            self.key_hint.setText(f"Aucune clé pour {spec.label}. Saisissez-la puis cliquez sur "
                                  f"« Enregistrer la clé ». {spec.note}")
        self.delete_key_btn.setEnabled(bool(source) and not source.startswith("variable"))

    # ------------------------------------------------------------ actions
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
                auto_detect_local=self.auto_detect.isChecked(),
                active_provider=self.combo_active.currentData() or "auto",
                provider_fallback=self.fallback_chk.isChecked(),
            )
        except ConfigError as exc:
            QMessageBox.warning(self, "Paramètres invalides", str(exc))
            return False
        log.info("Settings saved.")
        self.settings_saved.emit()
        return True

    def save_provider_fields(self) -> None:
        pid = self.current_provider_id()
        spec = find_spec(pid)
        if spec is None:
            return
        model = self.provider_model.text().strip()
        url = self.provider_url.text().strip().rstrip("/")
        if url and not url.startswith(("http://", "https://")):
            QMessageBox.warning(self, "Adresse invalide", "L'adresse doit commencer par http:// ou https://")
            return
        try:
            if pid == "freellmapi":
                self.settings.update(api_model=model or "auto", api_base_url=url or spec.base_url)
            else:
                models = dict(self.settings.settings.provider_models)
                urls = dict(self.settings.settings.provider_base_urls)
                if model:
                    models[pid] = model
                else:
                    models.pop(pid, None)
                if url and url != spec.base_url:
                    urls[pid] = url
                else:
                    urls.pop(pid, None)
                self.settings.update(provider_models=models, provider_base_urls=urls)
        except ConfigError as exc:
            QMessageBox.warning(self, "Paramètres invalides", str(exc))
            return
        self.load_from_settings()
        self.settings_saved.emit()

    def reset_defaults(self) -> None:
        self.settings.settings = AppSettings()
        self.settings.save()
        self.load_from_settings()
        self.settings_saved.emit()

    def save_key(self) -> None:
        pid = self.current_provider_id()
        spec = find_spec(pid)
        value = self.key_input.text().strip()
        if spec is None or not spec.requires_key:
            return
        if not value:
            QMessageBox.information(self, "Clé API", "Saisissez une clé avant d'enregistrer.")
            return
        try:
            self.secrets.store_secret(value, pid)
        except SecurityError as exc:
            QMessageBox.critical(self, "Stockage sécurisé", str(exc))
            return
        self.key_input.clear()
        self._update_key_hint()
        self.key_changed.emit(pid)

    def delete_key(self) -> None:
        pid = self.current_provider_id()
        spec = find_spec(pid)
        if spec is None or not spec.requires_key:
            return
        answer = QMessageBox.question(self, "Supprimer la clé",
                                      f"Supprimer la clé enregistrée pour {spec.label} ?")
        if answer == QMessageBox.StandardButton.Yes:
            self.secrets.delete_secret(pid)
            self._update_key_hint()
            self.key_changed.emit(pid)


def _color(hex_value: str):
    from PySide6.QtGui import QBrush, QColor
    return QBrush(QColor(hex_value))
