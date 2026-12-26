"""
J.A.R.V.I.S. AI - Chat panel
============================

Shows the conversation, streams the assistant's answer token by token and
lets the user type or speak a message.
"""
from __future__ import annotations

from datetime import datetime
from html import escape

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextEdit, QVBoxLayout, QWidget,
)

from interface.theme import ARC_BLUE, ARC_GOLD, TEXT


class ChatWidget(QWidget):
    send_requested = Signal(str)
    voice_requested = Signal()
    stop_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._streaming = False
        self._stream_buffer = ""

        self.view = QTextEdit()
        self.view.setReadOnly(True)
        self.view.setAcceptRichText(True)

        self.input = QLineEdit()
        self.input.setPlaceholderText("Tapez ou dites une commande…")
        self.input.returnPressed.connect(self._on_send)

        self.send_btn = QPushButton("Envoyer")
        self.send_btn.clicked.connect(self._on_send)
        self.voice_btn = QPushButton("Parler")
        self.voice_btn.setToolTip("Dictée vocale (microphone)")
        self.voice_btn.clicked.connect(self.voice_requested.emit)
        self.stop_btn = QPushButton("Arrêter")
        self.stop_btn.setProperty("role", "danger")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_requested.emit)

        # Contrôle du PC : off by default; emergency stop is always enabled.
        self.pc_toggle = QPushButton("Contrôle PC")
        self.pc_toggle.setCheckable(True)
        self.pc_toggle.setChecked(False)
        self.pc_toggle.setToolTip("Quand activé, les messages sont exécutés sur ce PC (souris, clavier, fenêtres). "
                                  "Chaque action sensible demande une confirmation.")
        self.estop_btn = QPushButton("ARRÊT D'URGENCE")
        self.estop_btn.setProperty("role", "danger")
        self.estop_btn.setToolTip("Interrompt immédiatement le contrôle du PC (raccourci : Ctrl+Alt+X)")
        self.pc_hint = QLabel("Contrôle du PC désactivé : les messages restent dans le chat.")
        self.pc_hint.setProperty("role", "dim")
        self.pc_hint.setWordWrap(True)
        self.pc_toggle.toggled.connect(self._on_pc_toggle_hint)

        for b in (self.send_btn, self.voice_btn, self.stop_btn, self.pc_toggle, self.estop_btn):
            b.setObjectName("small")
        row = QHBoxLayout()
        row.addWidget(self.input, 1)
        row.addWidget(self.send_btn)

        pc_row = QHBoxLayout()
        for b in (self.voice_btn, self.stop_btn, self.pc_toggle, self.estop_btn):
            pc_row.addWidget(b)
        self.estop_btn.setText("URGENCE")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view, 1)
        layout.addLayout(row)
        layout.addLayout(pc_row)
        layout.addWidget(self.pc_hint)

    def _on_pc_toggle_hint(self, checked: bool) -> None:
        self.pc_hint.setText("Contrôle du PC activé : vos messages agissent sur ce PC."
                             if checked else "Contrôle du PC désactivé : les messages restent dans le chat.")

    # ------------------------------------------------------------------
    def _on_send(self) -> None:
        text = self.input.text().strip()
        if not text or self._streaming:
            return
        self.input.clear()
        self.send_requested.emit(text)

    def set_busy(self, busy: bool) -> None:
        self._streaming = busy
        self.send_btn.setEnabled(not busy)
        self.input.setEnabled(not busy)
        self.voice_btn.setEnabled(not busy)
        self.stop_btn.setEnabled(busy)

    def _stamp(self) -> str:
        return datetime.now().strftime("%H:%M")

    def _bubble(self, who: str, color: str, body: str, stamp: str = "") -> str:
        return (f'<div style="margin:6px 0;">'
                f'<span style="color:{color};font-weight:bold;">{escape(who)}</span>'
                f' <span style="color:#5f8ca3;font-size:10px;">{escape(stamp) or self._stamp()}</span><br>'
                f'<span style="color:{TEXT};">{body}</span></div>')

    def add_user(self, text: str, stamp: str = "") -> None:
        self.view.append(self._bubble("Vous", ARC_GOLD.name(), escape(text).replace("\n", "<br>"), stamp))

    def add_assistant(self, text: str, stamp: str = "") -> None:
        self.view.append(self._bubble("J.A.R.V.I.S.", ARC_BLUE.name(),
                                      escape(text).replace("\n", "<br>"), stamp))

    def add_system(self, text: str) -> None:
        self.view.append(f'<div style="color:#5f8ca3;font-size:11px;margin:4px 0;">'
                         f'— {escape(text)} —</div>')

    def begin_stream(self) -> None:
        self._stream_buffer = ""
        self.set_busy(True)
        self.view.append(f'<div style="margin:6px 0;"><span style="color:{ARC_BLUE.name()};'
                         f'font-weight:bold;">J.A.R.V.I.S.</span> '
                         f'<span style="color:#5f8ca3;font-size:10px;">{self._stamp()}</span></div>')

    def append_chunk(self, piece: str) -> None:
        self._stream_buffer += piece
        cursor = self.view.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText(piece)
        self.view.setTextCursor(cursor)
        self.view.ensureCursorVisible()

    def end_stream(self) -> None:
        self.view.append("")
        self.set_busy(False)

    def clear_view(self) -> None:
        self.view.clear()
