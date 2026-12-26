"""
J.A.R.V.I.S. AI - Main HUD window
=================================

Layout:
  left   : real system indicators (CPU / RAM / disk / network / uptime)
  centre : arc reactor + connection state of FreeLLMAPI
  right  : integrated chat, with tabs for settings, memory and actions
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QListWidget, QMainWindow, QMessageBox, QProgressBar,
    QPushButton, QSplitter, QTabWidget, QVBoxLayout, QWidget, QFrame, QFileDialog,
)

from actions.registry import ActionManager, open_logs_folder
from ai.assistant import Assistant
from ai.providers.base import ConnectionReport
from ai.providers.freellmapi import FreeLLMAPIProvider
from config import paths
from config.settings import SettingsManager
from core.logger import get_logger
from core.system_monitor import SystemMonitor, format_value
from interface.components.arc_reactor import ArcReactorWidget
from interface.components.chat_widget import ChatWidget
from interface.pages.settings_page import SettingsPage
from interface.theme import STYLESHEET
from interface.workers import ChatStreamWorker, FunctionWorker, PollingWorker
from memory.database import MemoryStore
from security.secrets import SecretStore
from voice.speech import SpeechToText, TextToSpeech, availability

log = get_logger("ui.main")


class Indicator(QFrame):
    def __init__(self, title: str):
        super().__init__()
        self.setProperty("role", "panel")
        lay = QVBoxLayout(self)
        self.title = QLabel(title)
        self.title.setProperty("role", "dim")
        self.value = QLabel("N/A")
        self.value.setProperty("role", "value")
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        lay.addWidget(self.title)
        lay.addWidget(self.value)
        lay.addWidget(self.bar)

    def set_value(self, percent: float | None, text: str) -> None:
        self.value.setText(text)
        self.bar.setValue(int(percent) if percent is not None else 0)


class MainWindow(QMainWindow):
    def __init__(self, settings: SettingsManager, secrets: SecretStore,
                 memory: MemoryStore, actions: ActionManager, system_prompt: str):
        super().__init__()
        self.settings = settings
        self.secrets = secrets
        self.memory = memory
        self.actions = actions
        self.system_prompt = system_prompt
        self.assistant: Assistant | None = None
        self._workers: list = []
        self._last_connection = "non testé"
        self._stream_worker: ChatStreamWorker | None = None

        self.setWindowTitle("J.A.R.V.I.S. AI V5.0 — Stark Industries Edition")
        self.resize(1280, 800)
        self.setStyleSheet(STYLESHEET)

        voice = availability()
        self.tts = TextToSpeech(self.settings.settings.voice_tts_rate,
                                self.settings.settings.voice_tts_volume)
        self.stt = SpeechToText(self.settings.settings.voice_stt_timeout_s,
                                language=self.settings.settings.language)
        self.voice_status = voice

        self._build_ui()
        self._build_menu()
        self._init_assistant()

        # Real system indicators, polled on a worker thread.
        self.monitor = SystemMonitor()
        self.poller = PollingWorker(lambda: self.monitor.snapshot(check_network=True), 1500, self)
        self.poller.value.connect(self._on_snapshot)
        self.poller.start()

        QTimer.singleShot(200, self.test_connection)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        outer = QHBoxLayout(root)
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left column: indicators
        left = QWidget()
        lv = QVBoxLayout(left)
        self.ind_cpu = Indicator("PROCESSEUR (CPU)")
        self.ind_ram = Indicator("MÉMOIRE (RAM)")
        self.ind_disk = Indicator("DISQUE SYSTÈME")
        self.net_label = QLabel("RÉSEAU : vérification…")
        self.net_label.setProperty("role", "section")
        self.uptime_label = QLabel("Uptime : N/A")
        self.uptime_label.setProperty("role", "dim")
        lv.addWidget(self.ind_cpu)
        lv.addWidget(self.ind_ram)
        lv.addWidget(self.ind_disk)
        lv.addWidget(self.net_label)
        lv.addWidget(self.uptime_label)
        lv.addStretch(1)

        # Centre: reactor + API state
        centre = QWidget()
        cv = QVBoxLayout(centre)
        title = QLabel("J.A.R.V.I.S.")
        title.setProperty("role", "title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.reactor = ArcReactorWidget(animated=self.settings.settings.reactor_animation)
        self.state_label = QLabel("Prêt")
        self.state_label.setProperty("role", "section")
        self.state_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.api_label = QLabel("FreeLLMAPI : non testé")
        self.api_label.setProperty("role", "dim")
        self.api_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.api_label.setWordWrap(True)
        self.test_btn = QPushButton("Tester FreeLLMAPI")
        self.test_btn.clicked.connect(self.test_connection)
        self.voice_btn_centre = QPushButton("Lire la dernière réponse")
        self.voice_btn_centre.clicked.connect(self.speak_last)
        self.voice_btn_centre.setEnabled(self.voice_status.tts)
        self.voice_btn_centre.setToolTip("Disponible uniquement si pyttsx3 est installé")
        self.voice_info = QLabel(f"Synthèse : {self.voice_status.tts_reason} · "
                                 f"Reconnaissance : {self.voice_status.stt_reason}")
        self.voice_info.setProperty("role", "dim")
        self.voice_info.setWordWrap(True)
        self.voice_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cv.addWidget(title)
        cv.addWidget(self.reactor, 1)
        cv.addWidget(self.state_label)
        cv.addWidget(self.api_label)
        cv.addWidget(self.test_btn)
        cv.addWidget(self.voice_btn_centre)
        cv.addWidget(self.voice_info)

        # Right: tabs (chat, settings, memory, actions)
        self.tabs = QTabWidget()
        self.chat = ChatWidget()
        self.chat.send_requested.connect(self.send_message)
        self.chat.voice_requested.connect(self.listen_once)
        self.chat.stop_requested.connect(self.stop_stream)
        self.tabs.addTab(self.chat, "Chat")

        self.settings_page = SettingsPage(self.settings, self.secrets)
        self.settings_page.settings_saved.connect(self._on_settings_saved)
        self.settings_page.key_changed.connect(self._on_key_changed)
        self.settings_page.test_requested.connect(self.test_connection)
        self.tabs.addTab(self.settings_page, "Paramètres")

        self.memory_tab = self._build_memory_tab()
        self.tabs.addTab(self.memory_tab, "Mémoire")
        self.actions_tab = self._build_actions_tab()
        self.tabs.addTab(self.actions_tab, "Commandes")

        splitter.addWidget(left)
        splitter.addWidget(centre)
        splitter.addWidget(self.tabs)
        splitter.setSizes([280, 420, 580])
        outer.addWidget(splitter)
        self.setCentralWidget(root)
        self.statusBar().showMessage("Système initialisé.")

    def _build_memory_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        self.conv_list = QListWidget()
        self.conv_list.itemDoubleClicked.connect(self._open_conversation)
        row = QHBoxLayout()
        refresh = QPushButton("Actualiser")
        refresh.clicked.connect(self.refresh_conversations)
        new = QPushButton("Nouvelle conversation")
        new.clicked.connect(self.new_conversation)
        delete = QPushButton("Supprimer")
        delete.setProperty("role", "danger")
        delete.clicked.connect(self.delete_selected_conversation)
        export = QPushButton("Exporter (TXT)")
        export.clicked.connect(self.export_current)
        row.addWidget(refresh)
        row.addWidget(new)
        row.addWidget(export)
        row.addWidget(delete)
        self.stats_label = QLabel("")
        self.stats_label.setProperty("role", "dim")
        v.addWidget(QLabel("Conversations (double-clic pour ouvrir)"))
        v.addWidget(self.conv_list, 1)
        v.addWidget(self.stats_label)
        v.addLayout(row)
        self.refresh_conversations()
        return w

    def _build_actions_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        self.action_list = QListWidget()
        for spec in self.actions.available():
            tag = " [sensible]" if spec["sensitive"] else ""
            self.action_list.addItem(f"{spec['name']}{tag} — {spec['description']}")
        run = QPushButton("Exécuter la commande sélectionnée")
        run.clicked.connect(self.run_selected_action)
        logs = QPushButton("Ouvrir le dossier des journaux")
        logs.clicked.connect(lambda: open_logs_folder())
        v.addWidget(QLabel("Commandes disponibles (liste blanche)"))
        v.addWidget(self.action_list, 1)
        v.addWidget(run)
        v.addWidget(logs)
        return w

    def _build_menu(self) -> None:
        menu = self.menuBar().addMenu("Fichier")
        act_export = QAction("Exporter la conversation…", self)
        act_export.triggered.connect(self.export_current)
        menu.addAction(act_export)
        act_quit = QAction("Quitter", self)
        act_quit.triggered.connect(self.close)
        menu.addAction(act_quit)

    # ------------------------------------------------------------- Assistant
    def _init_assistant(self) -> None:
        s = self.settings.settings
        provider = FreeLLMAPIProvider(
            base_url=s.api_base_url, api_key=self.secrets.get_secret(),
            model=s.api_model, timeout_s=s.api_timeout_s,
            max_retries=s.api_max_retries, temperature=s.api_temperature,
            max_tokens=s.api_max_tokens)
        previous_id = self.assistant.conversation_id if self.assistant else None
        self.assistant = Assistant(provider, self.memory, self.system_prompt,
                                   context_messages=s.memory_context_messages)
        if previous_id is not None:
            self.assistant.conversation_id = previous_id
        else:
            self.assistant.new_conversation()

    def _on_settings_saved(self) -> None:
        self.tts.rate = self.settings.settings.voice_tts_rate
        self.stt.language = self.settings.settings.language
        self.reactor.set_animated(self.settings.settings.reactor_animation)
        self._init_assistant()
        self.statusBar().showMessage("Paramètres enregistrés.", 4000)

    def _on_key_changed(self) -> None:
        self._init_assistant()
        self.statusBar().showMessage("Clé API mise à jour.", 4000)
        self.test_connection()

    # --------------------------------------------------------- Connection
    def test_connection(self) -> None:
        if self.assistant is None:
            return
        self.api_label.setText("FreeLLMAPI : test en cours…")
        worker = FunctionWorker(self.assistant.provider.test_connection, parent=self)
        worker.succeeded.connect(self._on_connection_report)
        worker.failed.connect(lambda msg: self._on_connection_report(
            ConnectionReport(False, msg)))
        self._track(worker)
        worker.start()

    def _on_connection_report(self, report) -> None:
        if report.ok:
            self.api_label.setText(f"FreeLLMAPI : connecté · {report.latency_ms} ms\n{report.message}")
            self.reactor.set_state("idle")
        else:
            self.api_label.setText(f"FreeLLMAPI : hors ligne\n{report.message}")
            self.reactor.set_state("error")
        self._last_connection = "ok" if report.ok else "erreur"

    # ------------------------------------------------------------- Chat
    def send_message(self, text: str) -> None:
        if self.assistant is None:
            return
        self.chat.add_user(text)
        if not self.settings.settings.api_stream:
            self._send_blocking(text)
            return
        self.chat.begin_stream()
        self.reactor.set_state("thinking")
        self.state_label.setText("Réflexion…")
        worker = ChatStreamWorker(self.assistant, text, parent=self)
        worker.chunk.connect(self.chat.append_chunk)
        worker.finished_ok.connect(self._on_stream_done)
        worker.failed.connect(self._on_chat_error)
        self._stream_worker = worker
        self._track(worker)
        worker.start()

    def _send_blocking(self, text: str) -> None:
        self.chat.set_busy(True)
        self.reactor.set_state("thinking")
        worker = FunctionWorker(self.assistant.ask, text, parent=self)
        worker.succeeded.connect(self._on_blocking_done)
        worker.failed.connect(self._on_chat_error)
        self._track(worker)
        worker.start()

    def _on_blocking_done(self, result) -> None:
        self.chat.set_busy(False)
        self.chat.add_assistant(result.text)
        self._after_answer(result.text, getattr(result, "routed_via", ""))

    def _on_stream_done(self, full: str) -> None:
        self.chat.end_stream()
        self._after_answer(full, getattr(self.assistant.provider, "last_routed_via", ""))

    def _after_answer(self, text: str, routed: str) -> None:
        self.reactor.set_state("idle")
        self.state_label.setText("Prêt")
        if routed:
            self.statusBar().showMessage(f"Réponse routée via : {routed}")
        if self.settings.settings.voice_enabled and self.voice_status.tts:
            self._speak_async(text)

    def _on_chat_error(self, message: str) -> None:
        self.chat.end_stream()
        self.chat.add_system(f"Erreur : {message}")
        self.reactor.set_state("error")
        self.state_label.setText("Erreur")
        self.refresh_conversations()

    def stop_stream(self) -> None:
        if self._stream_worker is not None:
            self._stream_worker.request_stop()
            self.statusBar().showMessage("Arrêt demandé.", 3000)

    # ------------------------------------------------------------- Voice
    def _speak_async(self, text: str) -> None:
        worker = FunctionWorker(self.tts.speak, text, parent=self)
        worker.failed.connect(lambda m: self.statusBar().showMessage(f"Voix : {m}", 6000))
        self._track(worker)
        worker.start()

    def speak_last(self) -> None:
        if self.assistant is None or self.assistant.conversation_id is None:
            return
        msgs = self.memory.get_messages(self.assistant.conversation_id)
        last = next((m["content"] for m in reversed(msgs) if m["role"] == "assistant"), None)
        if last:
            self._speak_async(last)
        else:
            self.statusBar().showMessage("Aucune réponse à lire.", 3000)

    def listen_once(self) -> None:
        if not self.voice_status.stt:
            self.chat.add_system("Reconnaissance vocale indisponible (SpeechRecognition non installé).")
            return
        self.reactor.set_state("listening")
        self.state_label.setText("Écoute…")
        worker = FunctionWorker(self.stt.listen_once, parent=self)
        worker.succeeded.connect(self._on_speech)
        worker.failed.connect(self._on_speech_error)
        self._track(worker)
        worker.start()

    def _on_speech(self, text: str) -> None:
        self.reactor.set_state("idle")
        self.state_label.setText("Prêt")
        self.send_message(text)

    def _on_speech_error(self, message: str) -> None:
        self.reactor.set_state("idle")
        self.state_label.setText("Prêt")
        self.chat.add_system(message)

    # ------------------------------------------------------------- Memory
    def refresh_conversations(self) -> None:
        self.conv_list.clear()
        for c in self.memory.list_conversations():
            self.conv_list.addItem(f"#{c['id']}  {c['title']}  ({c['updated_at']})")
        self._conv_ids = [c["id"] for c in self.memory.list_conversations()]
        stats = self.memory.stats()
        self.stats_label.setText(
            f"{stats['conversations']} conversation(s) · {stats['messages']} message(s) · "
            f"{stats['facts']} fait(s) · base {stats['db_size_bytes'] // 1024} Ko")

    def _selected_conv_id(self) -> int | None:
        row = self.conv_list.currentRow()
        ids = getattr(self, "_conv_ids", [])
        return ids[row] if 0 <= row < len(ids) else None

    def _open_conversation(self, *_args) -> None:
        conv_id = self._selected_conv_id()
        if conv_id is None or self.assistant is None:
            return
        self.chat.clear_view()
        for m in self.assistant.load_conversation(conv_id):
            if m["role"] == "user":
                self.chat.add_user(m["content"])
            elif m["role"] == "assistant":
                self.chat.add_assistant(m["content"])
        self.tabs.setCurrentWidget(self.chat)

    def new_conversation(self) -> None:
        if self.assistant is None:
            return
        self.assistant.new_conversation()
        self.chat.clear_view()
        self.chat.add_system("Nouvelle conversation")
        self.refresh_conversations()

    def delete_selected_conversation(self) -> None:
        conv_id = self._selected_conv_id()
        if conv_id is None:
            return
        if QMessageBox.question(self, "Supprimer", f"Supprimer la conversation #{conv_id} ?") \
                == QMessageBox.StandardButton.Yes:
            self.memory.delete_conversation(conv_id)
            if self.assistant and self.assistant.conversation_id == conv_id:
                self.new_conversation()
            self.refresh_conversations()

    def export_current(self) -> None:
        if self.assistant is None or self.assistant.conversation_id is None:
            return
        msgs = self.memory.get_messages(self.assistant.conversation_id)
        default = str(paths.get_exports_dir() / f"conversation_{self.assistant.conversation_id}.txt")
        path, _ = QFileDialog.getSaveFileName(self, "Exporter", default, "Texte (*.txt)")
        if not path:
            return
        lines = [f"[{m['created_at']}] {m['role']}: {m['content']}" for m in msgs]
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n\n".join(lines))
        self.statusBar().showMessage(f"Exporté : {path}", 5000)

    def run_selected_action(self) -> None:
        row = self.action_list.currentRow()
        specs = self.actions.available()
        if not (0 <= row < len(specs)):
            return
        spec = specs[row]
        params: dict = {}
        confirmed = False
        if spec["name"] in ("ouvrir_url", "lancer_programme", "creer_note"):
            self.chat.add_system(f"Utilisez le chat pour fournir les paramètres de « {spec['name']} ».")
            return
        if spec["sensitive"] and self.settings.settings.confirm_sensitive_actions:
            answer = QMessageBox.question(self, "Confirmation", f"Exécuter « {spec['name']} » ?")
            if answer != QMessageBox.StandardButton.Yes:
                return
            confirmed = True
        result = self.actions.run(spec["name"], params, confirmed=confirmed or not
                                  self.settings.settings.confirm_sensitive_actions)
        self.chat.add_system(result.message)
        self.refresh_conversations()

    # ------------------------------------------------------------- Indicators
    def _on_snapshot(self, snap) -> None:
        self.ind_cpu.set_value(snap.cpu_percent, format_value(snap.cpu_percent, digits=1))
        ram_txt = format_value(snap.ram_percent)
        if snap.ram_used_gb is not None and snap.ram_total_gb is not None:
            ram_txt += f"  ({snap.ram_used_gb:.1f} / {snap.ram_total_gb:.1f} Go)"
        self.ind_ram.set_value(snap.ram_percent, ram_txt)
        disk_txt = format_value(snap.disk_percent)
        if snap.disk_free_gb is not None:
            disk_txt += f"  ({snap.disk_free_gb:.0f} Go libres)"
        self.ind_disk.set_value(snap.disk_percent, disk_txt)
        if snap.network_online is None:
            net = "RÉSEAU : N/A"
        else:
            net = "RÉSEAU : en ligne" if snap.network_online else "RÉSEAU : hors ligne"
        self.net_label.setText(net)
        if snap.uptime_s is not None:
            h, rem = divmod(int(snap.uptime_s), 3600)
            m, s = divmod(rem, 60)
            self.uptime_label.setText(f"Uptime système : {h} h {m:02d} min {s:02d} s")
        self.reactor.set_activity(snap.cpu_percent)

    # ------------------------------------------------------------- Lifecycle
    def _track(self, worker) -> None:
        self._workers = [w for w in self._workers if w.isRunning()]
        self._workers.append(worker)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
        self.poller.stop()
        self.poller.wait(3000)
        for w in self._workers:
            if w.isRunning():
                w.wait(2000)
        try:
            self.memory.close()
        except Exception as exc:  # noqa: BLE001
            log.warning("Memory close error: %s", exc)
        super().closeEvent(event)
