"""Encrypted backups of everything Prometheus knows, to the owner's Google Drive every night.

What's inside: memory.db (chats, facts, flashcards, spending, deadlines, reminders…), settings, keys and app
passwords, prompts and what it learned, skills and its own tools, the voice training, the chat archive folder, and
the Prometheus folders in Documents (study, money, lectures). Big model files and the code quarantine are left out.

It is encrypted on the laptop before it leaves (AES-256-GCM, in 8 MB pieces), with a key made from a recovery code
shown to the owner once. Google only ever stores scrambled bytes. To restore on a new laptop:
    prometheus restore <the .pbak file downloaded from Drive>   (it asks for the recovery code)
The newest 14 backups are kept in the Drive folder "Prometheus Backups".
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import secrets
import shutil
import sqlite3
import struct
import tempfile
import time
import zipfile
from pathlib import Path

MAGIC = b"PROMBAK1"
MAGIC2 = b"PROMBAK2"                       # each file has its own key (HKDF from the main key and a random salt)
CHUNK = 8 * 1024 * 1024
KEEP = 14
FOLDER = "Prometheus Backups"
KEY_NAME = "BACKUP_KEY"                    # the key made from the recovery code, kept on this laptop
SKIP_DIRS = {"models", "quarantine", "scripts", "screen", "browser", "__pycache__", "voice-models", "whisper"}
# remembered devices stay out: restoring an older backup must not bring back a device the owner removed (review Q21)
SKIP_FILES = {"devices.json"}
DOC_FOLDERS = ("Prometheus Study", "Prometheus Money", "Prometheus Lectures")
MAX_FILE = 200 * 1024 * 1024
UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
FILES = "https://www.googleapis.com/drive/v3/files"


class BackupError(Exception):
    pass


# -- the recovery code and the key -----------------------------------------------------------
def new_recovery_code() -> str:
    """Six groups of five letters and digits, easy to write down: e.g. 7K2QD-MX9FA-…"""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    raw = "".join(secrets.choice(alphabet) for _ in range(30))
    return "-".join(raw[i:i + 5] for i in range(0, 30, 5))


def _norm(code: str) -> str:
    return "".join(c for c in (code or "").upper() if c.isalnum())


def derive_key(code: str, salt: bytes) -> bytes:
    return hashlib.scrypt(_norm(code).encode(), salt=salt, n=2 ** 15, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32)


def set_up(code: str | None = None) -> str:
    """Make (or take) the recovery code and keep its key on this laptop. Returns the code to show once."""
    from prometheus.config import set_secret

    code = code or new_recovery_code()
    salt = secrets.token_bytes(16)
    set_secret(KEY_NAME, base64.urlsafe_b64encode(salt + derive_key(code, salt)).decode())
    return code


def _stored_key() -> tuple[bytes, bytes]:
    from prometheus.config import get_secret

    raw = get_secret(KEY_NAME)
    if not raw:
        raise BackupError("Backups aren't set up yet: turn them on in Settings (you'll get a recovery code).")
    data = base64.urlsafe_b64decode(raw)
    return data[:16], data[16:]


# -- making the archive ------------------------------------------------------------------------
def _copy_db(db: Path, out: Path) -> None:
    """A consistent copy of the live database (SQLite's own backup, safe while Prometheus is running)."""
    src = sqlite3.connect(str(db))
    dst = sqlite3.connect(str(out))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def _sealed_keys(salt: bytes, key: bytes) -> bytes | None:
    """The keys kept in Windows Credential Manager, sealed with the backup key (they never sit in the zip plain).
    None where the keys live in the data folder's .env (it is in the backup already)."""
    from prometheus import config

    if not config._use_keystore():
        return None
    from prometheus.safety import keystore

    try:
        # M10: the key that signs pre-approved automations (GRANT_SIGNING_KEY) stays on this laptop. After a restore the
        # old grants no longer check out, so every automation asks again until the owner signs a new grant.
        values = {k: v for k, v in keystore.read_all().items() if v and k != "GRANT_SIGNING_KEY"}
    except OSError:
        return None
    if not values:
        return None
    return encrypt_bytes(json.dumps(values).encode("utf-8"), salt, key)


SKIPPED_KEYS: list[str] = []      # names the last restore could not put back (said in the restore message)


def _restore_keys(sealed: bytes, code: str, data: Path) -> int:
    """Put the keys from a backup back: into Credential Manager on a Windows laptop, else into <data>/.env."""
    from prometheus import config

    out = io.BytesIO()
    _decrypt_stream(io.BytesIO(sealed), out, lambda salt: derive_key(code, salt))
    values = json.loads(out.getvalue().decode("utf-8"))
    n = 0
    SKIPPED_KEYS.clear()
    if config._use_keystore():
        for name, value in values.items():
            try:
                config.set_secret(name, value)
                n += 1
            except (ValueError, OSError):
                SKIPPED_KEYS.append(str(name))
        return n
    # no Credential Manager (the cloud copy, Linux): into <data>/.env, with the same name and value checks as a key
    # typed in Settings, and the file's own comment lines kept (review Q37)
    good = {}
    for name, value in values.items():
        try:
            good[str(name)] = config.checked_secret(str(name), value)
        except ValueError:
            SKIPPED_KEYS.append(str(name))
            continue
    env = Path(data) / ".env"
    comments, have = [], {}
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            k, _, v = line.partition("=")
            if line.lstrip().startswith("#"):
                comments.append(line)
            elif k.strip() and v.strip():
                have[k.strip()] = v.strip()
    have.update(good)
    env.write_text("".join(f"{c}\n" for c in comments) + "".join(f"{k}={v}\n" for k, v in have.items()),
                   encoding="utf-8")
    return len(good)


def build_zip(data: Path, home: Path, memory_folder: Path | None, out: Path, keys_sealed: bytes | None = None) -> dict:
    """Write the plain archive to `out`. Returns counts for the report. `keys_sealed`: the Credential Manager keys,
    already sealed with the backup key (review Q2)."""
    data, home = Path(data), Path(home)
    files = 0
    size = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        tmp_db = out.with_suffix(".db")
        if (data / "memory.db").exists():
            _copy_db(data / "memory.db", tmp_db)
            z.write(tmp_db, "data/memory.db")
            tmp_db.unlink(missing_ok=True)
            files += 1
        for root, dirs, names in os.walk(data):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith((".git", "vosk-model"))]
            for n in names:
                p = Path(root) / n
                if n.startswith("memory.db") or n in SKIP_FILES or p.suffix in (".part", ".tmp", ".onnx", ".bin", ".pbak"):
                    continue
                try:
                    st = p.stat()
                except OSError:
                    continue
                if st.st_size > MAX_FILE:
                    continue
                z.write(p, "data/" + str(p.relative_to(data)).replace(os.sep, "/"))
                files += 1
                size += st.st_size
        extra = [(memory_folder, "memory-folder")] if memory_folder and memory_folder.exists() else []
        extra += [(home / "Documents" / f, f"documents/{f}") for f in DOC_FOLDERS if (home / "Documents" / f).exists()]
        for folder, prefix in extra:
            for root, _, names in os.walk(folder):
                for n in names:
                    p = Path(root) / n
                    try:
                        if p.stat().st_size > MAX_FILE:
                            continue
                    except OSError:
                        continue
                    z.write(p, f"{prefix}/" + str(p.relative_to(folder)).replace(os.sep, "/"))
                    files += 1
                    size += p.stat().st_size
        if keys_sealed:
            z.writestr("keys.sealed", keys_sealed)
        z.writestr("backup.json", json.dumps({"made": time.time(), "files": files, "version": 1}))
    return {"files": files, "bytes": size}


