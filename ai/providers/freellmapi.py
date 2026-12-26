"""
J.A.R.V.I.S. AI - FreeLLMAPI provider
=====================================

Implements the official FreeLLMAPI OpenAI-compatible proxy protocol
(source: github.com/tashfeenahmed/freellmapi, docs/en/api/01-rest-api.md):

  * Base URL       : http://localhost:3001/v1  (self-hosted default)
                     http://127.0.0.1:31415/v1 (desktop app default)
  * Auth           : Authorization: Bearer <unified key>
  * Chat           : POST {base}/chat/completions
                     body {model, messages, temperature, max_tokens, stream}
  * Models         : GET {base}/models   (?available=true -> callable only)
  * Streaming      : SSE "data: {...}" lines ending with "data: [DONE]"
  * Errors         : 401 invalid key, 429 quota_exceeded (Retry-After), 5xx
  * Routing header : X-Routed-Via reveals the upstream provider/model

No response is fabricated: every value returned comes from the HTTP reply.
"""
from __future__ import annotations

import json
import time
from typing import Iterator

import requests

from ai.providers.base import AIProvider, ChatMessage, ChatResult, ConnectionReport
from core.exceptions import (
    ProviderAuthError,
    ProviderError,
    ProviderRateLimitError,
    ProviderTimeoutError,
)
from core.logger import get_logger, sanitise

log = get_logger("ai.freellmapi")


