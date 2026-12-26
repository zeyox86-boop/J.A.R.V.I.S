"""
J.A.R.V.I.S. AI - Historique des transcriptions
===============================================

Toutes les conversations (voix, texte, actions sur le PC) enregistrées dans la
base SQLite de l'application : relire, rechercher, exporter, reprendre.
"""
from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QLineEdit, QListWidget, QMessageBox,
    QPlainTextEdit, QPushButton, QVBoxLayout,
)

from config import paths
from memory.database import MemoryStore

_WHO = {"user": "Vous", "assistant": "J.A.R.V.I.S.", "system": "Système"}


def transcript_text(memory: MemoryStore, conv_id: int) -> str:
    return "\n\n".join(
        f"[{m['created_at'].replace('T', ' ')}] {_WHO.get(m['role'], m['role'])} : {m['content']}"
        for m in memory.get_messages(conv_id))


class HistoryDialog(QDialog):
    def __init__(self, memory: MemoryStore, parent=None):
        super().__init__(parent)
        self.memory = memory
        self.selected_id: int | None = None
        self._ids: list[int] = []
        self.setWindowTitle("Historique des transcriptions")
        self.resize(900, 560)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Rechercher dans les transcriptions…")
        self.search.textChanged.connect(lambda _t: self._reload())
        self.list = QListWidget()
        self.list.setMaximumWidth(320)
        self.list.currentRowChanged.connect(lambda _r: self._preview())
        self.list.itemDoubleClicked.connect(lambda *_: self._open())
        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)

        buttons = QHBoxLayout()
        for label, handler in (("Reprendre", self._open), ("Nouvelle", self._new),
                               ("Exporter (.txt)", self._export), ("Supprimer", self._delete)):
            button = QPushButton(label)
            button.clicked.connect(handler)
            if label == "Supprimer":
                button.setProperty("role", "danger")
            buttons.addWidget(button)

        body = QHBoxLayout()
        body.addWidget(self.list)
        body.addWidget(self.view, 1)
        layout = QVBoxLayout(self)
        layout.addWidget(self.search)
        layout.addLayout(body, 1)
        layout.addLayout(buttons)
        self._reload()

    def _reload(self) -> None:
        needle = self.search.text().strip()
        wanted = None
        if needle:
            wanted = {m["conversation_id"] for m in self.memory.search_messages(needle, limit=500)}
        self.list.clear()
        self._ids = []
        for c in self.memory.list_conversations(limit=500):
            if wanted is not None and c["id"] not in wanted:
                continue
            if not self.memory.get_messages(c["id"], limit=1):
                continue
            self._ids.append(c["id"])
            self.list.addItem(f"{c['updated_at'][:16].replace('T', ' ')}  {c['title']}")
        if self._ids:
            self.list.setCurrentRow(0)
        self._preview()

    def _current(self) -> int | None:
        row = self.list.currentRow()
        return self._ids[row] if 0 <= row < len(self._ids) else None

    def _preview(self) -> None:
        conv = self._current()
        self.view.setPlainText("" if conv is None else transcript_text(self.memory, conv))

    def _open(self) -> None:
        conv = self._current()
        if conv is not None:
            self.selected_id = conv
            self.accept()

    def _new(self) -> None:
        self.selected_id = None
        self.accept()

    def _export(self) -> None:
        conv = self._current()
        if conv is None:
            return
        default = str(paths.get_exports_dir() / f"transcription_{conv}.txt")
        path, _ = QFileDialog.getSaveFileName(self, "Exporter", default, "Texte (*.txt)")
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(transcript_text(self.memory, conv))

    def _delete(self) -> None:
        conv = self._current()
        if conv is None:
            return
        if QMessageBox.question(self, "Supprimer", "Supprimer définitivement cette transcription ?") \
                == QMessageBox.StandardButton.Yes:
            self.memory.delete_conversation(conv)
            self._reload()
