@echo off
REM ============================================================
REM  J.A.R.V.I.S. AI V5.0 - Lancement automatique (mode developpement)
REM  1. trouve Python ; 2. cree .venv ; 3. installe les dependances
REM     (seulement la premiere fois ou si requirements.txt change) ;
REM  4. lance l'application.
REM ============================================================
setlocal EnableExtensions
cd /d "%~dp0"

echo [1/4] Recherche de Python...
set "PY="
py -3.12 --version >nul 2>nul && set "PY=py -3.12"
if not defined PY where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
    echo ERREUR : Python 3.10 ou plus introuvable.
    echo Installez-le depuis https://www.python.org/downloads/ en cochant "Add python.exe to PATH".
    pause
    exit /b 1
)
%PY% --version

echo [2/4] Environnement virtuel (.venv)...
if not exist ".venv\Scripts\python.exe" (
    %PY% -m venv .venv
    if errorlevel 1 (
        echo ERREUR : creation de .venv echouee.
        pause
        exit /b 1
    )
)
set "VPY=.venv\Scripts\python.exe"

echo [3/4] Dependances...
fc /b requirements.txt .venv\requirements.installed >nul 2>nul
if errorlevel 1 (
    echo Installation des dependances, merci de patienter...
    "%VPY%" -m pip install --upgrade pip >nul
    "%VPY%" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo ERREUR : installation des dependances echouee. Voir les messages ci-dessus.
        pause
        exit /b 1
    )
    copy /y requirements.txt .venv\requirements.installed >nul
)
"%VPY%" -c "import pyaudio" >nul 2>nul
if errorlevel 1 (
    echo Installation de PyAudio pour le micro (optionnel)...
    "%VPY%" -m pip install PyAudio >nul 2>nul
)
"%VPY%" -c "import pyaudio" >nul 2>nul
if errorlevel 1 echo AVERTISSEMENT : PyAudio absent, le micro restera desactive. Installez Python 3.12 puis relancez RUN_DEV.bat.

echo [4/4] Lancement de J.A.R.V.I.S...
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" main.py
) else (
    start "" "%VPY%" main.py
)
endlocal
exit /b 0
