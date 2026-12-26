# Procédure de compilation (Windows)

1. Installer Python 3.10+ (cocher « Add to PATH »).
2. Installer Inno Setup 6 (pour l'installateur uniquement).
3. Lancer `TEST_ALL.bat` — la compilation s'arrête si un test échoue.
4. Lancer `BUILD_EXE.bat` — crée `.venv`, installe `requirements.txt`, exécute PyInstaller
   avec `JARVIS.spec`, puis vérifie que `dist\JARVIS\JARVIS.exe` existe.
5. Compiler `INSTALLER.iss` avec Inno Setup → `release\JARVIS_Setup_V5.0.exe`.
6. Optionnel : `python scripts\make_release_zip.py` pour générer `JARVIS_AI_V5_RELEASE.zip`.

En cas de nouvelle compilation, lancer `CLEAN_BUILD.bat` avant `BUILD_EXE.bat`.