# -- encryption: AES-256-GCM in pieces, so big backups never sit whole in memory ------------------
def _file_key(key: bytes, file_salt: bytes) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    return HKDF(algorithm=hashes.SHA256(), length=32, salt=file_salt, info=b"prometheus backup").derive(key)


def _encrypt_stream(fin, fout, salt: bytes, key: bytes) -> None:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    file_salt = secrets.token_bytes(16)
    aes = AESGCM(_file_key(key, file_salt))
    prefix = secrets.token_bytes(4)
    MAGIC_ = MAGIC2
    fout.write(MAGIC2 + salt + file_salt + prefix)
    n = 0
    while True:
        piece = fin.read(CHUNK)
        last = len(piece) < CHUNK
        nonce = prefix + struct.pack(">Q", n)
        sealed = aes.encrypt(nonce, piece, MAGIC_ + struct.pack(">Q?", n, last))
        fout.write(struct.pack(">I", len(sealed)) + sealed)
        n += 1
        if last:
            break


def encrypt_file(src: Path, dst: Path, salt: bytes, key: bytes) -> None:
    with open(src, "rb") as fin, open(dst, "wb") as fout:
        _encrypt_stream(fin, fout, salt, key)


def encrypt_bytes(plain: bytes, salt: bytes, key: bytes) -> bytes:
    """The same sealing as a backup, for something small that is already in memory (Cloudroom storage, M6 6.3)."""
    out = io.BytesIO()
    _encrypt_stream(io.BytesIO(plain), out, salt, key)
    return out.getvalue()


