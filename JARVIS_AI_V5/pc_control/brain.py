"""
Cerveau de l'agent : demande la prochaine action au modèle local.

* Sans modèle de vision, le modèle ne voit pas l'écran : il ne reçoit que les titres
  de fenêtres et les résultats. Il est alors informé qu'il ne doit pas cliquer à l'aveugle.
* Avec un modèle de vision (paramètre vision_model), chaque décision reçoit la capture d'écran.
"""
from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image

from .ollama_client import OllamaClient
from .logger import get_logger

log = get_logger("brain")


class Brain:
    def __init__(self, client: OllamaClient, text_model: str, vision_model: str,
                 system_prompt: str) -> None:
        self.client = client
        self.text_model = text_model
        self.vision_model = vision_model
        self.system_prompt = system_prompt

    @property
    def sees_screen(self) -> bool:
        return bool(self.vision_model.strip())

    def next_action(self, instruction: str, observation: dict[str, Any],
                    steps: list[dict[str, Any]], context: list[str],
                    screenshot: Image.Image | None = None) -> dict[str, Any]:
        model = self.vision_model if (self.sees_screen and screenshot is not None) else self.text_model
        user_payload = {
            "instruction_utilisateur": instruction,
            "observation": observation,
            "etapes_precedentes": steps[-12:],
            "voit_l_ecran": self.sees_screen and screenshot is not None,
        }
        message: dict[str, Any] = {
            "role": "user",
            "content": json.dumps(user_payload, ensure_ascii=False, indent=1),
        }
        if self.sees_screen and screenshot is not None:
            message["images"] = [_encode_png(screenshot)]

        messages = [{"role": "system", "content": self.system_prompt}]
        for line in context[-6:]:
            messages.append({"role": "system", "content": "Contexte précédent : " + line})
        messages.append(message)

        log.info("Brain request model=%s steps=%d", model, len(steps))
        return self.client.chat_json(model, messages)

    def verify_visually(self, question: str, screenshot: Image.Image) -> str | None:
        """Retourne la réponse du modèle de vision, ou None s'il n'y en a pas."""
        if not self.sees_screen:
            return None
        return self.client.describe_image(self.vision_model, question, screenshot)


def _encode_png(image: Image.Image) -> str:
    import base64
    buf = BytesIO()
    image.convert("RGB").save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def load_prompt(path: Path) -> str:
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"Le prompt système est vide : {path}")
    return text
