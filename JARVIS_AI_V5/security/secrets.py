"""
J.A.R.V.I.S. AI - Secure credential storage (one slot per provider)
===================================================================

Sources, checked in this order for a provider id (e.g. "groq", "freellmapi"):

1. Environment variables declared in ai/providers/registry.py (read-only, never written)
2. Windows Credential Manager (CredWriteW / CredReadW), target "JARVIS_AI_V5/<id>"
3. Windows DPAPI fallback (CryptProtectData), file "<id>.dpapi" in the user config dir

On non-Windows systems no OS vault is guaranteed: storing a key raises
SecurityError instead of writing plaintext. Keys are never logged and only
shown masked in the UI.
"""
from __future__ import annotations

import base64
import ctypes
import os
import sys
from ctypes import wintypes
from pathlib import Path

from ai.providers.registry import env_vars_for
from config import paths
from core.exceptions import SecurityError
from core.logger import get_logger

log = get_logger("security")

SERVICE_PREFIX = "JARVIS_AI_V5"
IS_WINDOWS = sys.platform.startswith("win")


def target_for(provider_id: str) -> str:
    return f"{SERVICE_PREFIX}/{provider_id}"


SERVICE_TARGET = target_for("freellmapi")  # kept for backwards compatibility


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
        raise SecurityError(f"CredWriteW a échoué (WinError {ctypes.get_last_error()})")


def _cred_read(target: str) -> str | None:
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    pcred = ctypes.POINTER(_CREDENTIAL)()
    if not advapi.CredReadW(target, CRED_TYPE_GENERIC, 0, ctypes.byref(pcred)):
        if ctypes.get_last_error() == ERROR_NOT_FOUND:
            return None
        raise SecurityError(f"CredReadW a échoué (WinError {ctypes.get_last_error()})")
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
        raise SecurityError(f"CryptProtectData a échoué (WinError {ctypes.get_last_error()})")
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
        raise SecurityError(f"CryptUnprotectData a échoué (WinError {ctypes.get_last_error()})")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def _dpapi_path(provider_id: str) -> Path:
    return paths.get_config_dir() / f"{provider_id}.dpapi"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
class SecretStore:
    """Facade over the available secure backends, one slot per provider."""

    def __init__(self) -> None:
        self.backend = "windows-credential-manager" if IS_WINDOWS else "none"

    def describe_backend(self) -> str:
        labels = {
            "windows-credential-manager": "Gestionnaire d'identifiants Windows (DPAPI)",
            "none": "Aucun coffre sécurisé disponible sur ce système",
        }
        return labels.get(self.backend, self.backend)

    def _lookup(self, provider_id: str) -> tuple[str | None, str]:
        """Return (secret, human-readable source). The secret is never logged."""
        for var in env_vars_for(provider_id):
            value = os.environ.get(var, "").strip()
            if value:
                return value, f"variable {var}"
        if self.backend == "windows-credential-manager":
            try:
                value = _cred_read(target_for(provider_id))
                if value:
                    return value, "Gestionnaire d'identifiants Windows"
            except SecurityError as exc:
                log.warning("Credential Manager read failed for %s: %s", provider_id, exc)
            path = _dpapi_path(provider_id)
            if path.exists():
                try:
                    raw = base64.b64decode(path.read_text(encoding="ascii"))
                    return _dpapi_unprotect(raw).decode("utf-8"), "DPAPI (fichier chiffré)"
                except (SecurityError, ValueError, OSError) as exc:
                    log.warning("DPAPI fallback read failed for %s: %s", provider_id, exc)
        return None, ""

    def get_secret(self, provider_id: str = "freellmapi") -> str | None:
        return self._lookup(provider_id)[0]

    def key_source(self, provider_id: str = "freellmapi") -> str:
        return self._lookup(provider_id)[1]

    def has_secret(self, provider_id: str = "freellmapi") -> bool:
        return self.get_secret(provider_id) is not None

    def store_secret(self, value: str, provider_id: str = "freellmapi") -> None:
        value = (value or "").strip()
        if not value:
            raise SecurityError("La clé API ne peut pas être vide.")
        if self.backend == "windows-credential-manager":
            try:
                _cred_write(target_for(provider_id), value)
                log.info("API key for %s stored in Windows Credential Manager.", provider_id)
                return
            except SecurityError as exc:
                log.warning("Credential Manager write failed for %s, using DPAPI: %s",
                            provider_id, exc)
            blob = _dpapi_protect(value.encode("utf-8"))
            _dpapi_path(provider_id).write_text(base64.b64encode(blob).decode("ascii"),
                                                encoding="ascii")
            log.info("API key for %s stored with DPAPI.", provider_id)
            return
        raise SecurityError(
            "Aucun coffre sécurisé n'est disponible sur ce système. Sur Windows, la clé est "
            "enregistrée dans le Gestionnaire d'identifiants ; sinon utilisez la variable "
            f"d'environnement correspondante ({', '.join(env_vars_for(provider_id)) or 'aucune'}).")

    def delete_secret(self, provider_id: str = "freellmapi") -> None:
        if self.backend == "windows-credential-manager":
            try:
                _cred_delete(target_for(provider_id))
            except Exception as exc:  # noqa: BLE001
                log.warning("Credential delete failed for %s: %s", provider_id, exc)
            path = _dpapi_path(provider_id)
            if path.exists():
                path.unlink()
        log.info("Stored API key for %s removed.", provider_id)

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
