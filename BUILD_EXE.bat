@echo off
REM ============================================================
REM  J.A.R.V.I.S. AI V5.0 - Build the Windows executable
REM  Produces dist\JARVIS\JARVIS.exe  (PyInstaller one-folder)
REM ============================================================
setlocal EnableExtensions
cd /d "%~dp0"

echo [1/5] Verification de Python...
where py >nul 2>nul
if %errorlevel%==0 (set "PY=py -3") else (set "PY=python")
%PY% --version
if errorlevel 1 (echo ERREUR : Python 3.10+ introuvable. & exit /b 1)

echo [2/5] Creation / mise a jour de l'environnement virtuel (.venv)...
if not exist ".venv\Scripts\python.exe" (
    %PY% -m venv .venv || (echo ERREUR : creation du venv echouee. & exit /b 1)
)
call ".venv\Scripts\activate.bat" || exit /b 1
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt || (echo ERREUR : installation des dependances echouee. & exit /b 1)

echo [3/5] Execution des tests...
python -m pytest -q || (echo ERREUR : les tests ont echoue, compilation annulee. & exit /b 1)

echo [4/5] Compilation PyInstaller...
python -m PyInstaller --noconfirm --clean JARVIS.spec || (echo ERREUR : PyInstaller a echoue. & exit /b 1)

echo [5/5] Verification du fichier produit...
if not exist "dist\JARVIS\JARVIS.exe" (
    echo ERREUR : dist\JARVIS\JARVIS.exe est absent. Aucun executable n'a ete produit.
    exit /b 1
)
echo.
echo OK : dist\JARVIS\JARVIS.exe genere avec succes.
echo Pour l'installateur, compilez INSTALLER.iss avec Inno Setup (ISCC.exe).
endlocal
exit /b 0
