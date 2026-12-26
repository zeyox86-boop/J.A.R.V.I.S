@echo off
REM Removes build artefacts (build\, dist\, PyInstaller cache, __pycache__).
setlocal EnableExtensions
cd /d "%~dp0"
echo Nettoyage des artefacts de compilation...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist JARVIS.spec.bak del /q JARVIS.spec.bak
if exist release\JARVIS_Setup_*.exe del /q release\JARVIS_Setup_*.exe
for /d /r %%d in (__pycache__) do @if exist "%%d" rmdir /s /q "%%d"
if exist .pytest_cache rmdir /s /q .pytest_cache
mkdir build 2>nul
mkdir dist 2>nul
echo Termine. Le dossier .venv et les donnees utilisateur ne sont pas supprimes.
endlocal
exit /b 0
