# J.A.R.V.I.S. AI V5.0 — Stark Industries Edition

Assistant de bureau Windows (PySide6) avec interface HUD, réacteur central animé,
chat IA branché sur **FreeLLMAPI**, voix (synthèse et reconnaissance), mémoire
SQLite persistante, commandes Windows en liste blanche, stockage sécurisé de la clé API.

## Fonctionnalités

| Domaine | Implémentation réelle |
|---|---|
| Interface | PySide6, HUD bleu/or : orbe animée, transcription, paramètres, historique |
| Réacteur | `QPainter`, vitesse de rotation liée à la charge CPU réelle, couleur liée à l'état |
| Indicateurs | CPU, RAM, disque, réseau (sonde TCP réelle), uptime — `N/A` si non mesurable |
| IA | Client FreeLLMAPI : `GET /models`, `POST /chat/completions`, streaming SSE, `X-Routed-Via` |
| Clé API | Windows Credential Manager, repli DPAPI, variable d'environnement en lecture seule |
| Voix | pyttsx3 (SAPI5) pour la lecture, SpeechRecognition (Google) pour la dictée |
| Mémoire | SQLite (WAL) : conversations, messages, faits, journal des actions |
| Commandes | Liste blanche : heure, date, état système, ouverture d'URL http(s), programmes autorisés, notes |
| Journaux | Rotation (2 Mo × 5) dans `%LOCALAPPDATA%\JARVIS_AI\logs`, secrets masqués |
| Langue | Français par défaut (`fr-FR`), prompt éditable dans `config/system_prompt.txt` |

## Structure

```
main.py / app.py / bootstrap.py   point d'entrée et câblage des services
config/      chemins, paramètres JSON, prompt système
core/        journalisation (redaction), exceptions, surveillance système réelle
ai/          interface fournisseur, client FreeLLMAPI, orchestrateur assistant
memory/      base SQLite
actions/     registre des commandes (liste blanche, pas de shell)
voice/       synthèse et reconnaissance vocales
security/    stockage des secrets (Credential Manager / DPAPI)
interface/   fenêtre principale, réacteur, chat, paramètres, thème, workers
assets/      icône jarvis.ico / jarvis.png
tests/       suite pytest (protocole FreeLLMAPI testé sur un vrai serveur HTTP local)
scripts/     vérification du projet, création du ZIP de livraison
JARVIS.spec  configuration PyInstaller (one-folder, sans console)
BUILD_EXE.bat / CLEAN_BUILD.bat / TEST_ALL.bat / RUN_DEV.bat
INSTALLER.iss  script Inno Setup
docs/        intégration FreeLLMAPI et procédure de compilation
```

## Démarrage en développement (Windows)

1. Installer Python 3.10 ou plus récent.
2. Double-cliquer sur `RUN_DEV.bat` : il crée l'environnement `.venv`, installe automatiquement toutes les dépendances (y compris PyAudio pour le micro) et lance l'application. Les dépendances ne sont réinstallées que si `requirements.txt` change.
3. Dans **Paramètres** : vérifier l'URL FreeLLMAPI (`http://localhost:3001/v1` par défaut,
   ou `http://127.0.0.1:31415/v1` pour l'application de bureau FreeLLMAPI), saisir la clé
   unifiée (`freellmapi-…`), enregistrer, puis **Tester la connexion**.

## Tests

```
TEST_ALL.bat          (Windows)
python -m pytest -v   (toute plateforme)
python scripts/check_project.py
```

## Compilation de l'exécutable

```
BUILD_EXE.bat         → dist\JARVIS\JARVIS.exe
INSTALLER.iss         → compilé avec Inno Setup (ISCC.exe) → release\JARVIS_Setup_V5.0.exe
```

Le `JARVIS.exe` n'existe que lorsque `BUILD_EXE.bat` s'est terminé sans erreur sous Windows.
Aucun exécutable n'est fourni dans ce ZIP tant que cette compilation n'a pas été exécutée.

## Sécurité

* La clé API n'est jamais écrite dans `settings.json`, dans les journaux ou dans la base.
* Les commandes sensibles (ouverture d'URL, lancement de programme) demandent confirmation.
* Aucun code généré par l'IA n'est exécuté ; aucune commande shell n'est construite à partir du texte.
* Les données utilisateur sont conservées lors de la désinstallation.

## Limites connues

* Le lancement de programmes et la synthèse vocale ne fonctionnent que sous Windows.
* La reconnaissance vocale Google nécessite une connexion Internet.
* Si `pyttsx3` ou `SpeechRecognition` n'est pas installé, les contrôles vocaux sont désactivés et l'interface l'indique.

## Contrôle du PC (désactivé par défaut)

JARVIS peut agir sur ce PC (souris, clavier, fenêtres, ouverture et fermeture d'applications, fichiers) **uniquement quand vous l'activez**.

1. Installez Ollama depuis https://ollama.com/download, puis ouvrez une invite de commandes et lancez : `ollama pull qwen2.5:7b`
2. Dans JARVIS, cliquez sur **Contrôle PC** (le chat indique alors « activé »), puis acceptez le consentement.
3. Tapez ou dictez votre instruction, par exemple : « ouvre le Bloc-notes et écris bonjour ».
4. Chaque action sensible (envoi de message, suppression, fermeture de fenêtre) affiche une fenêtre de confirmation.

**Arrêt d'urgence** : bouton **ARRÊT D'URGENCE** ou raccourci **Ctrl+Alt+X**. Il interrompt l'action en cours et refuse les confirmations en attente.

Limites : les mots de passe ne sont jamais saisis ni lus ; les terminaux et gestionnaires de mots de passe sont bloqués ; Win+R, Win+X, Ctrl+Alt+Suppr et Ctrl+Maj+Échap sont refusés. Le module est dans `pc_control/` ; ses réglages sont dans `pc_control_settings.json` (données utilisateur de JARVIS).

## Nouveautés : HUD, voix, commandes directes, transcriptions

* **Interface** : orbe centrale animée, transcription à gauche, réacteur et télémétrie à droite.
* **Bulle** : dites « Jarvis » ; elle répond « Oui, Monsieur ? », s'anime avec votre voix puis avec sa réponse. Un clic la ferme.
* **Transcriptions** : chaque échange (voix, texte, action sur le PC) est enregistré ; la dernière est rouverte au démarrage. Bouton **HISTORIQUE** : rechercher, relire, exporter en `.txt`, reprendre, supprimer.
* **Commandes directes** (bouton **Contrôle PC** activé, sans Ollama) :
  « ouvre Chrome », « ouvre YouTube », « ouvre mes téléchargements », « cherche … sur Google / YouTube »,
  « monte / baisse / coupe le son », « pause », « musique suivante », « prends une capture d'écran »,
  « affiche le bureau », « écris … », « appuie sur entrée », « copie », « colle », « sélectionne tout »,
  « enregistre », « crée un dossier … sur le bureau », « ferme … » (avec confirmation).
* Les demandes composées (« ouvre le Bloc-notes et écris bonjour ») passent par l'agent, qui demande toujours Ollama.
