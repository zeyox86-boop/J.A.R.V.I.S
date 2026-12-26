"""
J.A.R.V.I.S. AI - Provider interface
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Iterator


@dataclass
class ChatMessage:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass
class ChatResult:
    text: str
    model: str = ""
    routed_via: str = ""      # value of the X-Routed-Via header when provided
    finish_reason: str = ""
    usage: dict = field(default_factory=dict)


class AIProvider(ABC):
    name: str = "base"

    @abstractmethod
    def test_connection(self) -> "ConnectionReport":
        ...

    @abstractmethod
    def list_models(self) -> list[str]:
        ...

    @abstractmethod
    def chat(self, messages: list[ChatMessage]) -> ChatResult:
        ...

    @abstractmethod
    def stream_chat(self, messages: list[ChatMessage]) -> Iterator[str]:
        ...


@dataclass
class ConnectionReport:
    ok: bool
    message: str
    latency_ms: int = 0
    models_count: int = 0
    status_code: int | None = None
