@echo off
REM ============================================================
REM  JARVIS Agent - installation automatique (Windows 11)
REM  1. Python 3.10+   2. environnement .venv   3. dependances
REM  4. navigateur Playwright   5. modele Ollama (si Ollama est installe)
REM ============================================================
setlocal EnableExtensions
cd /d "%~dp0"
echo.
echo === [1/5] Recherche de Python ===
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
    echo ERREUR : Python introuvable. Installez Python 3.10+ depuis https://www.python.org/downloads/
    echo          en cochant "Add python.exe to PATH", puis relancez install.bat.
    pause
    exit /b 1
)
%PY% --version || (echo ERREUR : Python ne fonctionne pas. & pause & exit /b 1)

echo.
echo === [2/5] Environnement virtuel (.venv) ===
if not exist ".venv\Scripts\python.exe" (
    %PY% -m venv .venv || (echo ERREUR : creation de .venv echouee. & pause & exit /b 1)
)
set "VPY=.venv\Scripts\python.exe"

echo.
echo === [3/5] Dependances Python (requirements.txt) ===
"%VPY%" -m pip install --upgrade pip >nul
"%VPY%" -m pip install -r requirements.txt
if errorlevel 1 (
    echo ERREUR : installation des dependances echouee. Lisez les messages ci-dessus.
    echo Si seul PyAudio echoue : installez Visual C++ Build Tools, ou lancez
    echo   "%VPY%" -m pip install pipwin ^&^& "%VPY%" -m pipwin install pyaudio
    pause
    exit /b 1
)

echo.
echo === [4/5] Navigateur pour Playwright (chromium) ===
"%VPY%" -m playwright install chromium
if errorlevel 1 echo AVERTISSEMENT : chromium non installe. La navigation web sera indisponible.

echo.
echo === [5/5] Modele local Ollama ===
where ollama >nul 2>nul
if errorlevel 1 (
    echo AVERTISSEMENT : Ollama n'est pas installe.
    echo   1. Telechargez Ollama : https://ollama.com/download
    echo   2. Installez-le, puis relancez install.bat pour telecharger le modele.
    goto :done
)
echo Telechargement du modele qwen2.5:7b (plusieurs Go, une seule fois)...
ollama pull qwen2.5:7b
if errorlevel 1 echo AVERTISSEMENT : le telechargement du modele a echoue. Verifiez la connexion et Ollama.

:done
echo.
echo Installation terminee. Lancez start.bat.
echo (Optionnel, reconnaissance vocale locale : "%VPY%" -m pip install -r requirements-voice.txt)
pause
exit /b 0
