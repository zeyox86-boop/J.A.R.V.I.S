"""
J.A.R.V.I.S. AI - Secure credential storage
===========================================

Backends (chosen automatically, in this order):

1. Windows Credential Manager (``advapi32`` CredWriteW / CredReadW / CredDeleteW)
   - Native, per-user, encrypted by Windows. Preferred on Windows.
2. Windows DPAPI (``crypt32`` CryptProtectData / CryptUnprotectData)
   - Used to encrypt a blob stored under %LOCALAPPDATA%/JARVIS_AI/config.
   - Fallback when Credential Manager is unavailable.
3. Environment variable ``JARVIS_FREELLMAPI_KEY`` (read-only, never written).

On non-Windows systems (developer machines / CI) no OS vault is guaranteed.
In that case ``store_secret`` raises SecurityError instead of writing plaintext.

The secret value is NEVER written to logs, settings or the database.
"""
from __future__ import annotations

import base64
import ctypes
import os
import sys
from ctypes import wintypes
from pathlib import Path

from config import paths
from core.exceptions import SecurityError
from core.logger import get_logger

log = get_logger("security")

SERVICE_TARGET = "JARVIS_AI_V5/freellmapi"
ENV_VAR = "JARVIS_FREELLMAPI_KEY"
DPAPI_FILE = "freellmapi.dpapi"

IS_WINDOWS = sys.platform.startswith("win")


# ---------------------------------------------------------------------------
# Windows Credential Manager
# ---------------------------------------------------------------------------
class _CREDENTIAL(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD),
        ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME),
        ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    ]


CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2
ERROR_NOT_FOUND = 1168


def _cred_write(target: str, secret: str) -> None:
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    blob = secret.encode("utf-8")
    buf = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
    cred = _CREDENTIAL()
    cred.Type = CRED_TYPE_GENERIC
    cred.TargetName = target
    cred.CredentialBlobSize = len(blob)
    cred.CredentialBlob = ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))
    cred.Persist = CRED_PERSIST_LOCAL_MACHINE
    cred.UserName = "JARVIS_AI_V5"
    if not advapi.CredWriteW(ctypes.byref(cred), 0):
        raise SecurityError(f"CredWriteW failed (WinError {ctypes.get_last_error()})")


def _cred_read(target: str) -> str | None:
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    pcred = ctypes.POINTER(_CREDENTIAL)()
    if not advapi.CredReadW(target, CRED_TYPE_GENERIC, 0, ctypes.byref(pcred)):
        if ctypes.get_last_error() == ERROR_NOT_FOUND:
            return None
        raise SecurityError(f"CredReadW failed (WinError {ctypes.get_last_error()})")
    try:
        cred = pcred.contents
        data = ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
        return data.decode("utf-8")
    finally:
        advapi.CredFree(pcred)


def _cred_delete(target: str) -> bool:
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    if advapi.CredDeleteW(target, CRED_TYPE_GENERIC, 0):
        return True
    return ctypes.get_last_error() == ERROR_NOT_FOUND


# ---------------------------------------------------------------------------
# DPAPI
# ---------------------------------------------------------------------------
class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _dpapi_protect(data: bytes) -> bytes:
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    in_buf = ctypes.create_string_buffer(data, len(data))
    blob_in = _DATA_BLOB(len(data), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_byte)))
    blob_out = _DATA_BLOB()
    ok = crypt32.CryptProtectData(ctypes.byref(blob_in), "JARVIS_AI_V5", None, None, None,
                                  0x01, ctypes.byref(blob_out))  # CRYPTPROTECT_UI_FORBIDDEN
    if not ok:
        raise SecurityError(f"CryptProtectData failed (WinError {ctypes.get_last_error()})")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def _dpapi_unprotect(data: bytes) -> bytes:
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    in_buf = ctypes.create_string_buffer(data, len(data))
    blob_in = _DATA_BLOB(len(data), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_byte)))
    blob_out = _DATA_BLOB()
    ok = crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None,
                                    0x01, ctypes.byref(blob_out))
    if not ok:
        raise SecurityError(f"CryptUnprotectData failed (WinError {ctypes.get_last_error()})")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def _dpapi_path() -> Path:
    return paths.get_config_dir() / DPAPI_FILE


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
class SecretStore:
    """Facade over the available secure backends."""

    def __init__(self) -> None:
        self.backend = self._detect_backend()

    @staticmethod
    def _detect_backend() -> str:
        if IS_WINDOWS:
            return "windows-credential-manager"
        return "none"

    def describe_backend(self) -> str:
        labels = {
            "windows-credential-manager": "Gestionnaire d'identifiants Windows (DPAPI)",
            "none": "Aucun coffre sécurisé disponible sur ce système",
        }
        return labels.get(self.backend, self.backend)

    def has_secret(self) -> bool:
        return self.get_secret() is not None

    def get_secret(self) -> str | None:
        env_value = os.environ.get(ENV_VAR, "").strip()
        if env_value:
            return env_value
        if self.backend == "windows-credential-manager":
            try:
                value = _cred_read(SERVICE_TARGET)
                if value:
                    return value
            except SecurityError as exc:
                log.warning("Credential Manager read failed: %s", exc)
            path = _dpapi_path()
            if path.exists():
                try:
                    raw = base64.b64decode(path.read_text(encoding="ascii"))
                    return _dpapi_unprotect(raw).decode("utf-8")
                except (SecurityError, ValueError, OSError) as exc:
                    log.warning("DPAPI fallback read failed: %s", exc)
        return None

    def store_secret(self, value: str) -> None:
        value = (value or "").strip()
        if not value:
            raise SecurityError("La clé API ne peut pas être vide.")
        if self.backend == "windows-credential-manager":
            try:
                _cred_write(SERVICE_TARGET, value)
                log.info("API key stored in Windows Credential Manager.")
                return
            except SecurityError as exc:
                log.warning("Credential Manager write failed, using DPAPI: %s", exc)
            blob = _dpapi_protect(value.encode("utf-8"))
            _dpapi_path().write_text(base64.b64encode(blob).decode("ascii"), encoding="ascii")
            log.info("API key stored with DPAPI.")
            return
        raise SecurityError(
            "Aucun coffre sécurisé n'est disponible sur ce système. "
            f"Définissez la variable d'environnement {ENV_VAR} (non persistée par JARVIS)."
        )

    def delete_secret(self) -> None:
        if self.backend == "windows-credential-manager":
            try:
                _cred_delete(SERVICE_TARGET)
            except Exception as exc:  # noqa: BLE001
                log.warning("Credential delete failed: %s", exc)
            path = _dpapi_path()
            if path.exists():
                path.unlink()
        log.info("Stored API key removed.")

    @staticmethod
    def mask(value: str | None) -> str:
        """Display-safe representation (never the full key)."""
        if not value:
            return "(aucune clé)"
        if len(value) <= 8:
            return "••••"
        return f"{value[:4]}••••{value[-4:]}"


_store: SecretStore | None = None


def get_secret_store() -> SecretStore:
    global _store
    if _store is None:
        _store = SecretStore()
    return _store
