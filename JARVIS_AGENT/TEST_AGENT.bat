@echo off
REM Lance la suite de tests complete (unitaires + integration HTTP + ecran).
setlocal EnableExtensions
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (set "PYEXE=.venv\Scripts\python.exe") else (set "PYEXE=python")
"%PYEXE%" scripts\check_agent.py || (echo ECHEC de la verification des fichiers. & pause & exit /b 1)
"%PYEXE%" -m pytest -v
set RESULT=%errorlevel%
if %RESULT%==0 (echo. & echo TOUS LES TESTS SONT PASSES.) else (echo. & echo ECHEC DES TESTS - code %RESULT%.)
pause
endlocal & exit /b %RESULT%
