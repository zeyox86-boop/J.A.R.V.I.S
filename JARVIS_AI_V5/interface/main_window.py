"""
J.A.R.V.I.S. AI - Main HUD window
=================================

Layout (inspired by the HUD mock-up):
  top bar : real status chips (system, providers, voice, encryption, network)
  left    : diagnostics rings, vocal spectrum, chat
  centre  : arc reactor, state, voice input waveform, push-to-talk, communicator
  right   : small reactor, active protocols, real telemetry, command log

Every indicator is fed by a real source: psutil / OS counters, provider probes,
the secure store, the speech engines and the SQLite action log.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QGridLayout, QInputDialog, QMainWindow, QMessageBox, QPushButton, QStackedWidget, QVBoxLayout,
    QWidget,
)

from actions.registry import ActionManager, open_logs_folder
from ai.assistant import Assistant
from ai.providers.registry import PROVIDERS
from ai.router import ProviderManager, RoutedProvider
from config import paths
from config.settings import SettingsManager
from core.logger import get_logger
from core.system_monitor import SystemMonitor, format_value
from interface.components.arc_reactor import ArcReactorWidget
from interface.answer_card import AnswerCard
from interface.bubble import BubbleWindow
from interface.components.chat_widget import ChatWidget
from interface.history import HistoryDialog
from interface.hud import Backdrop, Chip, Panel, RingGauge, TapButton, Waveform
from interface.orb import OrbWidget
from interface.pages.settings_page import SettingsPage
from interface.theme import STYLESHEET
from interface.workers import ChatStreamWorker, FunctionWorker, PollingWorker
from pc_control import quick
from pc_control.bridge import PcController
from memory.database import MemoryStore
from security.secrets import SecretStore
from voice.speech import MIC_MISSING_MESSAGE, SpeechToText, TextToSpeech, availability
from voice.wake_word import WakeWordListener

log = get_logger("ui.main")

STATE_TEXT = {
    "idle": "PRÊT",
    "thinking": "RÉFLEXION…",
    "listening": "ÉCOUTE…",
    "speaking": "JE PARLE",
    "error": "ERREUR",
}


class MainWindow(QMainWindow):
    mic_level = Signal(float)     # niveau réel du micro, émis par le thread d'écoute

    def __init__(self, settings: SettingsManager, secrets: SecretStore,
                 memory: MemoryStore, actions: ActionManager, system_prompt: str):
        super().__init__()
        self.settings = settings
        self.secrets = secrets
        self.memory = memory
        self.actions = actions
        self.system_prompt = system_prompt
        self._workers: list = []
        self._stream_worker: ChatStreamWorker | None = None
        self._listening = False
        self._continuous = settings.settings.continuous_listening
        self._muted = settings.settings.muted
        self._wake: WakeWordListener | None = None
        self._wake_enabled = settings.settings.wake_word_enabled
        self._pending_after_wake = None
        self._voice_turn = False      # the next question was spoken (mic or wake word)
        self._turn_spoken = False     # the current exchange must be read aloud
        self._mic_broken = False      # PyAudio/microphone missing: stop all mic retries
        self._confirm_box: QMessageBox | None = None  # open PC confirmation, if any
        self._voice_error_shown = False
        self._speaking = False
        self._last_text = ""          # dernière demande, pour la transcription
        self._levels: list[float] = []
        self.pc = PcController(parent=self)
        self.pc.confirm_requested.connect(self._on_pc_confirm)
        self.pc.ask_requested.connect(self._on_pc_ask)
        self.pc.notify.connect(lambda m: self.statusBar().showMessage(m, 6000))
        self.pc.finished.connect(self._on_pc_done)
        self.pc.failed.connect(self._on_pc_failed)
        self.pc.quick_finished.connect(self._on_quick_done)
        self.pc.status_changed.connect(lambda _s: self._refresh_capabilities())
        self.bubble = BubbleWindow()
        self.answer_card = AnswerCard(self.bubble)

        self.setWindowTitle("J.A.R.V.I.S. AI V5.0 — Stark Industries Edition")
        self.resize(1480, 900)
        self.setStyleSheet(STYLESHEET)

        self.manager = ProviderManager(settings, secrets)
        self.provider = RoutedProvider(self.manager)
        self.assistant = Assistant(self.provider, memory, system_prompt,
                                   context_messages=settings.settings.memory_context_messages)
        self.voice_status = availability()
        self.tts = TextToSpeech(settings.settings.voice_tts_rate, settings.settings.voice_tts_volume,
                                settings.settings.voice_name)
        self.stt = SpeechToText(settings.settings.voice_stt_timeout_s,
                                language=settings.settings.language)
        self.monitor = SystemMonitor()
        self.stt.on_level = self.mic_level.emit
        self.mic_level.connect(self._on_mic_level)

        self._build_ui()
        self._build_menu()
        self.menuBar().setVisible(False)       # export : bouton HISTORIQUE
        self.refresh_providers()
        self.refresh_command_log()
        self._restore_transcript()

        self.poller = PollingWorker(lambda: self.monitor.snapshot(check_network=True), 1500, self)
        self.poller.value.connect(self._on_snapshot)
        self.poller.start()

        if settings.settings.auto_detect_local:
            QTimer.singleShot(300, self.detect_providers)
        QTimer.singleShot(800, self._start_wake)
        QTimer.singleShot(1200, self._restore_pc_mode)

    # ================================================================ layout
    def _build_ui(self) -> None:
        root = Backdrop()
        root.setObjectName("root")
        outer = QVBoxLayout(root)
        outer.setContentsMargins(16, 16, 16, 12)
        outer.setSpacing(8)
        outer.addLayout(self._build_topbar())

        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_hud())
        self.settings_page = SettingsPage(self.settings, self.secrets)
        self.settings_page.settings_saved.connect(self._on_settings_saved)
        self.settings_page.key_changed.connect(self._on_key_changed)
        self.settings_page.test_requested.connect(self.test_provider)
        self.settings_page.detect_requested.connect(self.detect_providers)
        self.pages.addWidget(self.settings_page)
        outer.addWidget(self.pages, 1)
        self.setCentralWidget(root)
        self.statusBar().showMessage("Système initialisé.")

    def _build_topbar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        self.chip_system = Chip()
        self.chip_providers = Chip()
        self.chip_voice = Chip()
        self.chip_crypto = Chip()
        self.chip_net = Chip()

        def chips(*widgets) -> QHBoxLayout:
            row = QHBoxLayout()
            for w in widgets:
                row.addWidget(w)
            return row

        left = QVBoxLayout()
        row = chips(self.chip_system, self.chip_voice)
        row.addStretch(1)
        left.addLayout(row)
        row = chips(self.chip_net)
        row.addStretch(1)
        left.addLayout(row)

        brand = QVBoxLayout()
        brand.setSpacing(0)
        title = QLabel("J.A.R.V.I.S.")
        title.setObjectName("brand")
        sub = QLabel("JUST A RATHER VERY INTELLIGENT SYSTEM · V5.0")
        sub.setProperty("role", "dim")
        for w in (title, sub):
            w.setAlignment(Qt.AlignmentFlag.AlignCenter)
            brand.addWidget(w)

        right = QVBoxLayout()
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.chip_providers)
        row.addWidget(self.chip_crypto)
        right.addLayout(row)
        nav = QHBoxLayout()
        nav.addStretch(1)
        for text, handler in (
            ("HUD", lambda: self.pages.setCurrentIndex(0)),
            ("PARAMÈTRES", lambda: self.pages.setCurrentIndex(1)),
            ("HISTORIQUE", self.open_memory_dialog),
            ("JOURNAUX", open_logs_folder),
        ):
            btn = QPushButton(text)
            btn.setObjectName("nav")
            btn.clicked.connect(handler)
            nav.addWidget(btn)
        right.addLayout(nav)

        bar.addLayout(left, 3)
        bar.addLayout(brand, 4)
        bar.addLayout(right, 3)
        return bar

    def _build_hud(self) -> QWidget:
        page = QWidget()
        columns = QHBoxLayout(page)
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(14)

        def dim(text: str = "") -> QLabel:
            label = QLabel(text)
            label.setProperty("role", "dim")
            label.setWordWrap(True)
            return label

        # ---------- left column : diagnostics, spectrum, transcript
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        diag = Panel("Diagnostic système")
        rings = QHBoxLayout()
        self.ring_cpu = RingGauge("PROCESSEUR")
        self.ring_ram = RingGauge("MÉMOIRE")
        rings.addWidget(self.ring_cpu)
        rings.addWidget(self.ring_ram)
        diag.add_layout(rings)
        self.disk_label = dim("Disque : N/A")
        self.uptime_label = dim("Uptime : N/A")
        diag.add(self.disk_label)
        diag.add(self.uptime_label)
        lv.addWidget(diag)

        spectrum = Panel("Analyse vocale")
        self.spectrum = Waveform()
        self.spectrum_label = dim("En veille — aucune capture audio")
        spectrum.add(self.spectrum)
        spectrum.add(self.spectrum_label)
        lv.addWidget(spectrum)

        transcript = Panel("Transcription")
        self.chat = ChatWidget()
        self.chat.view.setMinimumHeight(110)
        self.chat.pc_toggle.toggled.connect(self._on_pc_toggle)
        self.chat.estop_btn.clicked.connect(self._on_estop)
        self.chat.send_requested.connect(self.send_message)
        self.chat.voice_requested.connect(self.listen_once)
        self.chat.stop_requested.connect(self.stop_stream)
        transcript.add(self.chat, 1)
        lv.addWidget(transcript, 1)

        # ---------- centre column : orb, voice input, microphone
        centre = QWidget()
        cv = QVBoxLayout(centre)
        cv.setContentsMargins(0, 0, 0, 0)
        self.reactor = OrbWidget(animated=self.settings.settings.reactor_animation)
        self.reactor.clicked.connect(self.listen_once)
        cv.addWidget(self.reactor, 1)

        entry_head = QHBoxLayout()
        self.entry_label = dim("Entrée vocale")
        entry_head.addWidget(self.entry_label)
        cv.addLayout(entry_head)
        self.entry_wave = Waveform()
        cv.addWidget(self.entry_wave)

        ptt_row = QHBoxLayout()
        self.tap_label = QLabel("APPUYEZ POUR PARLER")
        self.tap_label.setObjectName("panelTitle")
        self.tap = TapButton()
        self.tap.clicked.connect(self.listen_once)
        if not self.voice_status.stt:
            self.tap.setEnabled(False)
            self.tap_label.setText("MICRO INDISPONIBLE")

        toggles = QGridLayout()
        self.tog_mute = QPushButton("Muet")
        self.tog_voice = QPushButton("Lecture vocale")
        self.tog_continuous = QPushButton("Écoute continue")
        self.tog_wake = QPushButton("Mot-clé « Jarvis »")
        states = (self._muted, self.settings.settings.voice_enabled, self._continuous, self._wake_enabled)
        handlers = (self._on_mute, self._on_voice_toggle, self._on_continuous, self._on_wake_toggle)
        for i, (button, state, handler) in enumerate(zip(
                (self.tog_mute, self.tog_voice, self.tog_continuous, self.tog_wake), states, handlers)):
            button.setObjectName("small")
            button.setCheckable(True)
            button.setChecked(state)
            button.toggled.connect(handler)
            toggles.addWidget(button, i // 2, i % 2)

        ptt_row.addStretch(1)
        ptt_row.addWidget(self.tap_label)
        ptt_row.addWidget(self.tap)
        ptt_row.addLayout(toggles)
        ptt_row.addStretch(1)
        cv.addLayout(ptt_row)

        # ---------- right column : reactor, protocols, telemetry, audio, log
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        rp = Panel("Réacteur — diagnostic")
        self.reactor_small = ArcReactorWidget(animated=self.settings.settings.reactor_animation)
        self.reactor_small.setMinimumSize(100, 100)
        self.reactor_info = dim()
        rp.add(self.reactor_small, 1)
        rp.add(self.reactor_info)
        rv.addWidget(rp, 2)

        pp = Panel("Protocoles actifs")
        proto = QHBoxLayout()
        self.btn_diag = QPushButton("Diagnostic")
        self.btn_diag.clicked.connect(self.run_diagnostic)
        self.btn_test = QPushButton("Tester IA")
        self.btn_test.clicked.connect(lambda: self.test_provider(self.manager.current_id()))
        self.btn_detect = QPushButton("Détecter")
        self.btn_detect.clicked.connect(self.detect_providers)
        self.btn_standby = QPushButton("Veille")
        self.btn_standby.setCheckable(True)
        self.btn_standby.toggled.connect(self._on_standby)
        for button in (self.btn_diag, self.btn_test, self.btn_detect, self.btn_standby):
            button.setObjectName("small")
            proto.addWidget(button)
        pp.add_layout(proto)
        rv.addWidget(pp)

        tp = Panel("Télémétrie")
        self.tel_battery = dim()
        self.tel_proc = dim()
        self.tel_providers = dim()
        self.tel_crypto = dim()
        self.tel_caps = dim()
        for w in (self.tel_battery, self.tel_proc, self.tel_providers, self.tel_crypto, self.tel_caps):
            tp.add(w)
        rv.addWidget(tp)

        ap = Panel("Capteurs audio")
        self.reco_label = dim()
        self.tts_label = dim()
        ap.add(self.reco_label)
        ap.add(self.tts_label)
        rv.addWidget(ap)

        lp = Panel("Journal des commandes")
        self.cmd_log = QListWidget()
        self.cmd_log.setMinimumHeight(50)
        lp.add(self.cmd_log, 1)
        rv.addWidget(lp, 1)

        columns.addWidget(left, 3)
        columns.addWidget(centre, 4)
        columns.addWidget(right, 3)
        self._refresh_voice_labels()
        return page

    def _build_menu(self) -> None:
        menu = self.menuBar().addMenu("Fichier")
        act_export = QAction("Exporter la conversation…", self)
        act_export.triggered.connect(self.export_current)
        menu.addAction(act_export)
        act_quit = QAction("Quitter", self)
        act_quit.triggered.connect(self.close)
        menu.addAction(act_quit)

    # ============================================================ providers
    def _provider_rows(self) -> list[dict]:
        rows = []
        for spec in PROVIDERS:
            st = self.manager.status[spec.id]
            text, tone = st.describe()
            rows.append({
                "pid": spec.id,
                "label": spec.label,
                "status": text,
                "tone": tone,
                "source": st.key_source,
                "model": self.manager.model_for(spec.id),
                "url": self.manager.base_url(spec.id),
            })
        return rows

    def refresh_providers(self) -> None:
        self.settings_page.set_provider_rows(self._provider_rows())
        options = [("auto", "Automatique (ordre de priorité)")] + [(p.id, p.label) for p in PROVIDERS]
        self.settings_page.set_active_options(options)
        self._refresh_chips()
        self._refresh_reactor_info()

    def _refresh_chips(self) -> None:
        statuses = self.manager.status.values()
        configured = [s for s in statuses if s.configured]
        ok = [s for s in configured if s.reachable]
        if not configured:
            self.chip_providers.set_state("FOURNISSEURS : AUCUN CONFIGURÉ", "off")
        else:
            tone = "ok" if ok else "warn"
            self.chip_providers.set_state(f"FOURNISSEURS : {len(ok)}/{len(configured)} OK", tone)
        self.chip_system.set_state("SYSTÈME : EN LIGNE", "ok")
        backend = self.secrets.backend
        if backend == "none":
            self.chip_crypto.set_state("CHIFFREMENT : INDISPONIBLE", "off")
        else:
            self.chip_crypto.set_state("CHIFFREMENT : ACTIF", "ok")
        self.tel_providers.setText(
            f"Fournisseurs configurés : {len(configured)} · joignables : {len(ok)}")
        self.tel_crypto.setText(f"Coffre : {self.secrets.describe_backend()}")

    def _refresh_voice_labels(self) -> None:
        v = self.voice_status
        self.chip_voice.set_state(
            f"VOIX : SYNTHÈSE {'OK' if v.tts else 'OFF'} · MICRO {'OK' if v.stt else 'OFF'}",
            "ok" if (v.tts and v.stt) else ("warn" if (v.tts or v.stt) else "off"))
        self.reco_label.setText(f"Reconnaissance : {v.stt_reason}")
        self.tts_label.setText(f"Synthèse : {v.tts_reason}")
        self.tog_voice.setEnabled(v.tts)

    def _refresh_reactor_info(self) -> None:
        pid = self.manager.current_id()
        st = self.manager.status.get(pid)
        label = st.label if st else pid
        text, _tone = st.describe() if st else ("—", "off")
        self.reactor_info.setText(f"Fournisseur actif : {label}\n{text}")

    def test_provider(self, pid: str) -> None:
        worker = FunctionWorker(self.manager.test, pid, parent=self)
        worker.succeeded.connect(self._on_test_done)
        worker.failed.connect(lambda msg: self.statusBar().showMessage(f"Test : {msg}", 8000))
        self._track(worker)
        worker.start()
        self.statusBar().showMessage(f"Test de {pid} en cours…", 3000)

    def _on_test_done(self, report) -> None:
        self.refresh_providers()
        self.statusBar().showMessage(report.message, 8000)
        self.chat.add_system(report.message if report.ok else f"Test échoué : {report.message}")

    def detect_providers(self) -> None:
        def job():
            found = self.manager.detect_local()
            self.manager.refresh_configuration()
            return found
        worker = FunctionWorker(job, parent=self)
        worker.succeeded.connect(self._on_detect_done)
        worker.failed.connect(lambda msg: self.statusBar().showMessage(f"Détection : {msg}", 8000))
        self._track(worker)
        worker.start()
        self.statusBar().showMessage("Détection des services locaux…", 3000)

    def _on_detect_done(self, found: dict) -> None:
        self.refresh_providers()
        self.settings_page.load_from_settings()
        names = [("FreeLLMAPI" if k == "freellmapi" else "Ollama") for k, v in found.items() if v]
        msg = ("Détecté : " + ", ".join(names)) if names else "Aucun service local détecté."
        self.statusBar().showMessage(msg, 8000)
        if self.manager.usable(self.manager.current_id()):
            self.test_provider(self.manager.current_id())

    def _on_settings_saved(self) -> None:
        s = self.settings.settings
        self.tts.rate = s.voice_tts_rate
        self.tts.voice_name = s.voice_name
        self.stt.language = s.language
        self.assistant.context_messages = s.memory_context_messages
        self.reactor.set_animated(s.reactor_animation)
        self.reactor_small.set_animated(s.reactor_animation)
        self.tog_voice.blockSignals(True)
        self.tog_voice.setChecked(s.voice_enabled)
        self.tog_voice.blockSignals(False)
        self.refresh_providers()
        self.statusBar().showMessage("Paramètres enregistrés.", 4000)

    def _on_key_changed(self, pid: str) -> None:
        self.manager.refresh_configuration()
        self.refresh_providers()
        self.statusBar().showMessage(f"Clé {pid} mise à jour.", 4000)
        if self.manager.status[pid].configured:
            self.test_provider(pid)

    # ================================================================ chat
    def send_message(self, text: str) -> None:
        if self._wake_running():
            self._stop_wake(then=lambda: self.send_message(text))
            return
        self._turn_spoken, self._voice_turn = self._voice_turn, False
        self._last_text = text
        self.chat.add_user(text)
        if self._turn_spoken and self.bubble.isVisible():
            self.answer_card.show_exchange(text)   # question shown while JARVIS listens and answers
        command = quick.parse(text)
        if command is not None:
            self._run_quick(text, command)
            return
        if self.chat.pc_toggle.isChecked() and quick.is_action_request(text):
            self._run_pc(text)
            return
        self.bubble.start_thinking()
        if not self.settings.settings.api_stream:
            self._send_blocking(text)
            return
        self.chat.begin_stream()
        self._set_state("thinking", "Réflexion en cours…")
        worker = ChatStreamWorker(self.assistant, text, parent=self)
        worker.chunk.connect(self.chat.append_chunk)
        worker.finished_ok.connect(self._on_stream_done)
        worker.failed.connect(self._on_chat_error)
        self._stream_worker = worker
        self._track(worker)
        worker.start()

    def _send_blocking(self, text: str) -> None:
        self.chat.set_busy(True)
        self._set_state("thinking", "Réflexion en cours…")
        worker = FunctionWorker(self.assistant.ask, text, parent=self)
        worker.succeeded.connect(self._on_blocking_done)
        worker.failed.connect(self._on_chat_error)
        self._track(worker)
        worker.start()

    def _on_blocking_done(self, result) -> None:
        self.chat.set_busy(False)
        self.chat.add_assistant(result.text)
        self._after_answer(result.text, result.routed_via or self.provider.last_routed_via)

    def _on_stream_done(self, full: str) -> None:
        self.chat.end_stream()
        self._after_answer(full, self.provider.last_routed_via)

    # ============================================================ direct commands
    def _run_quick(self, text: str, command) -> None:
        if command.needs_pc and not self.chat.pc_toggle.isChecked():
            self._local_reply(text, "Activez le bouton « Contrôle PC » et je m'en occupe.")
            return
        if not command.needs_pc:            # heure, date : réponse immédiate
            self._local_reply(text, command.run(None)[1])
            return
        if command.confirm and not self._confirm_action(command.confirm):
            self._local_reply(text, "Très bien, j'annule.")
            return
        if not self.pc.run_quick(command):
            self._local_reply(text, "Une action est déjà en cours, un instant.")
            return
        self._pending_label = command.label
        self.chat.set_busy(True)
        self.bubble.start_thinking("Je m'en occupe…")
        self._set_state("thinking", command.label)

    def _on_quick_done(self, ok: bool, detail: str) -> None:
        self.chat.set_busy(False)
        self.memory.log_action(self._pending_label, "", ok, detail)
        self.refresh_command_log()
        self._local_reply(self._last_text, detail)

    def _local_reply(self, question: str, reply: str) -> None:
        """Réponse produite sur place (sans IA) : affichée, enregistrée et lue."""
        self.assistant.record(question, reply, routed_via="local")
        self.chat.add_assistant(reply)
        self._after_answer(reply, "commande directe")

    def _after_answer(self, text: str, routed: str) -> None:
        self._set_state("idle", f"Réponse via : {routed}" if routed else "")
        self.refresh_providers()
        spoken_turn = self._turn_spoken
        self._turn_spoken = False
        if spoken_turn and self.bubble.isVisible():
            self.answer_card.set_answer(text)     # answer text stays readable while it is spoken
        wanted = self.settings.settings.voice_enabled or spoken_turn
        if wanted and not self._muted and self.voice_status.tts:
            if self.bubble.isVisible():
                self.bubble.start_speaking()
            self._set_state("speaking", "")
            self._speak_async(text, then=lambda: self._finish_spoken(spoken_turn))
        else:
            self._maybe_continue()

    def _finish_spoken(self, spoken_turn: bool) -> None:
        self.bubble.stop_speaking()
        self._set_state("idle", "")
        self._maybe_continue()

    def _on_chat_error(self, message: str) -> None:
        self.chat.end_stream()
        self.chat.add_system(f"Erreur : {message}")
        self._report_failure(f"Erreur : {message}",
                             "Je n'arrive pas à joindre mon intelligence artificielle. "
                             "Vérifiez les paramètres.")
        self.refresh_providers()

    def _report_failure(self, written: str, spoken: str) -> None:
        """Échec d'une demande : enregistré dans la transcription et annoncé à voix haute."""
        if self._last_text:
            self.assistant.record(self._last_text, written, role="system")
        was_spoken, self._turn_spoken = self._turn_spoken, False
        if was_spoken and self.bubble.isVisible():
            self.answer_card.set_answer(written)
        self._set_state("error", written[:90])
        if was_spoken and not self._muted and self.voice_status.tts:
            self._speak_async(spoken, then=self._end_turn)
        else:
            self._end_turn()

    def stop_stream(self) -> None:
        if self._stream_worker is not None:
            self._stream_worker.request_stop()
            self.statusBar().showMessage("Arrêt demandé.", 3000)

    def _set_state(self, state: str, detail: str) -> None:
        self.reactor.set_state(state)
        self.reactor_small.set_state({"speaking": "listening"}.get(state, state))
        if not detail and state == "idle":
            detail = "Dites « Jarvis »" if self._wake_enabled else "Touchez le micro pour parler"
        self.reactor.set_text(STATE_TEXT.get(state, "PRÊT"), detail)

    # ================================================================ PC control
    def _on_pc_toggle(self, checked: bool) -> None:
        """Activation explicite : consentement, puis préparation du moteur (Ollama, arrêt d'urgence)."""
        if not checked:
            self.settings.update(pc_control_enabled=False)
            self.pc.shutdown()
            self.chat.add_system("Contrôle du PC désactivé.")
            self._refresh_capabilities()
            return
        if self.settings.settings.pc_control_consented:
            self.settings.update(pc_control_enabled=True)
            self._start_pc_engine()
            return
        answer = QMessageBox.question(
            self, "Activer le contrôle du PC",
            "JARVIS pourra déplacer la souris, taper au clavier et gérer les fenêtres de ce PC, "
            "uniquement pour les instructions que vous donnez.\n\n"
            "• Chaque action sensible (envoi de message, suppression, fermeture de fenêtre) "
            "demande votre confirmation.\n"
            "• Arrêt d'urgence : bouton ARRÊT D'URGENCE ou Ctrl+Alt+X.\n"
            "• Ollama doit être lancé en local avec le modèle configuré.\n\nActiver le contrôle du PC ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            self.chat.pc_toggle.blockSignals(True)
            self.chat.pc_toggle.setChecked(False)
            self.chat.pc_toggle.blockSignals(False)
            self._refresh_capabilities()
            return
        self.settings.update(pc_control_consented=True, pc_control_enabled=True)
        self._start_pc_engine()

    def _start_pc_engine(self) -> None:
        self.chat.add_system("Contrôle du PC activé : vérification d'Ollama et du moteur…")
        worker = FunctionWorker(self.pc.ensure_runtime, parent=self)
        worker.succeeded.connect(lambda _r: self.chat.add_system(self._pc_status_line()))
        worker.failed.connect(lambda m: self.chat.add_system(f"Contrôle du PC indisponible : {m}"))
        self._track(worker)
        worker.start()
        self._refresh_capabilities()

    def _restore_pc_mode(self) -> None:
        """Re-enable the PC mode at startup if it was on and consent was already given."""
        if not (self.settings.settings.pc_control_enabled and self.settings.settings.pc_control_consented):
            return
        self.chat.pc_toggle.blockSignals(True)
        self.chat.pc_toggle.setChecked(True)
        self.chat.pc_toggle.blockSignals(False)
        self._start_pc_engine()

    def _pc_status_line(self) -> str:
        st = self.pc.status
        if st is None:
            return "Contrôle du PC : état indisponible."
        return (f"Contrôle du PC : {st.platform_text} · {st.ollama_text} · {st.model_text} · "
                f"{st.estop_text}")

    def _run_pc(self, text: str) -> None:
        if not self.pc.run(text):
            self.chat.add_system("Une action sur le PC est déjà en cours : attendez la fin ou utilisez ARRÊT D'URGENCE.")
            return
        self.chat.set_busy(True)
        self._set_state("thinking", "Contrôle du PC en cours…")

    def _on_pc_done(self, report) -> None:
        self.chat.set_busy(False)
        verdict = "Réussi" if report.success else "Non terminé"
        self.chat.add_assistant(f"[{verdict}] {report.summary}")
        self.assistant.record(self._last_text, f"[{verdict}] {report.summary}", routed_via="Contrôle PC")
        self.memory.log_action("Agent PC", "", report.success, report.summary)
        self.refresh_command_log()
        self._after_answer(report.summary, "Contrôle du PC")

    def _on_pc_failed(self, message: str) -> None:
        self.chat.set_busy(False)
        self.chat.add_system(f"Contrôle du PC : {message}")
        self._report_failure(f"Contrôle du PC : {message}", "Je n'ai pas pu le faire.")

    def _on_pc_confirm(self, text: str, pending) -> None:
        PcController.answer(pending, self._confirm_action(text))

    def _confirm_action(self, text: str) -> bool:
        box = QMessageBox(QMessageBox.Icon.Question, "Confirmation requise",
                          f"JARVIS veut effectuer cette action :\n\n{text}\n\nAutoriser ?", parent=self)
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        self._confirm_box = box
        allowed = box.exec() == QMessageBox.StandardButton.Yes
        self._confirm_box = None
        self.chat.add_system(("Action autorisée : " if allowed else "Action refusée : ") + text)
        return allowed

    def _on_pc_ask(self, question: str, pending) -> None:
        value, ok = QInputDialog.getText(self, "JARVIS demande une précision", question)
        PcController.answer(pending, value.strip() if ok else "")

    def _on_estop(self) -> None:
        self.pc.emergency_stop()
        if self._confirm_box is not None:
            self._confirm_box.reject()   # the pending confirmation is refused
        self.chat.add_system("ARRÊT D'URGENCE : l'action en cours est interrompue.")
        self.chat.set_busy(False)
        self._set_state("idle", "Arrêt d'urgence demandé")

    # ================================================================ voice
    def _voice_error(self, message: str) -> None:
        self.statusBar().showMessage(f"Voix : {message}", 8000)
        if not self._voice_error_shown:
            self._voice_error_shown = True
            self.chat.add_system(f"La voix ne peut pas parler : {message} "
                                 "Vérifiez la sortie audio de Windows et les voix installées.")

    def _speak_async(self, text: str, then=None) -> None:
        def finished(error: str = "") -> None:
            self._speaking = False
            if error:
                self._voice_error(error)
            if then:
                then()

        self._speaking = True
        worker = FunctionWorker(self.tts.speak, text, parent=self)
        worker.succeeded.connect(lambda _r: finished())
        worker.failed.connect(finished)
        self._track(worker)
        worker.start()

    def speak_last(self) -> None:
        msgs = self.memory.get_messages(self.assistant.conversation_id) if self.assistant.conversation_id else []
        last = next((m["content"] for m in reversed(msgs) if m["role"] == "assistant"), None)
        if last:
            self._speak_async(last)
        else:
            self.statusBar().showMessage("Aucune réponse à lire.", 3000)

    def listen_once(self) -> None:
        if not self.voice_status.stt:
            self.chat.add_system("Reconnaissance vocale indisponible (SpeechRecognition non installé).")
            return
        if self._listening:
            return
        if self._speaking:          # sinon le micro enregistrerait ma propre voix
            self.statusBar().showMessage("Je finis de parler…", 3000)
            self.tap.setChecked(False)
            return
        if self._wake_running():
            self._stop_wake(then=self.listen_once)
            return
        self._listening = True
        self.tap.setChecked(True)
        self._set_state("listening", "Parlez maintenant…")
        self._levels = []
        if self.bubble.isVisible() or self.isMinimized():
            self.bubble.show_listening("Je vous écoute…")
        worker = FunctionWorker(self._listen_job, parent=self)
        worker.succeeded.connect(self._on_speech)
        worker.failed.connect(self._on_speech_error)
        self._track(worker)
        worker.start()

    def _on_mic_level(self, level: float) -> None:
        if not self._listening:
            return
        self.reactor.set_level(level)
        self.bubble.set_level(level)
        self._levels = (self._levels + [level])[-48:]
        self.entry_wave.set_samples(self._levels)

    def _listen_job(self):
        text = self.stt.listen_once()
        return text, list(self.stt.last_levels), self.stt.last_prosody

    def _on_speech(self, payload) -> None:
        text, levels, prosody = payload
        self._listening = False
        self.tap.setChecked(False)
        self._show_capture(levels)
        self._show_prosody(prosody)
        self._voice_turn = True
        self._set_state("idle", "")
        self.send_message(text)

    def _show_prosody(self, prosody) -> str:
        """Show the intonation measured on the real capture; returns the short label."""
        if prosody is None:
            return ""
        self.statusBar().showMessage(f"Intonation (heuristique) : {prosody.summary()}", 8000)
        return "" if prosody.label == "indéterminée" else f"Intonation : {prosody.label}"

    def _on_speech_error(self, message: str) -> None:
        self._listening = False
        self.tap.setChecked(False)
        self._set_state("idle", "")
        if message == MIC_MISSING_MESSAGE or "Microphone" in message:
            # Missing microphone or PyAudio: stop every retry loop and report it once.
            self._mic_broken = True
            self._continuous = False
            self.tog_continuous.setChecked(False)
            self.tog_wake.setChecked(False)
            self._wake_enabled = False
            self.chat.add_system(message)
            self.statusBar().showMessage("Micro indisponible : écoute désactivée.", 8000)
            self._end_turn()
            return
        silent = "Aucune parole" in message
        retry = self._continuous and (silent or "non comprise" in message)
        if silent:
            # Silence is normal while listening continuously: no chat line per attempt.
            self.statusBar().showMessage("Aucune parole détectée — j'écoute encore.", 3000)
        else:
            self.chat.add_system(message)
        if self._continuous and not retry:
            self._continuous = False
            self.tog_continuous.setChecked(False)
        elif retry:
            self._maybe_continue()
        else:
            self._end_turn()

    def _show_capture(self, levels: list[float]) -> None:
        self.entry_wave.set_samples(levels)
        self.spectrum.set_samples(levels)
        if levels:
            self.entry_label.setText(f"Dernière capture : {len(levels)} segments · "
                                     f"niveau de crête relatif (100 %)")
            self.spectrum_label.setText("Dernière capture vocale")
        else:
            self.entry_label.setText("Aucune donnée audio capturée")

    def _maybe_continue(self) -> None:
        if self._continuous and not self._listening:
            self.listen_once()
        else:
            self._end_turn()

    def _on_mute(self, checked: bool) -> None:
        self._muted = checked
        self.settings.update(muted=checked)
        self.statusBar().showMessage("Sortie vocale coupée." if checked else "Sortie vocale rétablie.", 3000)

    def _on_continuous(self, checked: bool) -> None:
        self._continuous = checked
        self.settings.update(continuous_listening=checked)
        if checked and not self._listening:
            self.listen_once()

    # ================================================================ wake word
    def _wake_running(self) -> bool:
        return self._wake is not None and self._wake.isRunning()

    def _start_wake(self) -> None:
        if not self._wake_enabled or not self.voice_status.stt or self._listening or self._mic_broken:
            return
        if self._wake_running() or self._continuous:
            return
        self._wake = WakeWordListener(self.settings.settings.language, parent=self)
        self._wake.detected.connect(self._on_wake_word)
        self._wake.status.connect(lambda m: self.statusBar().showMessage(m, 4000))
        self._wake.failed.connect(self._on_wake_failed)
        self._wake.start()

    def _stop_wake(self, then=None) -> None:
        """Ask the listener to stop; ``then`` runs on the GUI thread once it has."""
        if not self._wake_running():
            if then:
                then()
            return
        self._pending_after_wake = then
        self._wake.stop()
        QTimer.singleShot(100, self._poll_wake_stopped)

    def _poll_wake_stopped(self) -> None:
        if self._wake_running():
            QTimer.singleShot(100, self._poll_wake_stopped)
            return
        then, self._pending_after_wake = self._pending_after_wake, None
        if then:
            then()

    def _on_wake_word(self, command: str) -> None:
        self.bubble.show_listening("Je vous écoute…")
        self.bubble.set_info(self._show_prosody(self._wake.last_prosody if self._wake else None))
        self._voice_turn = True
        if command:
            self.send_message(command)
        elif self.voice_status.tts and not self._muted:
            # « Jarvis » seul : je réponds, puis j'écoute (une fois ma phrase finie)
            self.bubble.start_speaking("Oui, Monsieur ?")
            self._set_state("speaking", "Oui, Monsieur ?")
            self._stop_wake(then=lambda: self._speak_async("Oui, Monsieur ?", then=self.listen_once))
        else:
            self.listen_once()

    def _on_wake_failed(self, message: str) -> None:
        if "Microphone" in message:
            # Same rule as _on_speech_error: no microphone means no retry loop.
            self._mic_broken = True
            self._wake_enabled = False
            self.tog_wake.setChecked(False)
        self.chat.add_system(message)
        self.statusBar().showMessage(message, 6000)

    def _end_turn(self) -> None:
        """Called when an exchange is over: hide the bubble and listen for "Jarvis" again."""
        self.bubble.dismiss()
        if self.reactor.state != "error":
            self._set_state("idle", "")
        self._start_wake()

    def _on_wake_toggle(self, checked: bool) -> None:
        self._wake_enabled = checked
        self.settings.update(wake_word_enabled=checked)
        if checked:
            self._start_wake()
        else:
            self._stop_wake()
            self.bubble.dismiss()
        self.statusBar().showMessage(
            "Mot-clé « Jarvis » activé." if checked else "Mot-clé « Jarvis » désactivé.", 3000)

    def _on_voice_toggle(self, checked: bool) -> None:
        self.settings.update(voice_enabled=checked)
        self.settings_page.load_from_settings()

    def _on_standby(self, checked: bool) -> None:
        self.reactor.set_animated(not checked)
        self.reactor_small.set_animated(not checked)
        self.btn_standby.setText("Réveil" if checked else "Veille")

    # ================================================================ actions
    def run_diagnostic(self) -> None:
        result = self.actions.run("etat_systeme")
        self.chat.add_system(result.message)
        self.refresh_command_log()

    def refresh_command_log(self) -> None:
        self.cmd_log.clear()
        for entry in self.memory.recent_actions(30):
            stamp = str(entry["created_at"])[11:16]
            mark = "OK" if entry["success"] else "ÉCHEC"
            item = QListWidgetItem(f"{stamp}  {entry['action']} — {mark}")
            item.setToolTip(entry["result"])
            self.cmd_log.addItem(item)

    def open_memory_dialog(self) -> None:
        dialog = HistoryDialog(self.memory, self)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        if accepted and dialog.selected_id is None:
            self.new_conversation()
        elif accepted:
            self._show_conversation(dialog.selected_id)
            self.pages.setCurrentIndex(0)
        ids = {c["id"] for c in self.memory.list_conversations(limit=10_000)}
        if self.assistant.conversation_id not in ids:     # conversation courante supprimée
            self.new_conversation()

    def _restore_transcript(self) -> None:
        """Au démarrage : reprendre la dernière transcription enregistrée."""
        for conv in self.memory.list_conversations():
            if self.memory.get_messages(conv["id"], limit=1):
                self._show_conversation(conv["id"])
                return
        self.assistant.new_conversation()
        self._set_state("idle", "")

    def _show_conversation(self, conv_id: int) -> None:
        self.chat.clear_view()
        for m in self.assistant.load_conversation(conv_id)[-60:]:
            stamp = m["created_at"][11:16]
            if m["role"] == "user":
                self.chat.add_user(m["content"], stamp)
            elif m["role"] == "assistant":
                self.chat.add_assistant(m["content"], stamp)
            else:
                self.chat.add_system(m["content"])
        self._set_state("idle", "")

    def new_conversation(self) -> None:
        self.assistant.new_conversation()
        self.chat.clear_view()
        self.chat.add_system("Nouvelle conversation")

    def export_current(self) -> None:
        if self.assistant.conversation_id is None:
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

    # ================================================================ telemetry
    def _refresh_capabilities(self) -> None:
        """Capacités réelles : chaque ligne reflète l'état mesuré, sans valeur de remplacement."""
        v = self.voice_status
        if not v.tts:
            speech = f"Parole : indisponible ({v.tts_reason})"
        elif self._muted:
            speech = "Parole : disponible · coupée (muet activé)"
        elif not self.settings.settings.voice_enabled:
            speech = "Parole : disponible · désactivée dans les réglages (les questions vocales restent lues)"
        else:
            speech = "Parole : active (pyttsx3)"
        mic = "Micro : " + ("disponible" if v.stt else f"indisponible ({v.stt_reason})")
        if not self.chat.pc_toggle.isChecked():
            pc = "Contrôle du PC : désactivé (bouton « Contrôle PC » du chat)"
        elif self.pc.status is None:
            pc = "Contrôle du PC : activé · vérification en cours…"
        else:
            st = self.pc.status
            pc = ("Contrôle du PC : activé · " + ("prêt" if st.ready else "non prêt") +
                  f" · {st.ollama_text} · {st.model_text} · arrêt d'urgence : "
                  + (st.estop_text if st.estop_ok else "indisponible"))
        self.tel_caps.setText(f"{speech}\n{mic}\n{pc}")

    def _on_snapshot(self, snap) -> None:
        self._refresh_capabilities()
        self.ring_cpu.set_value(snap.cpu_percent)
        self.ring_ram.set_value(snap.ram_percent)
        disk = format_value(snap.disk_percent)
        if snap.disk_free_gb is not None:
            disk += f" · {snap.disk_free_gb:.0f} Go libres"
        self.disk_label.setText(f"Disque : {disk}")
        if snap.ram_used_gb is not None and snap.ram_total_gb is not None:
            self.ring_ram.caption = f"MÉMOIRE {snap.ram_used_gb:.1f}/{snap.ram_total_gb:.1f} Go"
        if snap.uptime_s is not None:
            h, rem = divmod(int(snap.uptime_s), 3600)
            m, s = divmod(rem, 60)
            self.uptime_label.setText(f"Uptime système : {h} h {m:02d} min {s:02d} s")
        if snap.network_online is None:
            net_text, tone = "RÉSEAU : N/A", "warn"
        elif snap.network_online:
            net_text, tone = "RÉSEAU : EN LIGNE", "ok"
        else:
            net_text, tone = "RÉSEAU : HORS LIGNE", "off"
        self.chip_net.set_state(net_text, tone)
        if snap.battery_percent is None:
            self.tel_battery.setText("Batterie : N/A (aucune batterie détectée ou psutil absent)")
        else:
            plug = "branché" if snap.battery_plugged else "sur batterie"
            self.tel_battery.setText(f"Batterie : {snap.battery_percent:.0f} % ({plug})")
        self.tel_proc.setText(f"Processus actifs : {snap.process_count if snap.process_count is not None else 'N/A'}")
        self.reactor.set_activity(snap.cpu_percent)
        self.reactor_small.set_activity(snap.cpu_percent)

    # ================================================================ lifecycle
    def _track(self, worker) -> None:
        self._workers = [w for w in self._workers if w.isRunning()]
        self._workers.append(worker)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
        if self.pc.busy:
            self.pc.emergency_stop()
        self.pc.shutdown()
        if self._wake_running():
            self._wake.stop()
            self._wake.wait(6000)
        self.bubble.close()
        self.answer_card.close()
        self.pc.wait_quick()
        self.poller.stop()
        self.poller.wait(3000)
        for w in self._workers:
            if w.isRunning():
                w.wait(6000)
        try:
            self.memory.close()
        except Exception as exc:  # noqa: BLE001
            log.warning("Memory close error: %s", exc)
        super().closeEvent(event)
