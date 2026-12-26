"""
Client HTTP pour Ollama (modèle local). Aucune clé API : tout reste sur la machine.

API utilisée : GET /api/tags (modèles installés) et POST /api/chat (avec format JSON).
"""
from __future__ import annotations

import base64
import json
from io import BytesIO
from typing import Any

import requests
from PIL import Image


class OllamaError(RuntimeError):
    pass


class OllamaClient:
    def __init__(self, base_url: str, timeout_s: float = 120.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s

    def models(self) -> list[str]:
        try:
            resp = requests.get(f"{self.base_url}/api/tags", timeout=5)
        except requests.RequestException as exc:
            raise OllamaError(
                f"Ollama injoignable sur {self.base_url}. Lancez l'application Ollama.") from exc
        if resp.status_code != 200:
            raise OllamaError(f"Ollama a répondu HTTP {resp.status_code} sur /api/tags.")
        data = resp.json()
        return [m.get("name", "") for m in data.get("models", [])]

    def has_model(self, name: str) -> bool:
        wanted = name.strip()
        if not wanted:
            return False
        installed = self.models()
        return any(m == wanted or m == wanted + ":latest" or m.split(":")[0] == wanted
                   for m in installed)

    def chat_json(self, model: str, messages: list[dict[str, Any]]) -> dict[str, Any]:
        """Envoie la conversation et renvoie l'objet JSON produit par le modèle."""
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.1},
        }
        try:
            resp = requests.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout_s)
        except requests.RequestException as exc:
            raise OllamaError(f"Appel Ollama impossible : {exc}") from exc
        if resp.status_code != 200:
            raise OllamaError(f"Ollama HTTP {resp.status_code} : {resp.text[:200]}")
        content = resp.json().get("message", {}).get("content", "")
        try:
            parsed = json.loads(content)
        except ValueError as exc:
            raise OllamaError(f"Réponse du modèle non JSON : {content[:200]!r}") from exc
        if not isinstance(parsed, dict):
            raise OllamaError("La réponse du modèle n'est pas un objet JSON.")
        return parsed

    def describe_image(self, model: str, question: str, image: Image.Image) -> str:
        """Pose une question sur une capture d'écran à un modèle de vision."""
        buf = BytesIO()
        image.convert("RGB").save(buf, format="PNG")
        encoded = base64.b64encode(buf.getvalue()).decode("ascii")
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": question, "images": [encoded]}],
            "stream": False,
            "options": {"temperature": 0.0},
        }
        try:
            resp = requests.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout_s)
        except requests.RequestException as exc:
            raise OllamaError(f"Appel vision impossible : {exc}") from exc
        if resp.status_code != 200:
            raise OllamaError(f"Vision HTTP {resp.status_code}")
        return resp.json().get("message", {}).get("content", "").strip()
