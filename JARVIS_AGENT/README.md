# JARVIS Agent — agent informatique autonome pour Windows 11

Un agent qui **agit** sur votre PC : il observe l'écran, ouvre des applications, clique,
écrit, gère des fichiers et envoie des messages (après votre confirmation). Il fonctionne
avec un modèle **local** (Ollama) : aucune clé API payante, rien ne quitte la machine
sauf les requêtes de reconnaissance vocale Google si vous les utilisez.

## Ce que l'agent peut faire

| Domaine | Actions réelles |
|---|---|
| Bureau | observer les fenêtres ouvertes, capturer l'écran, cliquer, double-cliquer, écrire (accents compris), raccourcis clavier, mettre une fenêtre au premier plan, fermer une fenêtre (avec confirmation) |
| Applications | ouvrir Bloc-notes, Explorateur, Calculatrice, Paint directement ; toute autre application installée (Chrome, Discord, WhatsApp…) via la recherche Windows |
| Messagerie | envoyer un message à un contact (WhatsApp, Discord) après **confirmation** et vérification |
| Fichiers | créer un dossier, déplacer, renommer, rechercher, supprimer (**Corbeille**, avec confirmation) — uniquement dans les dossiers autorisés |
| Web | ouvrir une page dans Chromium (Playwright) — uniquement sur les domaines de la liste blanche |
| Voix | reconnaissance française (Google, ou Whisper local en option), réponses parlées, arrêt à tout moment |
| Mémoire | chaque instruction, chaque action et son résultat sont enregistrés (SQLite) et servent de contexte |

## Principes de fonctionnement

1. **Observer** : titres des fenêtres, fenêtre active, capture d'écran si un modèle de vision est configuré.
2. **Décider** : le modèle répond par **une seule action JSON** choisie dans une liste fermée. Il ne produit jamais de code ni de commande shell.
3. **Valider** : l'action est contrôlée (types, bornes, schéma).
4. **Sécuriser** : politique (voir ci-dessous) et **confirmation** pour l'envoi, la suppression et la fermeture de fenêtre.
5. **Exécuter**, puis **vérifier** :
   - ouverture d'application : une fenêtre portant ce nom doit apparaître ;
   - fichiers : vérification sur le disque (le fichier existe-t-il à la destination ?) ;
   - clic ou saisie : mesure du changement réel de l'écran ;
   - message : l'application reste au premier plan, capture de preuve, et contrôle visuel si un modèle de vision est configuré.
6. Une action **non vérifiée n'est jamais présentée comme réussie**. Après plusieurs échecs, l'agent s'arrête et explique pourquoi.

## Sécurité

- **Arrêt d'urgence** : bouton rouge, **Ctrl+Alt+X** (global), ou placer la souris dans un coin de l'écran (fail-safe de pyautogui). L'arrêt est vérifié avant chaque action.
- **Confirmation obligatoire** avant : envoi de message, suppression, fermeture de fenêtre, Alt+F4.
- **Refus systématique** : Win+R, Ctrl+Alt+Suppr, Win+X, Win+L, Ctrl+Maj+Échap ; ouverture de cmd, PowerShell, regedit, Gestionnaire des tâches et autres outils système ; saisie dans un terminal.
- **Mots de passe** : aucune saisie ni lecture dans une fenêtre de mot de passe, gestionnaire de mots de passe ou double authentification (titre de fenêtre détecté).
- **Fichiers** : uniquement dans les dossiers listés dans `agent_settings.json` (Documents, Téléchargements, Bureau par défaut). Les chemins « .. » sont refusés.
- **Pages web** : seuls les domaines de la liste blanche sont ouverts. Le texte d'une page n'est jamais exécuté comme instruction.
- **Journal** : `logs/agent.log`, avec masquage des secrets.

## Installation (étape par étape)

