@echo off
REM Lance JARVIS Agent (fenetre). Lancez install.bat une premiere fois.
setlocal EnableExtensions
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo L'environnement n'existe pas encore. Lancez install.bat d'abord.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m jarvis_agent %*
if errorlevel 1 (
    echo.
    echo L'agent s'est arrete avec une erreur. Consultez logs\agent.log
    pause
)
endlocal
