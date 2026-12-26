# Intégration FreeLLMAPI

Source : documentation officielle du projet `tashfeenahmed/freellmapi`
(README et `docs/en/api/01-rest-api.md`).

| Élément | Valeur implémentée |
|---|---|
| Type | Proxy compatible OpenAI, auto-hébergé |
| URL de base | `http://localhost:3001/v1` (défaut) ou `http://127.0.0.1:31415/v1` (application de bureau) |
| Authentification | `Authorization: Bearer <clé unifiée>` (clé générée dans la page *Keys* du tableau de bord) |
| Test de connexion | `GET {base}/models?available=true` |
| Chat | `POST {base}/chat/completions` avec `model`, `messages`, `temperature`, `max_tokens`, `stream` |
| Streaming | Lignes SSE `data: {...}` terminées par `data: [DONE]` |
| Routage | En-tête `X-Routed-Via` affiché dans la barre d'état et enregistré avec le message |
| Erreurs | 401 clé refusée · 429 quota (`Retry-After`) · 5xx avec nouvelles tentatives · délai dépassé |

Modèle : `auto` (routage automatique) ou identifiant précis renvoyé par `/models`.

Le client est dans `ai/providers/freellmapi.py`, les tests dans `tests/test_provider.py`.
