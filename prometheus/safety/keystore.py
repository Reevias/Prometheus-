"""Windows Credential Manager key store (M7 7.2), via ctypes CredWriteW/CredReadW/CredDeleteW.

Keys are stored per key name as generic Windows credentials named ``Prometheus/<KEY_NAME>``.
Values are never printed, logged, or included in error messages.
"""
from __future__ import annotations

import ctypes
import hashlib
import os
import sys

TARGET_PREFIX = "Prometheus/"
CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2
ERROR_NOT_FOUND = 1168
MAX_BLOB_BYTES = 2560  # Windows CRED_MAX_CREDENTIAL_BLOB_SIZE


class KeystoreError(OSError):
    """Raised when Windows Credential Manager cannot read, write, or delete a key."""


def current_prefix() -> str:
    """The name prefix for this data folder. The usual folder keeps ``Prometheus/`` (the owner's real keys); any
    other folder (PROMETHEUS_HOME set to somewhere else) gets ``Prometheus-<hash of its path>/``, so a second run
    can never read, overwrite or delete the owner's keys (review Q5). A prefix set on purpose (tests) wins."""
    if TARGET_PREFIX != "Prometheus/":
        return TARGET_PREFIX
    override = os.environ.get("PROMETHEUS_HOME")
    if not override:
        return TARGET_PREFIX
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        default = os.path.join(os.environ["LOCALAPPDATA"], "Prometheus")
    else:
        default = os.path.join(os.path.expanduser("~"), ".local", "share", "prometheus")

    def norm(path: str) -> str:
        return os.path.normcase(os.path.abspath(os.path.expanduser(path))).rstrip("\\/")

    if norm(override) == norm(default):
        return TARGET_PREFIX
    return "Prometheus-" + hashlib.sha256(norm(override).encode("utf-8")).hexdigest()[:10] + "/"


def available() -> bool:
    """True when running on Windows where advapi32 Credential Manager is present."""
    return sys.platform == "win32"


if sys.platform == "win32":
    from ctypes import wintypes

    class _CREDENTIALW(ctypes.Structure):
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

    _PCREDENTIALW = ctypes.POINTER(_CREDENTIALW)
    _PPCREDENTIALW = ctypes.POINTER(_PCREDENTIALW)
    _ADVAPI32 = None

    def _advapi32():
        global _ADVAPI32
        if _ADVAPI32 is None:
            lib = ctypes.WinDLL("advapi32", use_last_error=True)
            lib.CredWriteW.argtypes = [_PCREDENTIALW, wintypes.DWORD]
            lib.CredWriteW.restype = wintypes.BOOL
            lib.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(_PCREDENTIALW)]
            lib.CredReadW.restype = wintypes.BOOL
            lib.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
            lib.CredDeleteW.restype = wintypes.BOOL
            lib.CredEnumerateW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                                          ctypes.POINTER(_PPCREDENTIALW)]
            lib.CredEnumerateW.restype = wintypes.BOOL
            lib.CredFree.argtypes = [ctypes.c_void_p]
            lib.CredFree.restype = None
            _ADVAPI32 = lib
        return _ADVAPI32


def _target(name: str, prefix: str | None) -> str:
    clean = (name or "").strip()
    if not clean or "/" in clean or "\\" in clean or "*" in clean:
        raise ValueError(f"Invalid key name: {name!r}")
    return f"{current_prefix() if prefix is None else prefix}{clean}"


def _decode_blob(cred: _CREDENTIALW) -> str:
    size = int(cred.CredentialBlobSize or 0)
    if size <= 0 or not cred.CredentialBlob:
        return ""
    return ctypes.string_at(cred.CredentialBlob, size).decode("utf-8")


def save(name: str, value: str, prefix: str | None = None) -> None:
    """Store or overwrite `name` in Windows Credential Manager (never logs or echoes `value`)."""
    if not available():
        raise KeystoreError("Windows Credential Manager is only available on Windows.")
    target = _target(name, prefix)
    data = value.encode("utf-8")
    if len(data) > MAX_BLOB_BYTES:
        raise KeystoreError(f"Key {name!r} is too long for Windows Credential Manager ({len(data)} bytes).")
    buf = (ctypes.c_ubyte * max(len(data), 1))()
    if data:
        ctypes.memmove(buf, data, len(data))
    cred = _CREDENTIALW(
        Type=CRED_TYPE_GENERIC,
        TargetName=target,
        Comment="Prometheus key",
        CredentialBlobSize=len(data),
        CredentialBlob=buf if data else None,
        Persist=CRED_PERSIST_LOCAL_MACHINE,
        UserName=name.strip(),
    )
    if not _advapi32().CredWriteW(ctypes.byref(cred), 0):
        err = ctypes.get_last_error()
        raise KeystoreError(f"Could not save key {name!r} to Windows Credential Manager (Windows error {err}).")


def read(name: str, prefix: str | None = None) -> str | None:
    """Return the stored key value for `name`, or None if not found."""
    if not available():
        return None
    target = _target(name, prefix)
    pcred = _PCREDENTIALW()
    adv = _advapi32()
    if not adv.CredReadW(target, CRED_TYPE_GENERIC, 0, ctypes.byref(pcred)):
        err = ctypes.get_last_error()
        if err == ERROR_NOT_FOUND:
            return None
        raise KeystoreError(f"Could not read key {name!r} from Windows Credential Manager (Windows error {err}).")
    try:
        return _decode_blob(pcred.contents)
    finally:
        adv.CredFree(pcred)


def delete(name: str, prefix: str | None = None) -> bool:
    """Remove `name` from Windows Credential Manager. True if deleted, False if absent."""
    if not available():
        return False
    target = _target(name, prefix)
    if not _advapi32().CredDeleteW(target, CRED_TYPE_GENERIC, 0):
        err = ctypes.get_last_error()
        if err == ERROR_NOT_FOUND:
            return False
        raise KeystoreError(f"Could not delete key {name!r} from Windows Credential Manager (Windows error {err}).")
    return True


def _enumerate(prefix: str | None = None, include_values: bool = False) -> dict[str, str]:
    if not available():
        return {}
    pfx = current_prefix() if prefix is None else prefix
    adv = _advapi32()
    count = wintypes.DWORD(0)
    pcreds = _PPCREDENTIALW()
    if not adv.CredEnumerateW(f"{pfx}*", 0, ctypes.byref(count), ctypes.byref(pcreds)):
        err = ctypes.get_last_error()
        if err == ERROR_NOT_FOUND:
            return {}
        raise KeystoreError(f"Could not list keys in Windows Credential Manager (Windows error {err}).")
    out: dict[str, str] = {}
    try:
        for i in range(count.value):
            cred = pcreds[i].contents
            target = cred.TargetName or ""
            if cred.Type == CRED_TYPE_GENERIC and target.startswith(pfx):
                key_name = target[len(pfx):]
                out[key_name] = _decode_blob(cred) if include_values else ""
    finally:
        adv.CredFree(pcreds)
    return out


def list_names(prefix: str | None = None) -> list[str]:
    """Names of Prometheus keys currently stored in Windows Credential Manager."""
    return sorted(_enumerate(prefix=prefix, include_values=False))


def read_all(prefix: str | None = None) -> dict[str, str]:
    """Every stored Prometheus key (name -> value) in Windows Credential Manager. Never log the result."""
    return _enumerate(prefix=prefix, include_values=True)
