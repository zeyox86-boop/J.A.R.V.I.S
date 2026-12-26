"""
J.A.R.V.I.S. AI - FreeLLMAPI provider
=====================================

FreeLLMAPI is an OpenAI-compatible proxy (github.com/tashfeenahmed/freellmapi):

  * Base URL : http://127.0.0.1:31415/v1 (desktop app) or http://localhost:3001/v1 (self-hosted)
  * Auth     : Authorization: Bearer freellmapi-<unified key>
  * Models   : GET {base}/models?available=true  (only callable models)
  * Routing  : response header X-Routed-Via tells which upstream served the answer

The generic OpenAI-compatible client implements the protocol; this class only
sets FreeLLMAPI's identity and its key/filter requirements.
"""
from __future__ import annotations

from ai.providers.openai_compat import OpenAICompatibleProvider


class FreeLLMAPIProvider(OpenAICompatibleProvider):
    name = "FreeLLMAPI"
    requires_key = True
    filter_available = True
