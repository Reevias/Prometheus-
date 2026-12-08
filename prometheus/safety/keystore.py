"""Windows Credential Manager key store (M7 7.2), via ctypes CredWriteW/CredReadW/CredDeleteW.

Keys are stored per key name as generic Windows credentials named ``Prometheus/<KEY_NAME>``.
Values are never printed, logged, or included in error messages.
"""
from __future__ import annotations

import ctypes
import hashlib
import os
import sys
import time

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


PART = "#"            # a long key is kept as NAME, NAME#2, NAME#3... (review Q22: one entry holds 2560 bytes)
# The first entry of a long key starts with a small header: a mark, the number of parts and a fingerprint of the
# whole value, so a read while the key is being saved can tell old and new parts apart (review Q47). A key itself
# never starts with a NUL byte (keys are printable), so a one-entry key is read as before.
LONG_MARK = b"\x00P"
HEADER = len(LONG_MARK) + 1 + 16
RETRY_WAIT = 0.05
MAX_PARTS = 16


def _target(name: str, prefix: str | None) -> str:
    clean = (name or "").strip()
    if not clean or "/" in clean or "\\" in clean or "*" in clean or PART in clean:
        raise ValueError(f"Invalid key name: {name!r}")
    return f"{current_prefix() if prefix is None else prefix}{clean}"


def _blob(cred: _CREDENTIALW) -> bytes:
    size = int(cred.CredentialBlobSize or 0)
    if size <= 0 or not cred.CredentialBlob:
        return b""
    return ctypes.string_at(cred.CredentialBlob, size)


def _decode_blob(cred: _CREDENTIALW) -> str:
    return _blob(cred).decode("utf-8")


# -- one Credential Manager entry (Windows only) -----------------------------------------------------------------------
def _write_entry(target: str, user: str, data: bytes) -> None:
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
        UserName=user,
    )
    if not _advapi32().CredWriteW(ctypes.byref(cred), 0):
        err = ctypes.get_last_error()
        raise KeystoreError(f"Could not save key {user!r} to Windows Credential Manager (Windows error {err}).")


def _read_entry(target: str, user: str) -> bytes | None:
    pcred = _PCREDENTIALW()
    adv = _advapi32()
    if not adv.CredReadW(target, CRED_TYPE_GENERIC, 0, ctypes.byref(pcred)):
        err = ctypes.get_last_error()
        if err == ERROR_NOT_FOUND:
            return None
        raise KeystoreError(f"Could not read key {user!r} from Windows Credential Manager (Windows error {err}).")
    try:
        return _blob(pcred.contents)
    finally:
        adv.CredFree(pcred)


def _delete_entry(target: str, user: str) -> bool:
    if not _advapi32().CredDeleteW(target, CRED_TYPE_GENERIC, 0):
        err = ctypes.get_last_error()
        if err == ERROR_NOT_FOUND:
            return False
        raise KeystoreError(f"Could not delete key {user!r} from Windows Credential Manager (Windows error {err}).")
    return True


def _enumerate_entries(pfx: str) -> dict[str, bytes]:
    adv = _advapi32()
    count = wintypes.DWORD(0)
    pcreds = _PPCREDENTIALW()
    if not adv.CredEnumerateW(f"{pfx}*", 0, ctypes.byref(count), ctypes.byref(pcreds)):
        err = ctypes.get_last_error()
        if err == ERROR_NOT_FOUND:
            return {}
        raise KeystoreError(f"Could not list keys in Windows Credential Manager (Windows error {err}).")
    out: dict[str, bytes] = {}
    try:
        for i in range(count.value):
            cred = pcreds[i].contents
            target = cred.TargetName or ""
            if cred.Type == CRED_TYPE_GENERIC and target.startswith(pfx):
                out[target[len(pfx):]] = _blob(cred)
    finally:
        adv.CredFree(pcreds)
    return out


# -- keys (a long one spread over several entries) ---------------------------------------------------------------------
def _part_target(target: str, k: int) -> str:
    return target if k == 1 else f"{target}{PART}{k}"