class FreeLLMAPIProvider(AIProvider):
    name = "FreeLLMAPI"

    def __init__(self, base_url: str, api_key: str | None, model: str = "auto",
                 timeout_s: int = 60, max_retries: int = 2,
                 temperature: float = 0.7, max_tokens: int = 1024,
                 session: requests.Session | None = None):
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = (api_key or "").strip()
        self.model = model or "auto"
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.session = session or requests.Session()
        self.last_routed_via = ""

    # ------------------------------------------------------------------
    def _headers(self) -> dict:
        if not self.api_key:
            raise ProviderAuthError(
                "Clé API FreeLLMAPI absente. Renseignez-la dans Paramètres > Clé API.",
                provider=self.name, status_code=401)
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _url(self, path: str) -> str:
        return f"{self.base_url}/{path.lstrip('/')}"

    def _raise_for_status(self, resp: requests.Response) -> None:
        if resp.status_code < 400:
            return
        body = sanitise(resp.text[:500]) if resp.text else ""
        if resp.status_code == 401:
            raise ProviderAuthError(
                "Clé API refusée par FreeLLMAPI (401).", status_code=401,
                provider=self.name, response=body)
        if resp.status_code == 429:
            retry = resp.headers.get("Retry-After", "?")
            raise ProviderRateLimitError(
                f"Quota FreeLLMAPI atteint (429). Réessayez dans {retry} s.",
                status_code=429, provider=self.name, response=body)
        raise ProviderError(
            f"Erreur FreeLLMAPI HTTP {resp.status_code}.",
            status_code=resp.status_code, provider=self.name, response=body)

    def _request(self, method: str, path: str, **kwargs) -> requests.Response:
        headers = self._headers()
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = self.session.request(
                    method, self._url(path), headers=headers,
                    timeout=self.timeout_s, **kwargs)
                if resp.status_code >= 500 and attempt < self.max_retries:
                    time.sleep(min(2 ** attempt, 8))
                    continue
                return resp
            except requests.Timeout as exc:
                last_exc = exc
                log.warning("FreeLLMAPI timeout (attempt %s)", attempt + 1)
            except requests.ConnectionError as exc:
                last_exc = exc
                log.warning("FreeLLMAPI connection error (attempt %s): %s",
                            attempt + 1, sanitise(str(exc)))
                if attempt < self.max_retries:
                    time.sleep(min(2 ** attempt, 8))
        # ConnectTimeout is both a ConnectionError and a Timeout: a server that
        # cannot be reached (refused or unreachable, often a timeout on Windows)
        # must be reported as "unreachable", so ConnectionError is checked first.
        if isinstance(last_exc, requests.ConnectionError):
            raise ProviderError(
                "Impossible de joindre FreeLLMAPI. Vérifiez que le proxy est démarré "
                f"et que l'URL est correcte ({self.base_url}).", provider=self.name)
        if isinstance(last_exc, requests.Timeout):
            raise ProviderTimeoutError(
                f"Délai dépassé ({self.timeout_s} s) en attendant FreeLLMAPI.",
                provider=self.name)
        raise ProviderError(
            "Impossible de joindre FreeLLMAPI. Vérifiez que le proxy est démarré "
            f"et que l'URL est correcte ({self.base_url}).", provider=self.name)

    # ------------------------------------------------------------------
    def test_connection(self) -> ConnectionReport:
        """Real connectivity + authentication test using GET /models."""
        start = time.perf_counter()
        try:
            models = self.list_models()
        except ProviderAuthError as exc:
            return ConnectionReport(False, str(exc), status_code=401)
        except ProviderRateLimitError as exc:
            return ConnectionReport(False, str(exc), status_code=429)
        except ProviderError as exc:
            return ConnectionReport(False, str(exc), status_code=exc.status_code)
        latency = int((time.perf_counter() - start) * 1000)
        return ConnectionReport(
            True,
            f"Connexion FreeLLMAPI réussie ({len(models)} modèle(s) disponible(s)).",
            latency_ms=latency, models_count=len(models), status_code=200)

    def list_models(self, available_only: bool = True) -> list[str]:
        params = {"available": "true"} if available_only else None
        resp = self._request("GET", "models", params=params)
        self._raise_for_status(resp)
        try:
            payload = resp.json()
        except ValueError as exc:
            raise ProviderError("Réponse /models invalide (JSON attendu).",
                                provider=self.name) from exc
        items = payload.get("data", []) if isinstance(payload, dict) else []
        return [m.get("id", "") for m in items if isinstance(m, dict) and m.get("id")]

    def _payload(self, messages: list[ChatMessage], stream: bool) -> dict:
        return {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "stream": stream,
        }

    def chat(self, messages: list[ChatMessage]) -> ChatResult:
        resp = self._request("POST", "chat/completions",
                             json=self._payload(messages, stream=False))
        self._raise_for_status(resp)
        routed = resp.headers.get("X-Routed-Via", "")
        self.last_routed_via = routed
        try:
            data = resp.json()
            choice = data["choices"][0]
            text = choice["message"]["content"] or ""
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError("Réponse FreeLLMAPI inattendue.", provider=self.name) from exc
        return ChatResult(
            text=text,
            model=data.get("model", ""),
            routed_via=routed,
            finish_reason=choice.get("finish_reason") or "",
            usage=data.get("usage") or {},
        )

    def stream_chat(self, messages: list[ChatMessage]) -> Iterator[str]:
        headers = self._headers()
        try:
            resp = self.session.post(
                self._url("chat/completions"), headers=headers,
                json=self._payload(messages, stream=True),
                timeout=self.timeout_s, stream=True)
        except requests.Timeout as exc:
            raise ProviderTimeoutError("Délai dépassé (streaming).", provider=self.name) from exc
        except requests.ConnectionError as exc:
            raise ProviderError("Connexion à FreeLLMAPI impossible.", provider=self.name) from exc
        with resp:
            self._raise_for_status(resp)
            self.last_routed_via = resp.headers.get("X-Routed-Via", "")
            for raw in resp.iter_lines(decode_unicode=True):
                if not raw or not raw.startswith("data:"):
                    continue
                data = raw[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                except ValueError:
                    continue
                delta = (chunk.get("choices") or [{}])[0].get("delta") or {}
                piece = delta.get("content")
                if piece:
                    yield piece
