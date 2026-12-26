"""
J.A.R.V.I.S. AI - Assistant orchestrator
========================================

Glues together: system prompt file, conversation memory, the FreeLLMAPI
provider, and the action manager. It never invents an answer: if the provider
fails, the error is returned to the caller as-is.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterator

from ai.providers.base import AIProvider, ChatMessage, ChatResult
from config import paths
from core.exceptions import ConfigError, ProviderError
from core.logger import get_logger
from memory.database import MemoryStore

log = get_logger("assistant")

FALLBACK_PROMPT = (
    "Tu es J.A.R.V.I.S., assistant personnel. Tu réponds en français, "
    "avec politesse et précision."
)


def load_system_prompt(file_name: str = "system_prompt.txt") -> str:
    """Read the editable prompt from the user config dir first, then the bundled default."""
    candidates = [paths.get_config_dir() / file_name,
                  paths.get_bundled_config_dir() / file_name]
    for path in candidates:
        if path.exists():
            text = path.read_text(encoding="utf-8").strip()
            if text:
                return text
    log.warning("No system prompt file found; using minimal fallback prompt.")
    return FALLBACK_PROMPT


class Assistant:
    def __init__(self, provider: AIProvider, memory: MemoryStore,
                 system_prompt: str, context_messages: int = 12) -> None:
        self.provider = provider
        self.memory = memory
        self.system_prompt = system_prompt
        self.context_messages = context_messages
        self.conversation_id: int | None = None

    # ------------------------------------------------------------------
    def new_conversation(self, title: str = "Nouvelle conversation") -> int:
        self.conversation_id = self.memory.create_conversation(title)
        return self.conversation_id

    def load_conversation(self, conv_id: int) -> list[dict]:
        self.conversation_id = conv_id
        return self.memory.get_messages(conv_id)

    def _build_messages(self, user_text: str) -> list[ChatMessage]:
        if self.conversation_id is None:
            self.new_conversation(title=user_text[:60] or "Conversation")
        history = self.memory.get_messages(self.conversation_id, limit=self.context_messages or None)
        messages = [ChatMessage("system", self.system_prompt)]
        messages += [ChatMessage(m["role"], m["content"])
                     for m in history if m["role"] in ("user", "assistant")]
        messages.append(ChatMessage("user", user_text))
        return messages

    def _maybe_rename(self, user_text: str) -> None:
        msgs = self.memory.get_messages(self.conversation_id)
        if len(msgs) == 0:
            self.memory.rename_conversation(self.conversation_id, user_text[:60])

    def ask(self, user_text: str) -> ChatResult:
        """Synchronous request/response. Stores both turns only on success."""
        text = user_text.strip()
        if not text:
            raise ProviderError("Message vide.")
        messages = self._build_messages(text)
        result = self.provider.chat(messages)
        self._maybe_rename(text)
        self.memory.add_message(self.conversation_id, "user", text)
        self.memory.add_message(self.conversation_id, "assistant", result.text,
                                routed_via=result.routed_via)
        return result

    def ask_stream(self, user_text: str,
                   on_chunk: Callable[[str], None] | None = None) -> Iterator[str]:
        text = user_text.strip()
        if not text:
            raise ProviderError("Message vide.")
        messages = self._build_messages(text)
        chunks: list[str] = []
        try:
            for piece in self.provider.stream_chat(messages):
                chunks.append(piece)
                if on_chunk:
                    on_chunk(piece)
                yield piece
        except GeneratorExit:
            # « Arrêter » : on garde dans la transcription ce qui a déjà été dit.
            if chunks:
                self.record(text, "".join(chunks) + " […]")
            raise
        full = "".join(chunks)
        if not full:
            raise ProviderError("FreeLLMAPI a renvoyé une réponse vide.")
        self._maybe_rename(text)
        self.memory.add_message(self.conversation_id, "user", text)
        self.memory.add_message(self.conversation_id, "assistant", full,
                                routed_via=getattr(self.provider, "last_routed_via", ""))


    def record(self, user_text: str, reply: str, routed_via: str = "", role: str = "assistant") -> None:
        """Enregistre un échange qui n'est pas passé par le chat IA (action PC, erreur)."""
        if self.conversation_id is None:
            self.new_conversation(title=user_text[:60] or "Conversation")
        self._maybe_rename(user_text)
        self.memory.add_message(self.conversation_id, "user", user_text)
        self.memory.add_message(self.conversation_id, role, reply, routed_via=routed_via)


def check_prompt_file(file_name: str = "system_prompt.txt") -> Path:
    path = paths.get_config_dir() / file_name
    if not path.exists():
        bundled = paths.get_bundled_config_dir() / file_name
        if not bundled.exists():
            raise ConfigError(f"Fichier de prompt introuvable : {file_name}")
        path.write_text(bundled.read_text(encoding="utf-8"), encoding="utf-8")
    return path
