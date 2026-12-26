@echo off
REM Starts J.A.R.V.I.S. from the source tree (development mode).
setlocal EnableExtensions
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" main.py
) else (
    where pyw >nul 2>nul && (start "" pyw -3 main.py) || (start "" pythonw main.py)
)
endlocal
exit /b 0
