# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller specification - J.A.R.V.I.S. AI V5.0 (Windows, one-folder build)

Build:  pyinstaller --noconfirm --clean JARVIS.spec
Output: dist\\JARVIS\\JARVIS.exe  (+ _internal\\ with Qt and bundled resources)

Read-only resources (assets, default prompt) are bundled. User settings, the
SQLite memory and logs are written to %LOCALAPPDATA%\\JARVIS_AI at runtime,
never inside the bundle.
"""
from pathlib import Path

ROOT = Path(SPECPATH).resolve()  # noqa: F821 - injected by PyInstaller

block_cipher = None

datas = [
    (str(ROOT / "config" / "system_prompt.txt"), "config"),
    (str(ROOT / "assets"), "assets"),
    (str(ROOT / "pc_control" / "prompts"), "pc_control/prompts"),
]

hiddenimports = [
    'pynput.keyboard._win32', 'pynput.mouse._win32', 'pyautogui', 'pyperclip', 'send2trash',
    'pc_control', 'pc_control.planner', 'pc_control.bridge', 'pc_control.app',
    "pyttsx3.drivers",
    "pyttsx3.drivers.sapi5",
    "speech_recognition",
    "PySide6.QtSvg",
]

excludes = [
    "tkinter", "matplotlib", "pandas", "scipy", "IPython",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml",
    "PySide6.QtQuick", "PySide6.Qt3DCore", "PySide6.QtMultimedia",
]

a = Analysis(  # noqa: F821
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    cipher=block_cipher,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="JARVIS",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,          # GUI application, no console window
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    icon=str(ROOT / "assets" / "icons" / "jarvis.ico"),
)

coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="JARVIS",
)