def _decrypt_stream(fin, fout, main_key_for) -> None:
    """main_key_for(salt) gives the main key for the file's salt (from a recovery code, or the key kept on the laptop)."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    magic = fin.read(len(MAGIC))
    if magic == MAGIC2:
        salt, file_salt, prefix = fin.read(16), fin.read(16), fin.read(4)
        aes = AESGCM(_file_key(main_key_for(salt), file_salt))
    elif magic == MAGIC:
        salt, prefix = fin.read(16), fin.read(4)
        aes = AESGCM(main_key_for(salt))
    else:
        raise BackupError("That isn't a Prometheus backup file.")
    n = 0
    while True:
        size_raw = fin.read(4)
        if len(size_raw) < 4:
            raise BackupError("The backup file is cut short (download it again).")
        sealed = fin.read(struct.unpack(">I", size_raw)[0])
        nonce = prefix + struct.pack(">Q", n)
        for last in (False, True):
            try:
                piece = aes.decrypt(nonce, sealed, magic + struct.pack(">Q?", n, last))
                break
            except InvalidTag:
                piece = None
        if piece is None:
            raise BackupError("Wrong recovery code, or the file was changed.")
        fout.write(piece)
        n += 1
        if last:
            if fin.read(1):              # nothing may follow the last piece (review of M6 6.3)
                raise BackupError("Wrong recovery code, or the file was changed.")
            break


def decrypt_file(src: Path, dst: Path, code: str) -> None:
    with open(src, "rb") as fin, open(dst, "wb") as fout:
        _decrypt_stream(fin, fout, lambda salt: derive_key(code, salt))


def decrypt_bytes(sealed: bytes, key: bytes, salt: bytes) -> bytes:
    """Open something sealed with encrypt_bytes, using the key kept on this laptop (and its salt)."""
    def main_key(file_salt: bytes) -> bytes:
        if file_salt != salt:
            raise BackupError("Wrong recovery code, or the file was changed.")
        return key

    out = io.BytesIO()
    try:
        _decrypt_stream(io.BytesIO(sealed), out, main_key)
    except struct.error as e:
        raise BackupError("The file is cut short.") from e
    return out.getvalue()


# -- Drive --------------------------------------------------------------------------------------
def _folder_id(g, store) -> str:
    fid = store.kv_get("backup_folder_id") or ""
    if fid:
        return fid
    made = g._call("POST", FILES, json={"name": FOLDER, "mimeType": "application/vnd.google-apps.folder"}).json()
    store.kv_set("backup_folder_id", made["id"])
    return made["id"]


def upload(g, store, path: Path, name: str) -> str:
    """Resumable upload in 8 MB pieces. Returns the Drive file id."""
    folder = _folder_id(g, store)
    start = g._call("POST", UPLOAD, params={"uploadType": "resumable"},
                    json={"name": name, "parents": [folder], "mimeType": "application/octet-stream"})
    url = start.headers.get("Location")
    if not url:
        raise BackupError("Google Drive didn't accept the upload.")
    total = path.stat().st_size
    from prometheus.jobs import limits

    with open(path, "rb") as f:
        sent = 0
        while True:
            if limits.stop_requested():                # STOP ALL ends an upload between pieces (M7 F13)
                raise BackupError("Stopped before the upload finished.")
            piece = f.read(CHUNK)
            end = sent + len(piece) - 1
            headers = {"Authorization": f"Bearer {g._token()}",
                       "Content-Range": f"bytes {sent}-{end}/{total}" if piece else f"bytes */{total}"}
            resp = g.http.put(url, content=piece, headers=headers, timeout=300)
            if resp.status_code in (200, 201):
                return resp.json().get("id", "")
            if resp.status_code != 308:
                raise BackupError(f"Upload stopped (Google said {resp.status_code}).")
            sent += len(piece)
            if not piece:
                raise BackupError("Upload didn't finish.")


def prune(g, store, keep: int = KEEP) -> int:
    folder = _folder_id(g, store)
    files = g._call("GET", FILES, params={"q": f"'{folder}' in parents and trashed = false",
                                          "orderBy": "createdTime desc", "fields": "files(id,name)",
                                          "pageSize": 100}).json().get("files", [])
    old = [f for f in files if f["name"].endswith(".pbak")][keep:]
    for f in old:
        g._call("DELETE", f"{FILES}/{f['id']}")
    return len(old)


def run(services, google=None, kind: str = "laptop") -> str:
    """Make, encrypt and upload tonight's backup. Returns what happened."""
    from prometheus.config import data_dir

    salt, key = _stored_key()
    data = data_dir()
    archive = getattr(services, "archive", None)
    memory_folder = Path(archive.folder) if archive is not None and getattr(archive, "folder", None) else None
    with tempfile.TemporaryDirectory(prefix="prom-backup-") as tmp:
        plain, sealed = Path(tmp) / "backup.zip", Path(tmp) / "backup.pbak"
        counts = build_zip(data, services.home, memory_folder, plain, keys_sealed=_sealed_keys(salt, key))
        encrypt_file(plain, sealed, salt, key)
        plain.unlink()
        size = sealed.stat().st_size
        name = f"Prometheus {kind} {time.strftime('%Y-%m-%d %H%M')}.pbak"
        from prometheus import cloudroom_storage

        if cloudroom_storage.enabled(getattr(services, "settings", None)):      # M6 6.3: the Cloudroom folder instead
            storage = cloudroom_storage.queue_backup(services, sealed, name)
            try:
                waiting = storage.flush()["waiting"]
            except Exception:                                                   # noqa: BLE001 - it stays queued
                waiting = len(storage.pending())
            services.store.kv_set("backup_last", json.dumps({"when": time.time(), "files": counts["files"],
                                                             "bytes": size, "name": name}))
            return (f"Backed up {counts['files']} files ({size / 1024 ** 2:.1f} MB, encrypted) for the Cloudroom "
                    f"folder on Drive as {name}" + ("; it waits to be uploaded." if waiting else "; uploaded."))
        if google is None:
            from prometheus.connectors.google import Google

            google = Google()
        upload(google, services.store, sealed, name)
        removed = prune(google, services.store)
    services.store.kv_set("backup_last", json.dumps({"when": time.time(), "files": counts["files"],
                                                     "bytes": size, "name": name}))
    return (f"Backed up {counts['files']} files ({size / 1024 ** 2:.1f} MB, encrypted) to Drive as {name}"
            + (f"; removed {removed} old backup(s)." if removed else "."))


