"""
J.A.R.V.I.S. AI - Provider registry
===================================

Every base URL below was checked against the provider's own documentation
(OpenAI-compatible endpoints). Providers whose OpenAI-compatible endpoint could
not be verified are NOT listed (for example Anthropic), rather than guessed.

Models are never hard-coded: the list comes from GET {base}/models at runtime.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    label: str
    base_url: str
    key_env: tuple[str, ...] = ()     # environment variables read as a key source
    requires_key: bool = True
    local: bool = False               # runs on this machine
    filter_available: bool = False    # FreeLLMAPI: ?available=true
    note: str = ""


PROVIDERS: tuple[ProviderSpec, ...] = (
    ProviderSpec("freellmapi", "FreeLLMAPI", "http://127.0.0.1:31415/v1",
                 ("JARVIS_FREELLMAPI_KEY", "FREELLMAPI_API_KEY"),
                 requires_key=True, local=True, filter_available=True,
                 note="Proxy OpenAI-compatible (bureau 31415 ou auto-hébergé 3001)"),
    ProviderSpec("ollama", "Ollama (local)", "http://localhost:11434/v1",
                 (), requires_key=False, local=True,
                 note="Serveur local, sans clé"),
    ProviderSpec("google", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai/",
                 ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
                 note="Endpoint OpenAI-compatible de Google AI Studio"),
    ProviderSpec("groq", "Groq", "https://api.groq.com/openai/v1",
                 ("GROQ_API_KEY",)),
    ProviderSpec("openrouter", "OpenRouter", "https://openrouter.ai/api/v1",
                 ("OPENROUTER_API_KEY",)),
    ProviderSpec("deepseek", "DeepSeek", "https://api.deepseek.com",
                 ("DEEPSEEK_API_KEY",)),
    ProviderSpec("mistral", "Mistral AI", "https://api.mistral.ai/openai/v1",
                 ("MISTRAL_API_KEY",)),
    ProviderSpec("xai", "xAI (Grok)", "https://api.x.ai/v1",
                 ("XAI_API_KEY",)),
    ProviderSpec("cerebras", "Cerebras", "https://api.cerebras.ai/v1",
                 ("CEREBRAS_API_KEY",)),
    ProviderSpec("together", "Together AI", "https://api.together.ai/v1",
                 ("TOGETHER_API_KEY",)),
    ProviderSpec("nvidia", "NVIDIA NIM", "https://integrate.api.nvidia.com/v1",
                 ("NVIDIA_API_KEY",)),
    ProviderSpec("openai", "OpenAI", "https://api.openai.com/v1",
                 ("OPENAI_API_KEY",)),
)


def find_spec(provider_id: str) -> ProviderSpec | None:
    for spec in PROVIDERS:
        if spec.id == provider_id:
            return spec
    return None


def env_vars_for(provider_id: str) -> tuple[str, ...]:
    spec = find_spec(provider_id)
    return spec.key_env if spec else ()
