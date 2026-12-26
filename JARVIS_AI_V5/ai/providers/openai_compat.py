"""
J.A.R.V.I.S. AI - Generic OpenAI-compatible chat client
=======================================================

Works with every provider that exposes the OpenAI Chat Completions protocol:

  POST {base}/chat/completions   body {model, messages, temperature, max_tokens, stream}
  GET  {base}/models             list of model ids
  Auth    : Authorization: Bearer <key>   (omitted for keyless local servers)
  Stream  : SSE "data: {...}" lines terminated by "data: [DONE]"

Nothing is fabricated: every value returned comes from the HTTP reply.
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

log = get_logger("ai.openai_compat")


class OpenAICompatibleProvider(AIProvider):
    name = "OpenAI-compatible"
    requires_key = True
    filter_available = False

    def __init__(self, base_url: str, api_key: str | None = None, model: str = "",
                 timeout_s: int = 60, max_retries: int = 2, temperature: float = 0.7,
                 max_tokens: int = 1024, session: requests.Session | None = None, *,
                 name: str | None = None, requires_key: bool | None = None,
                 filter_available: bool | None = None):
        self.base_url = (base_url or "").strip().rstrip("/")
        self.api_key = (api_key or "").strip()
        self.model = (model or "").strip()
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.session = session or requests.Session()
        self.last_routed_via = ""
        self._resolved_model = ""
        if name is not None:
            self.name = name
        if requires_key is not None:
            self.requires_key = requires_key
        if filter_available is not None:
            self.filter_available = filter_available

    # ------------------------------------------------------------------ HTTP
    def _headers(self) -> dict:
        if self.requires_key and not self.api_key:
            raise ProviderAuthError(
                f"Clé API {self.name} absente. Renseignez-la dans Paramètres > Fournisseurs.",
                provider=self.name, status_code=401)
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _url(self, path: str) -> str:
        return f"{self.base_url}/{path.lstrip('/')}"

    def _unreachable(self) -> ProviderError:
        return ProviderError(
            f"Impossible de joindre {self.name}. Vérifiez que le service est démarré "
            f"et que l'adresse est correcte ({self.base_url}).", provider=self.name)

    def _raise_for_status(self, resp: requests.Response) -> None:
        if resp.status_code < 400:
            return
        raw_body = resp.content[:500].decode("utf-8", errors="replace") if resp.content else ""
        body = sanitise(raw_body)
        if resp.status_code == 401:
            raise ProviderAuthError(f"Clé API refusée par {self.name} (401).",
                                    status_code=401, provider=self.name, response=body)
        if resp.status_code == 429:
            retry = resp.headers.get("Retry-After", "?")
            raise ProviderRateLimitError(
                f"Quota {self.name} atteint (429). Réessayez dans {retry} s.",
                status_code=429, provider=self.name, response=body)
        raise ProviderError(f"Erreur {self.name} HTTP {resp.status_code}.",
                            status_code=resp.status_code, provider=self.name, response=body)

    def _request(self, method: str, path: str, **kwargs) -> requests.Response:
        headers = self._headers()
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = self.session.request(method, self._url(path), headers=headers,
                                            timeout=self.timeout_s, **kwargs)
                if resp.status_code >= 500 and attempt < self.max_retries:
                    time.sleep(min(2 ** attempt, 8))
                    continue
                return resp
            except requests.ConnectionError as exc:  # includes ConnectTimeout
                last_exc = exc
                log.warning("%s connection error (attempt %s): %s",
                            self.name, attempt + 1, sanitise(str(exc)))
                if attempt < self.max_retries:
                    time.sleep(min(2 ** attempt, 8))
            except requests.Timeout as exc:
                last_exc = exc
                log.warning("%s timeout (attempt %s)", self.name, attempt + 1)
        if isinstance(last_exc, requests.Timeout) and not isinstance(last_exc, requests.ConnectionError):
            raise ProviderTimeoutError(
                f"Délai dépassé ({self.timeout_s} s) en attendant {self.name}.",
                provider=self.name)
        raise self._unreachable()

    # ------------------------------------------------------------ Public API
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
            True, f"Connexion {self.name} réussie ({len(models)} modèle(s) disponible(s)).",
            latency_ms=latency, models_count=len(models), status_code=200)

    def list_models(self) -> list[str]:
        params = {"available": "true"} if self.filter_available else None
        resp = self._request("GET", "models", params=params)
        self._raise_for_status(resp)
        try:
            payload = resp.json()
        except ValueError as exc:
            raise ProviderError(f"Réponse /models de {self.name} invalide (JSON attendu).",
                                provider=self.name) from exc
        items = payload.get("data", []) if isinstance(payload, dict) else []
        ids: list[str] = []
        for item in items:
            if isinstance(item, dict) and item.get("id"):
                mid = str(item["id"])
                ids.append(mid[len("models/"):] if mid.startswith("models/") else mid)
        return ids

    def _resolve_model(self) -> str:
        """Use the configured model, or the first model the provider reports."""
        if self.model:
            return self.model
        if not self._resolved_model:
            models = self.list_models()
            if not models:
                raise ProviderError(f"Aucun modèle disponible chez {self.name}.", provider=self.name)
            self._resolved_model = models[0]
        return self._resolved_model

    def _payload(self, messages: list[ChatMessage], stream: bool) -> dict:
        return {
            "model": self._resolve_model(),
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "stream": stream,
        }

    def chat(self, messages: list[ChatMessage]) -> ChatResult:
        payload = self._payload(messages, stream=False)
        resp = self._request("POST", "chat/completions", json=payload)
        self._raise_for_status(resp)
        routed = resp.headers.get("X-Routed-Via", "")
        self.last_routed_via = routed
        try:
            data = resp.json()
            choice = data["choices"][0]
            text = choice["message"]["content"] or ""
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"Réponse inattendue de {self.name}.", provider=self.name) from exc
        return ChatResult(
            text=text,
            model=data.get("model", payload["model"]),
            routed_via=routed,
            finish_reason=choice.get("finish_reason") or "",
            usage=data.get("usage") or {},
        )

    def stream_chat(self, messages: list[ChatMessage]) -> Iterator[str]:
        headers = self._headers()
        payload = self._payload(messages, stream=True)
        try:
            resp = self.session.post(self._url("chat/completions"), headers=headers,
                                     json=payload, timeout=self.timeout_s, stream=True)
        except requests.ConnectionError as exc:
            raise self._unreachable() from exc
        except requests.Timeout as exc:
            raise ProviderTimeoutError(f"Délai dépassé (streaming {self.name}).",
                                       provider=self.name) from exc
        with resp:
            self._raise_for_status(resp)
            self.last_routed_via = resp.headers.get("X-Routed-Via", "")
            # Decode explicitly as UTF-8: requests falls back to ISO-8859-1 when a
            # stream has no charset, which turns accents into mojibake.
            for raw_bytes in resp.iter_lines():
                raw = raw_bytes.decode("utf-8", errors="replace").rstrip("\r")
                if not raw or not raw.startswith("data:"):
                    continue
                data = raw[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                except ValueError:
                    continue
                choices = chunk.get("choices") or [{}]
                piece = (choices[0].get("delta") or {}).get("content")
                if piece:
                    yield piece