def restore(file: Path, code: str, data: Path, home: Path, overwrite: bool = False) -> str:
    """Put a backup back on this laptop. Prometheus must not be running."""
    data, home = Path(data), Path(home)
    if (data / "memory.db").exists() and not overwrite:
        raise BackupError(f"{data} already has a Prometheus memory. Restore with --overwrite to replace it "
                          "(the current one is kept as memory.db.before-restore).")
    with tempfile.TemporaryDirectory(prefix="prom-restore-") as tmp:
        plain = Path(tmp) / "backup.zip"
        decrypt_file(Path(file), plain, code)
        if (data / "memory.db").exists():
            (data / "memory.db").replace(data / "memory.db.before-restore")
        n, keys, kept = 0, 0, 0
        SKIPPED_KEYS.clear()
        aside = data / "before-restore" / time.strftime("%Y-%m-%d %H-%M-%S")
        with zipfile.ZipFile(plain) as z:
            for item in z.infolist():
                name = item.filename
                if name == "keys.sealed":
                    keys = _restore_keys(z.read(item), code, data)
                    continue
                if name == "backup.json" or name.endswith("/"):
                    continue
                from prometheus.memory.archive import FOLDER_NAME

                if name.startswith("data/"):
                    base, rest = data, name[5:]
                    if Path(rest).name in SKIP_FILES:          # an older backup's devices stay gone (review Q21)
                        continue
                elif name.startswith("documents/"):
                    base, rest = home / "Documents", name[10:]
                elif name.startswith("memory-folder/"):
                    base, rest = home / FOLDER_NAME, name[14:]
                else:
                    continue
                base = base.resolve()
                target = (base / rest).resolve()
                if base not in target.parents:                 # each file stays inside its own folder
                    raise BackupError("The backup has a file pointing outside its folder; stopped.")
                target.parent.mkdir(parents=True, exist_ok=True)
                if not name.startswith("data/") and target.is_file():
                    # a document of today is kept, not lost, when the backup's copy is written over it (Q19)
                    keep = aside / name.split("/", 1)[0] / target.relative_to(base)
                    keep.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(target, keep)
                    kept += 1
                with z.open(item) as src, open(target, "wb") as dst:
                    dst.write(src.read())
                n += 1
    return (f"Restored {n} files" + (f" and {keys} keys" if keys else "")
            + (f". These keys could not be put back, so enter them again in Settings: {', '.join(SKIPPED_KEYS)}"
               if SKIPPED_KEYS else "")
            + (f". The {kept} files it wrote over are kept in {aside}" if kept else "")
            + ". Start Prometheus and sign in with your usual password.")