1. **Installer Python 3.10 ou plus** depuis https://www.python.org/downloads/ et cocher *« Add python.exe to PATH »*.
2. **Installer Ollama** depuis https://ollama.com/download et le laisser tourner (icône dans la barre des tâches).
3. **Décompresser** le projet dans un dossier simple, par exemple `C:\JARVIS_AGENT`.
4. **Double-cliquer sur `install.bat`**. Il :
   - crée l'environnement `.venv` ;
   - installe toutes les dépendances de `requirements.txt` (dont PyAudio pour le micro) ;
   - installe le navigateur Chromium de Playwright ;
   - télécharge le modèle `qwen2.5:7b` via Ollama (plusieurs Go, une seule fois).
   Si une étape échoue, le message indique quoi faire ; relancer `install.bat` reprend là où il s'est arrêté.
5. **Double-cliquer sur `start.bat`**. La fenêtre affiche l'état réel : Ollama, modèle, arrêt d'urgence, voix.
6. Vérification facultative : **`TEST_AGENT.bat`** lance la suite de tests.

## Utilisation

Écrivez une instruction précise, par exemple :

- « Ouvre le Bloc-notes et écris : Réunion demain à 10 h. »
- « Crée le dossier Projets 2026 dans Documents. »
- « Renomme le fichier rapport.docx en rapport_final.docx dans Documents. »
- « Envoie à Léa sur WhatsApp : je serai en retard de 10 minutes. » (confirmation demandée avant l'envoi)

Pour une instruction ambiguë, l'agent pose une question au lieu de deviner.

Pour contrôler la souris par la vision, configurez un modèle de vision dans `agent_settings.json`
(par exemple `"vision_model": "llava:7b"`, à télécharger avec `ollama pull llava:7b`).
**Sans modèle de vision, l'agent ne voit pas les pixels** : il travaille avec les noms de fenêtres
et les raccourcis clavier, et ne clique pas à l'aveugle.

## Réglages (`agent_settings.json`, créé automatiquement au premier réglage)

| Clé | Rôle | Défaut |
|---|---|---|
| `model` | modèle texte Ollama | `qwen2.5:7b` |
| `vision_model` | modèle de vision (vide = désactivé) | vide |
| `allowed_file_roots` | dossiers accessibles aux fichiers | Documents, Downloads, Desktop |
| `allowed_web_domains` | domaines web autorisés | google.com, wikipedia.org, discord.com, web.whatsapp.com |
| `max_steps` | actions maximales par instruction | 25 |
| `max_retries` | nouvelles tentatives d'une action non vérifiée | 2 |
| `emergency_hotkey` | raccourci d'arrêt global | `<ctrl>+<alt>+x` |
| `stt_engine` | `google` ou `whisper` | google |
| `tts_enabled` | lecture vocale des réponses | true |

## Structure

```
install.bat  start.bat  TEST_AGENT.bat      scripts à double-cliquer
requirements*.txt                           dépendances
jarvis_agent/
  __main__.py  app.py  cli.py  gui.py       point d'entrée, assemblage, interfaces
  planner.py                                boucle observer-décider-valider-exécuter-vérifier
  brain.py  ollama_client.py                cerveau (Ollama local, sortie JSON)
  prompts/system_prompt_fr.txt              personnalité et règles, modifiable sans recompiler
  actions.py  security.py                   schéma des actions, politique de sécurité
  desktop.py  apps.py  files.py  messaging.py  web.py   les actions réelles
  vision.py  estop.py  voice.py  memory.py  logger.py
tests/                                      74 tests (unitaires, HTTP, écran)
```

## Limites honnêtes

- Le contrôle du bureau n'existe que sous **Windows** : ailleurs, l'agent indique l'indisponibilité au lieu de simuler.
- Sans modèle de vision, les clics par coordonnées ne sont pas possibles de façon fiable.
- La réception d'un message n'est pas confirmée automatiquement (seulement l'envoi et la présence de l'application au premier plan).
- Le mot « envoyer » dans WhatsApp/Discord suppose que l'application est déjà connectée.
- Les raccourcis de recherche de contact sont ceux de WhatsApp (Ctrl+F) et Discord (Ctrl+K) ; une mise à jour de l'application peut les changer.
- Qualité de la compréhension : elle dépend du modèle Ollama installé. Un modèle plus grand est plus fiable.