def save(name: str, value: str, prefix: str | None = None) -> None:
    """Store or overwrite `name` in Windows Credential Manager (never logs or echoes `value`). A value longer than
    one entry holds (2560 bytes) is split over NAME, NAME#2, ... and joined again when read (review Q22)."""
    if not available():
        raise KeystoreError("Windows Credential Manager is only available on Windows.")
    target, user = _target(name, prefix), name.strip()
    data = value.encode("utf-8")
    if len(data) <= MAX_BLOB_BYTES:
        chunks = [data]
    else:
        room = MAX_BLOB_BYTES - HEADER
        rest = [data[i:i + MAX_BLOB_BYTES] for i in range(room, len(data), MAX_BLOB_BYTES)]
        if 1 + len(rest) > MAX_PARTS:
            raise KeystoreError(f"Key {name!r} is too long for Windows Credential Manager ({len(data)} bytes).")
        head = LONG_MARK + bytes([1 + len(rest)]) + hashlib.sha256(data).digest()[:16]
        chunks = [head + data[:room]] + rest
    for k in range(len(chunks), 0, -1):            # the first entry last: a reader never sees a half-new key start
        _write_entry(_part_target(target, k), user, chunks[k - 1])
    k = len(chunks) + 1
    while k <= MAX_PARTS and _delete_entry(_part_target(target, k), user):    # parts left from a longer value
        k += 1


def read(name: str, prefix: str | None = None) -> str | None:
    """Return the stored key value for `name`, or None if not found."""
    if not available():
        return None
    target, user = _target(name, prefix), name.strip()
    for attempt in range(5):
        first = _read_entry(target, user)
        if first is None:
            return None
        value = _joined(name, first, lambda k: _read_entry(_part_target(target, k), user))
        if value is not None:
            return value
        time.sleep(RETRY_WAIT)                     # being saved right now: look again in a moment
    raise KeystoreError(f"Key {name!r} is being changed in Windows Credential Manager; try again.")


def _joined(name: str, first: bytes, part) -> str | None:
    """The whole value from its first entry and part(k) for the rest; None when the parts don't belong together
    (a save is under way)."""
    if not first.startswith(LONG_MARK) or len(first) < HEADER:
        return first.decode("utf-8")
    count, digest = first[len(LONG_MARK)], first[len(LONG_MARK) + 1:HEADER]
    data = [first[HEADER:]]
    for k in range(2, min(count, MAX_PARTS) + 1):
        more = part(k)
        if more is None:
            return None
        data.append(more)
    whole = b"".join(data)
    if hashlib.sha256(whole).digest()[:16] != digest:
        return None
    return whole.decode("utf-8")


def delete(name: str, prefix: str | None = None) -> bool:
    """Remove `name` (and any parts of it) from Windows Credential Manager. True if deleted, False if absent."""
    if not available():
        return False
    target, user = _target(name, prefix), name.strip()
    found = _delete_entry(target, user)
    for k in range(2, MAX_PARTS + 1):
        if not _delete_entry(_part_target(target, k), user):
            break
    return found


def _enumerate(prefix: str | None = None, include_values: bool = False) -> dict[str, str]:
    if not available():
        return {}
    pfx = current_prefix() if prefix is None else prefix
    entries = _enumerate_entries(pfx)
    out: dict[str, str] = {}
    for key_name, first in entries.items():
        if PART in key_name:                        # a later part of a long key: joined into its key below
            continue
        if not include_values:
            out[key_name] = ""
            continue
        value = _joined(key_name, first, lambda k: entries.get(f"{key_name}{PART}{k}"))
        if value is None:                           # being saved this moment: read it on its own (Q47)
            value = read(key_name, prefix=pfx)
        if value is not None:
            out[key_name] = value
    return out


def list_names(prefix: str | None = None) -> list[str]:
    """Names of Prometheus keys currently stored in Windows Credential Manager."""
    return sorted(_enumerate(prefix=prefix, include_values=False))


def read_all(prefix: str | None = None) -> dict[str, str]:
    """Every stored Prometheus key (name -> value) in Windows Credential Manager. Never log the result."""
    return _enumerate(prefix=prefix, include_values=True)
