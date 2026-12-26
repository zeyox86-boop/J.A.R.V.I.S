@echo off
REM Runs the complete unit + integration test suite (pytest).
setlocal EnableExtensions
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    set "PYEXE=.venv\Scripts\python.exe"
) else (
    where py >nul 2>nul && (set "PYEXE=py -3") || (set "PYEXE=python")
)
%PYEXE% -m pytest -v
set RESULT=%errorlevel%
if %RESULT%==0 (echo. & echo TOUS LES TESTS SONT PASSES.) else (echo. & echo ECHEC DES TESTS - code %RESULT%.)
endlocal & exit /b %RESULT%
