"""RecallLeaf (续页) local SQLite snapshot, pre-upgrade protection, and safe rollback.

Security invariants (0.1.7):
1. Real archive identity binding: every database has a persistent `archive_id` in
   `settings(key='archive_id')` and stores snapshots in `<db_dir>/snapshots/<archive_id>/`,
   preventing independent databases in the same directory from overwriting each other.
2. Strict trusted manifest: `manifest.json` (version 2) is mandatory; missing/corrupted
   manifests or SHA-256 / size / archive_id mismatches fail closed.
3. Exclusive offline restore lock: running `MemoryHTTPServer` or `CloudAgentGatewayServer`
   holds a shared lock on `<db_path>.lock`; `restore_snapshot` requires a non-blocking
   exclusive lock (POSIX `fcntl.flock` / Windows Win32 `LockFileEx`), refusing live restores.
4. Prune target protection: creating a `pre-rollback` safety snapshot protects the restore
   target ID from `max_keep` pruning.
5. Zero credential/grant resurrection: restoring a snapshot unconditionally revokes all
   pre-restore `agents` and `scoped_tokens`, zeroes remote/import/note write flags, clears
   all `grants` and `note_grants`, preserves an active `kill_switch`, and records a
   committed `snapshot.restore` audit entry before atomically replacing the database.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timezone
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import sys

if __name__ == "__main__" and not __package__:
    _repo_root = str(Path(__file__).resolve().parent.parent)
    if _repo_root not in sys.path:
        sys.path.insert(0, _repo_root)
    __package__ = "public_memory"

from . import __version__

if os.name == "nt":
    import ctypes
    from ctypes import wintypes
    import msvcrt

    _LOCKFILE_FAIL_IMMEDIATELY = 0x00000001
    _LOCKFILE_EXCLUSIVE_LOCK = 0x00000002

    class _WIN_OVERLAPPED(ctypes.Structure):
        _fields_ = [
            ("Internal", ctypes.c_void_p),
            ("InternalHigh", ctypes.c_void_p),
            ("Offset", wintypes.DWORD),
            ("OffsetHigh", wintypes.DWORD),
            ("hEvent", wintypes.HANDLE),
        ]

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.LockFileEx.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(_WIN_OVERLAPPED),
    ]
    _kernel32.LockFileEx.restype = wintypes.BOOL
    _kernel32.UnlockFileEx.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(_WIN_OVERLAPPED),
    ]
    _kernel32.UnlockFileEx.restype = wintypes.BOOL
else:
    import fcntl


PUBLIC_DB_ID = 0x4D4E5055
SNAPSHOT_REASONS = frozenset(("manual", "pre-upgrade", "pre-rollback"))
_SNAP_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{2,96}\Z")
_ARCHIVE_ID_RE = re.compile(r"^arc-[0-9a-f]{24}\Z")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}\Z")
MANIFEST_VERSION = 2
MAX_NOTE_LEN = 160
DEFAULT_MAX_KEEP = 30


class DatabaseInUseError(RuntimeError):
    """Raised when an exclusive offline operation cannot run while a service is active."""


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def new_archive_id() -> str:
    return f"arc-{secrets.token_hex(12)}"


def _validate_archive_id(value: object) -> str:
    if not isinstance(value, str) or not _ARCHIVE_ID_RE.fullmatch(value):
        raise ValueError("invalid archive_id")
    return value


def db_lock_path(db_path: Path | str) -> Path:
    dbp = Path(db_path)
    if dbp.is_symlink():
        raise ValueError("database symbolic links are not supported")
    lock_path = Path(str(dbp) + ".lock")
    if lock_path.is_symlink():
        raise ValueError("database lock symbolic links are not supported")
    return lock_path


class DatabaseServiceLock:
    """Cross-platform shared/exclusive lock bound to `<db_path>.lock`.

    Running `MemoryHTTPServer` and `CloudAgentGatewayServer` hold shared locks so they
    can coexist on the same SQLite database, while offline `restore_snapshot` requires
    a non-blocking exclusive lock and refuses to run while any service holds the DB.
    """

    def __init__(self, db_path: Path | str, *, exclusive: bool = False):
        self.db_path = Path(db_path)
        self.lock_path = db_lock_path(self.db_path)
        self.exclusive = bool(exclusive)
        self._fd: int | None = None

    def acquire(self) -> "DatabaseServiceLock":
        if self._fd is not None:
            return self
        if self.db_path.is_symlink() or self.lock_path.is_symlink():
            raise ValueError("database symbolic links are not supported")
        self.lock_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        flags = os.O_CREAT | os.O_RDWR
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        fd = os.open(self.lock_path, flags, 0o600)
        try:
            if os.name != "nt":
                try:
                    os.fchmod(fd, 0o600)
                except OSError:
                    pass
                op = (fcntl.LOCK_EX if self.exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB
                try:
                    fcntl.flock(fd, op)
                except OSError as exc:
                    if exc.errno in (errno.EACCES, errno.EAGAIN, getattr(errno, "EWOULDBLOCK", errno.EAGAIN)):
                        raise DatabaseInUseError(
                            "database is in use by a running RecallLeaf service; "
                            "stop all local server and gateway instances before restoring"
                        ) from None
                    raise
            else:
                handle = msvcrt.get_osfhandle(fd)
                ov = _WIN_OVERLAPPED()
                win_flags = _LOCKFILE_FAIL_IMMEDIATELY | (
                    _LOCKFILE_EXCLUSIVE_LOCK if self.exclusive else 0
                )
                ok = _kernel32.LockFileEx(handle, win_flags, 0, 1, 0, ctypes.byref(ov))
                if not ok:
                    raise DatabaseInUseError(
                        "database is in use by a running RecallLeaf service; "
                        "stop all local server and gateway instances before restoring"
                    )
        except BaseException:
            try:
                os.close(fd)
            except OSError:
                pass
            raise
        self._fd = fd
        return self

    def release(self) -> None:
        fd = self._fd
        if fd is None:
            return
        self._fd = None
        try:
            if os.name != "nt":
                try:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                except OSError:
                    pass
            else:
                try:
                    handle = msvcrt.get_osfhandle(fd)
                    ov = _WIN_OVERLAPPED()
                    _kernel32.UnlockFileEx(handle, 0, 1, 0, ctypes.byref(ov))
                except OSError:
                    pass
        finally:
            try:
                os.close(fd)
            except OSError:
                pass

    def __enter__(self) -> "DatabaseServiceLock":
        return self.acquire()

    def __exit__(self, exc_type, exc, tb) -> None:
        self.release()


def _sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    total = 0
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            digest.update(chunk)
            total += len(chunk)
    return digest.hexdigest(), total


def read_archive_id(db_path: Path | str) -> str | None:
    """Read the persisted `archive_id` from a SQLite DB without mutating it."""
    dbp = Path(db_path)
    if dbp.is_symlink() or not dbp.is_file() or dbp.stat().st_size == 0:
        return None
    uri = dbp.resolve().as_uri() + "?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=10)) as db:
            has_settings = (
                db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='settings'"
                ).fetchone()
                is not None
            )
            if not has_settings:
                return None
            row = db.execute("SELECT value FROM settings WHERE key='archive_id'").fetchone()
            if row and isinstance(row[0], str) and _ARCHIVE_ID_RE.fullmatch(row[0]):
                return row[0]
            return None
    except sqlite3.DatabaseError:
        return None


def ensure_archive_id(db_path: Path | str, *, archive_id: str | None = None) -> str:
    """Ensure a valid `archive_id` is persisted inside `settings` without changing schema version."""
    dbp = Path(db_path)
    if dbp.is_symlink():
        raise ValueError("database symbolic links are not supported")
    if not dbp.is_file() or dbp.stat().st_size == 0:
        raise ValueError("database file does not exist or is empty")
    existing = read_archive_id(dbp)
    if existing is not None:
        if archive_id is not None and _validate_archive_id(archive_id) != existing:
            raise ValueError("archive_id mismatch with database identity")
        return existing
    chosen = _validate_archive_id(archive_id) if archive_id is not None else new_archive_id()
    with closing(sqlite3.connect(dbp, timeout=10)) as db:
        app_id = int(db.execute("PRAGMA application_id").fetchone()[0])
        if app_id != PUBLIC_DB_ID:
            raise ValueError("not a public-template database")
        db.execute("BEGIN IMMEDIATE")
        try:
            db.execute(
                "CREATE TABLE IF NOT EXISTS settings ("
                "key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL)"
            )
            row = db.execute("SELECT value FROM settings WHERE key='archive_id'").fetchone()
            if row and isinstance(row[0], str) and _ARCHIVE_ID_RE.fullmatch(row[0]):
                chosen = row[0]
            else:
                db.execute(
                    "INSERT OR REPLACE INTO settings(key,value,updated_at) VALUES('archive_id',?,?)",
                    (chosen, _now_utc().isoformat()),
                )
            db.commit()
        except BaseException:
            db.rollback()
            raise
    return chosen


def _snapshot_root(db_path: Path) -> Path:
    dbp = Path(db_path)
    if dbp.is_symlink():
        raise ValueError("database symbolic links are not supported")
    root = dbp.parent / "snapshots"
    if root.is_symlink():
        raise ValueError("snapshot directory symbolic links are not supported")
    return root


def _snapshot_dir(db_path: Path, archive_id: str) -> Path:
    valid_aid = _validate_archive_id(archive_id)
    root = _snapshot_root(db_path)
    snap_dir = root / valid_aid
    if snap_dir.is_symlink():
        raise ValueError("archive snapshot directory symbolic links are not supported")
    return snap_dir


def snapshot_dir_for_db(db_path: Path | str, *, archive_id: str | None = None) -> Path | None:
    """Return the archive-isolated snapshot directory for `db_path`, or None if unbound."""
    dbp = Path(db_path)
    aid = _validate_archive_id(archive_id) if archive_id is not None else read_archive_id(dbp)
    if aid is None:
        return None
    return _snapshot_dir(dbp, aid)


def _manifest_path(snap_dir: Path) -> Path:
    return snap_dir / "manifest.json"


def _validate_manifest_entry(entry: object, expected_archive_id: str) -> dict | None:
    if not isinstance(entry, dict):
        return None
    snap_id = entry.get("id")
    filename = entry.get("filename")
    sha256 = entry.get("sha256")
    size_bytes = entry.get("size_bytes")
    entry_aid = entry.get("archive_id")
    if (
        not isinstance(snap_id, str)
        or not _SNAP_ID_RE.fullmatch(snap_id)
        or not isinstance(filename, str)
        or "/" in filename
        or "\\" in filename
        or filename in ("", ".", "..")
        or not isinstance(sha256, str)
        or not _HEX64_RE.fullmatch(sha256)
        or type(size_bytes) is not int
        or size_bytes <= 0
        or entry_aid != expected_archive_id
    ):
        return None
    return entry


def _read_manifest_strict(snap_dir: Path, expected_archive_id: str) -> tuple[bool, list[dict], str | None]:
    mpath = _manifest_path(snap_dir)
    if mpath.is_symlink():
        return False, [], "snapshot manifest symbolic links are not supported"
    if not mpath.exists() or not mpath.is_file():
        return False, [], "snapshot manifest.json is missing"
    try:
        data = json.loads(mpath.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False, [], "snapshot manifest.json is unreadable or corrupted"
    if not isinstance(data, dict):
        return False, [], "snapshot manifest.json has invalid structure"
    if data.get("manifest_version") != MANIFEST_VERSION:
        return False, [], "snapshot manifest version is unsupported or untrusted"
    if data.get("archive_id") != expected_archive_id:
        return False, [], "snapshot manifest archive_id does not match target database"
    raw_entries = data.get("snapshots")
    if not isinstance(raw_entries, list):
        return False, [], "snapshot manifest entries list is invalid"
    cleaned: list[dict] = []
    for item in raw_entries:
        valid = _validate_manifest_entry(item, expected_archive_id)
        if valid is None:
            return False, [], "snapshot manifest contains invalid or mismatched entry"
        cleaned.append(valid)
    return True, cleaned, None


def _write_manifest(snap_dir: Path, archive_id: str, entries: list[dict]) -> None:
    payload = json.dumps(
        {
            "manifest_version": MANIFEST_VERSION,
            "archive_id": _validate_archive_id(archive_id),
            "snapshots": entries,
        },
        ensure_ascii=False,
        indent=2,
    ).encode("utf-8")
    tmp = snap_dir / f".manifest-{secrets.token_hex(6)}.tmp"
    fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    os.replace(tmp, _manifest_path(snap_dir))


def _inspect_sqlite(path: Path) -> dict:
    uri = path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=10)) as db:
        app_id = int(db.execute("PRAGMA application_id").fetchone()[0])
        schema_version = int(db.execute("PRAGMA user_version").fetchone()[0])
        integrity_rows = [row[0] for row in db.execute("PRAGMA integrity_check(10)").fetchall()]
        integrity_ok = integrity_rows == ["ok"]
        tables = {
            row[0]
            for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        archive_id = None
        if "settings" in tables:
            arow = db.execute("SELECT value FROM settings WHERE key='archive_id'").fetchone()
            if arow and isinstance(arow[0], str) and _ARCHIVE_ID_RE.fullmatch(arow[0]):
                archive_id = arow[0]
        counts = {}
        for table, key in (
            ("records", "records"),
            ("agents", "agents"),
            ("grants", "grants"),
            ("agent_notes", "notes"),
        ):
            if table in tables:
                counts[key] = int(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            else:
                counts[key] = 0
        return {
            "application_id": app_id,
            "public_db_id_ok": app_id == PUBLIC_DB_ID,
            "schema_version": schema_version,
            "archive_id": archive_id,
            "integrity_ok": integrity_ok,
            "counts": counts,
        }


def _clean_note(note: str) -> str:
    if not isinstance(note, str):
        raise ValueError("snapshot note must be text")
    text = note.strip()
    if len(text) > MAX_NOTE_LEN or "\x00" in text:
        raise ValueError("snapshot note length or content is invalid")
    return text


def _prune_snapshots(
    snap_dir: Path,
    entries: list[dict],
    max_keep: int,
    *,
    protect_ids: tuple[str, ...] | set[str] | list[str] = (),
) -> list[dict]:
    if max_keep <= 0 or len(entries) <= max_keep:
        return entries
    pinned: set[str] = {pid for pid in protect_ids if isinstance(pid, str) and pid}
    ordered = sorted(entries, key=lambda e: str(e.get("created_at", "")), reverse=True)
    soft_protected: set[str] = set(pinned)
    for reason in ("pre-upgrade", "pre-rollback"):
        for item in ordered:
            if item.get("reason") == reason:
                soft_protected.add(item["id"])
                break
    kept: list[dict] = []
    removed: list[dict] = []
    for item in ordered:
        if len(kept) < max_keep or item["id"] in soft_protected:
            kept.append(item)
        else:
            removed.append(item)
    while len(kept) > max_keep:
        # First evict oldest non-protected entry; if none, evict oldest non-pinned soft-protected entry.
        idx = next(
            (i for i in range(len(kept) - 1, -1, -1) if kept[i]["id"] not in soft_protected),
            None,
        )
        if idx is None:
            idx = next(
                (i for i in range(len(kept) - 1, -1, -1) if kept[i]["id"] not in pinned),
                None,
            )
        if idx is None:
            # Never evict explicitly pinned restore targets even if pinned count >= max_keep.
            break
        removed.append(kept.pop(idx))
    for item in removed:
        fname = item.get("filename")
        if isinstance(fname, str) and "/" not in fname and "\\" not in fname:
            target = snap_dir / fname
            if target.exists() and not target.is_symlink():
                try:
                    target.unlink()
                except OSError:
                    pass
    return kept


def create_snapshot(
    db_path: Path | str,
    *,
    reason: str = "manual",
    note: str = "",
    app_version: str | None = None,
    max_keep: int = DEFAULT_MAX_KEEP,
    archive_id: str | None = None,
    protect_ids: tuple[str, ...] = (),
) -> dict:
    """Create a consistent, SHA-256 verified, archive-bound SQLite backup."""
    if reason not in SNAPSHOT_REASONS:
        raise ValueError("reason must be manual, pre-upgrade, or pre-rollback")
    clean_note = _clean_note(note)
    dbp = Path(db_path)
    if dbp.is_symlink():
        raise ValueError("database symbolic links are not supported")
    if not dbp.is_file() or dbp.stat().st_size == 0:
        raise ValueError("database file does not exist or is empty")

    info = _inspect_sqlite(dbp)
    if not info["public_db_id_ok"]:
        raise ValueError("not a public-template database")
    if not info["integrity_ok"]:
        raise ValueError("source database failed SQLite integrity_check")

    if info["archive_id"] is not None:
        if archive_id is not None and _validate_archive_id(archive_id) != info["archive_id"]:
            raise ValueError("archive_id mismatch with source database")
        bound_archive_id = info["archive_id"]
    elif archive_id is not None and reason == "pre-upgrade" and info["schema_version"] < 7:
        # Preserve legacy pre-upgrade database bytes untouched while binding manifest to the new archive_id.
        bound_archive_id = _validate_archive_id(archive_id)
    else:
        bound_archive_id = ensure_archive_id(dbp, archive_id=archive_id)

    snap_root = _snapshot_root(dbp)
    snap_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name != "nt":
        snap_root.chmod(0o700)
    snap_dir = _snapshot_dir(dbp, bound_archive_id)
    snap_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name != "nt":
        snap_dir.chmod(0o700)

    now = _now_utc()
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    snap_id = f"snap-{stamp}-{reason}-{secrets.token_hex(3)}"
    filename = f"{snap_id}.sqlite3"
    final_path = snap_dir / filename
    tmp_path = snap_dir / f".{snap_id}.tmp"

    fd = os.open(tmp_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    try:
        src_uri = dbp.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(src_uri, uri=True, timeout=10)) as src:
            with closing(sqlite3.connect(tmp_path, timeout=10)) as dst:
                src.backup(dst)
                dst.commit()
        if os.name != "nt":
            tmp_path.chmod(0o600)
        verify_info = _inspect_sqlite(tmp_path)
        if not verify_info["public_db_id_ok"] or not verify_info["integrity_ok"]:
            raise RuntimeError("snapshot backup verification failed")
        if verify_info["archive_id"] is not None and verify_info["archive_id"] != bound_archive_id:
            raise RuntimeError("snapshot backup archive_id verification failed")
        sha256, size_bytes = _sha256_file(tmp_path)
        os.replace(tmp_path, final_path)
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise

    entry = {
        "id": snap_id,
        "archive_id": bound_archive_id,
        "filename": filename,
        "reason": reason,
        "note": clean_note,
        "created_at": now.isoformat(),
        "app_version": app_version or __version__,
        "schema_version": verify_info["schema_version"],
        "size_bytes": size_bytes,
        "sha256": sha256,
        "counts": verify_info["counts"],
    }
    mpath = _manifest_path(snap_dir)
    if mpath.exists():
        manifest_ok, entries, manifest_err = _read_manifest_strict(snap_dir, bound_archive_id)
        if not manifest_ok:
            try:
                final_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise ValueError(manifest_err or "existing snapshot manifest is corrupted")
    else:
        entries = []
    entries = [e for e in entries if e.get("id") != snap_id]
    entries.insert(0, entry)
    entries = _prune_snapshots(snap_dir, entries, max_keep, protect_ids=(snap_id, *protect_ids))
    _write_manifest(snap_dir, bound_archive_id, entries)
    return {**entry, "exists": True}


def list_snapshots(db_path: Path | str, *, archive_id: str | None = None) -> list[dict]:
    """List verified-manifest local snapshots for this archive only (newest first)."""
    dbp = Path(db_path)
    bound_aid = _validate_archive_id(archive_id) if archive_id is not None else read_archive_id(dbp)
    if bound_aid is None:
        return []
    snap_dir = _snapshot_dir(dbp, bound_aid)
    if not snap_dir.is_dir():
        return []
    manifest_ok, entries, _ = _read_manifest_strict(snap_dir, bound_aid)
    if not manifest_ok:
        return []
    entries.sort(key=lambda e: str(e.get("created_at", "")), reverse=True)
    result = []
    for item in entries:
        fname = item.get("filename")
        exists = False
        if isinstance(fname, str) and "/" not in fname and "\\" not in fname:
            candidate = snap_dir / fname
            exists = candidate.is_file() and not candidate.is_symlink()
        result.append(
            {
                "id": item["id"],
                "archive_id": bound_aid,
                "reason": item.get("reason", "manual"),
                "note": item.get("note", ""),
                "created_at": item.get("created_at", ""),
                "app_version": item.get("app_version", ""),
                "schema_version": item.get("schema_version", 0),
                "size_bytes": item.get("size_bytes", 0),
                "sha256": item.get("sha256", ""),
                "counts": item.get("counts", {}),
                "exists": exists,
            }
        )
    return result


def verify_snapshot(
    db_path: Path | str,
    snapshot_id: str,
    *,
    expected_archive_id: str | None = None,
) -> dict:
    """Strictly verify trusted manifest, archive_id binding, SHA-256, size, PUBLIC_DB_ID, and SQLite integrity."""
    if not isinstance(snapshot_id, str) or not _SNAP_ID_RE.fullmatch(snapshot_id):
        raise ValueError("invalid snapshot id")
    dbp = Path(db_path)
    if dbp.is_symlink():
        raise ValueError("database symbolic links are not supported")

    db_aid = read_archive_id(dbp)
    if expected_archive_id is not None:
        req_aid = _validate_archive_id(expected_archive_id)
        if db_aid is not None and db_aid != req_aid:
            return {
                "id": snapshot_id,
                "ok": False,
                "manifest_ok": False,
                "archive_id_match": False,
                "sha256_match": False,
                "size_match": False,
                "integrity_ok": False,
                "public_db_id_ok": False,
                "archive_id": db_aid,
                "schema_version": 0,
                "size_bytes": 0,
                "sha256": "",
                "counts": {},
                "error": "requested archive_id does not match target database",
            }
        target_aid = req_aid
    else:
        target_aid = db_aid

    if target_aid is None:
        return {
            "id": snapshot_id,
            "ok": False,
            "manifest_ok": False,
            "archive_id_match": False,
            "sha256_match": False,
            "size_match": False,
            "integrity_ok": False,
            "public_db_id_ok": False,
            "archive_id": None,
            "schema_version": 0,
            "size_bytes": 0,
            "sha256": "",
            "counts": {},
            "error": "target database has no archive_id; refusing unauthenticated snapshot verification",
        }

    snap_dir = _snapshot_dir(dbp, target_aid)
    if not snap_dir.is_dir():
        return {
            "id": snapshot_id,
            "ok": False,
            "manifest_ok": False,
            "archive_id_match": False,
            "sha256_match": False,
            "size_match": False,
            "integrity_ok": False,
            "public_db_id_ok": False,
            "archive_id": target_aid,
            "schema_version": 0,
            "size_bytes": 0,
            "sha256": "",
            "counts": {},
            "error": "archive snapshot directory not found",
        }

    manifest_ok, entries, manifest_err = _read_manifest_strict(snap_dir, target_aid)
    if not manifest_ok:
        return {
            "id": snapshot_id,
            "ok": False,
            "manifest_ok": False,
            "archive_id_match": False,
            "sha256_match": False,
            "size_match": False,
            "integrity_ok": False,
            "public_db_id_ok": False,
            "archive_id": target_aid,
            "schema_version": 0,
            "size_bytes": 0,
            "sha256": "",
            "counts": {},
            "error": manifest_err or "trusted snapshot manifest is missing or invalid",
        }

    entry = next((e for e in entries if e.get("id") == snapshot_id), None)
    if entry is None:
        return {
            "id": snapshot_id,
            "ok": False,
            "manifest_ok": False,
            "archive_id_match": False,
            "sha256_match": False,
            "size_match": False,
            "integrity_ok": False,
            "public_db_id_ok": False,
            "archive_id": target_aid,
            "schema_version": 0,
            "size_bytes": 0,
            "sha256": "",
            "counts": {},
            "error": "snapshot id not registered in trusted archive manifest",
        }

    target = snap_dir / entry["filename"]
    if target.is_symlink() or not target.is_file():
        return {
            "id": snapshot_id,
            "ok": False,
            "manifest_ok": True,
            "archive_id_match": False,
            "sha256_match": False,
            "size_match": False,
            "integrity_ok": False,
            "public_db_id_ok": False,
            "archive_id": target_aid,
            "schema_version": 0,
            "size_bytes": 0,
            "sha256": "",
            "counts": {},
            "error": "snapshot file not found",
        }

    actual_sha, actual_size = _sha256_file(target)
    sha_match = actual_sha == entry["sha256"]
    size_match = actual_size == entry["size_bytes"]
    try:
        info = _inspect_sqlite(target)
    except sqlite3.DatabaseError:
        return {
            "id": snapshot_id,
            "ok": False,
            "manifest_ok": True,
            "archive_id_match": False,
            "sha256_match": sha_match,
            "size_match": size_match,
            "integrity_ok": False,
            "public_db_id_ok": False,
            "archive_id": target_aid,
            "schema_version": 0,
            "size_bytes": actual_size,
            "sha256": actual_sha,
            "counts": {},
            "error": "snapshot is not a readable SQLite database",
        }

    snap_aid = info["archive_id"]
    legacy_pre_upgrade_allowed = (
        snap_aid is None
        and entry.get("reason") == "pre-upgrade"
        and info["schema_version"] < 7
    )
    archive_id_match = (snap_aid == target_aid) or legacy_pre_upgrade_allowed

    ok = bool(
        manifest_ok
        and archive_id_match
        and sha_match
        and size_match
        and info["public_db_id_ok"]
        and info["integrity_ok"]
    )
    error_msg = None
    if not sha_match:
        error_msg = "SHA-256 mismatch against snapshot manifest"
    elif not size_match:
        error_msg = "snapshot file size mismatch against manifest"
    elif not info["public_db_id_ok"]:
        error_msg = "snapshot application_id does not match RecallLeaf public database"
    elif not info["integrity_ok"]:
        error_msg = "snapshot failed SQLite PRAGMA integrity_check"
    elif not archive_id_match:
        error_msg = "snapshot internal archive_id does not match target database"

    return {
        "id": snapshot_id,
        "ok": ok,
        "manifest_ok": manifest_ok,
        "archive_id_match": archive_id_match,
        "sha256_match": sha_match,
        "size_match": size_match,
        "integrity_ok": info["integrity_ok"],
        "public_db_id_ok": info["public_db_id_ok"],
        "archive_id": target_aid,
        "snapshot_archive_id": snap_aid,
        "schema_version": info["schema_version"],
        "size_bytes": actual_size,
        "sha256": actual_sha,
        "counts": info["counts"],
        "error": error_msg,
    }


def _read_live_kill_switch(dbp: Path) -> bool:
    if not dbp.is_file() or dbp.stat().st_size == 0:
        return False
    uri = dbp.resolve().as_uri() + "?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=5)) as db:
            has_settings = (
                db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='settings'"
                ).fetchone()
                is not None
            )
            if not has_settings:
                return False
            row = db.execute("SELECT value FROM settings WHERE key='kill_switch'").fetchone()
            return row is not None and row[0] == "1"
    except sqlite3.DatabaseError:
        return False


def _probe_and_checkpoint_live_db(dbp: Path) -> None:
    """Confirm no external SQLite writer holds `dbp` and flush any live WAL before replacement."""
    if not dbp.is_file() or dbp.stat().st_size == 0:
        return
    try:
        with closing(sqlite3.connect(dbp, timeout=0.5)) as db:
            db.execute("BEGIN IMMEDIATE")
            db.rollback()
            mode = db.execute("PRAGMA journal_mode").fetchone()
            if mode and str(mode[0]).lower() == "wal":
                db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except sqlite3.OperationalError as exc:
        if "locked" in str(exc).lower() or "busy" in str(exc).lower():
            raise DatabaseInUseError(
                "database is locked by another process; stop all active RecallLeaf services before restoring"
            ) from None
        raise


def _neutralize_restored_credentials(
    tmp_path: Path,
    *,
    target_archive_id: str,
    preserve_kill_switch: bool,
) -> dict:
    """Ensure a restored snapshot can NEVER resurrect revoked tokens, grants, or remote writes."""
    now = _now_utc().isoformat()
    agents_revoked = 0
    scoped_tokens_revoked = 0
    grants_cleared = 0
    note_grants_cleared = 0

    with closing(sqlite3.connect(tmp_path, timeout=10)) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA secure_delete = ON")
        db.execute("BEGIN IMMEDIATE")
        try:
            tables = {
                row[0]
                for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if "agents" in tables:
                agent_cols = {
                    row[1] for row in db.execute("PRAGMA table_info(agents)").fetchall()
                }
                if "revoked_at" in agent_cols:
                    agents_revoked = int(
                        db.execute("SELECT COUNT(*) FROM agents WHERE revoked_at IS NULL").fetchone()[0]
                    )
                    set_clauses = ["revoked_at = COALESCE(revoked_at, ?)"]
                    params: list[object] = [now]
                    for flag_col in (
                        "can_import",
                        "allow_remote_import",
                        "can_write_notes",
                        "allow_remote_notes",
                    ):
                        if flag_col in agent_cols:
                            set_clauses.append(f"{flag_col} = 0")
                    db.execute(f"UPDATE agents SET {', '.join(set_clauses)}", params)

            if "scoped_tokens" in tables:
                scoped_tokens_revoked = int(
                    db.execute(
                        "SELECT COUNT(*) FROM scoped_tokens WHERE revoked_at IS NULL"
                    ).fetchone()[0]
                )
                db.execute(
                    "UPDATE scoped_tokens SET revoked_at = COALESCE(revoked_at, ?)",
                    (now,),
                )

            if "grants" in tables:
                grants_cleared = int(db.execute("SELECT COUNT(*) FROM grants").fetchone()[0])
                db.execute("DELETE FROM grants")

            if "note_grants" in tables:
                note_grants_cleared = int(
                    db.execute("SELECT COUNT(*) FROM note_grants").fetchone()[0]
                )
                db.execute("DELETE FROM note_grants")

            allow_rules_disabled = 0
            if "privacy_rules" in tables:
                allow_rules_disabled = int(
                    db.execute(
                        "SELECT COUNT(*) FROM privacy_rules WHERE effect='allow' AND enabled=1"
                    ).fetchone()[0]
                )
                db.execute(
                    "UPDATE privacy_rules SET enabled=0, updated_at=? WHERE effect='allow' AND enabled=1",
                    (now,),
                )

            db.execute(
                "CREATE TABLE IF NOT EXISTS settings ("
                "key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL)"
            )
            db.execute(
                "INSERT OR REPLACE INTO settings(key,value,updated_at) VALUES('archive_id',?,?)",
                (_validate_archive_id(target_archive_id), now),
            )
            db.execute(
                "INSERT OR REPLACE INTO settings(key,value,updated_at) VALUES('web_sync_enabled','0',?)",
                (now,),
            )
            if preserve_kill_switch:
                db.execute(
                    "INSERT OR REPLACE INTO settings(key,value,updated_at) VALUES('kill_switch','1',?)",
                    (now,),
                )

            if "audit" in tables:
                db.execute(
                    "INSERT INTO audit(at,action,agent_id,record_id,outcome) VALUES(?,?,?,?,?)",
                    (now, "snapshot.restore", None, None, "ok"),
                )
            db.commit()
        except BaseException:
            db.rollback()
            raise

    return {
        "agents_revoked": agents_revoked,
        "scoped_tokens_revoked": scoped_tokens_revoked,
        "grants_cleared": grants_cleared,
        "note_grants_cleared": note_grants_cleared,
        "allow_rules_disabled": allow_rules_disabled,
        "web_sync_disabled": True,
        "kill_switch_preserved": preserve_kill_switch,
    }


def restore_snapshot(
    db_path: Path | str,
    snapshot_id: str,
    *,
    create_safety_snapshot: bool = True,
    expected_archive_id: str | None = None,
    max_keep: int = DEFAULT_MAX_KEEP,
) -> dict:
    """Safely restore a verified snapshot into `db_path` (exclusive offline operation).

    Enforces:
    - Non-blocking exclusive lock on `<db_path>.lock` (fails if any server/gateway is active)
    - Trusted manifest + SHA-256 + size + archive_id + SQLite integrity verification
    - Target protection during `pre-rollback` safety snapshot creation
    - Unconditional credential/token/grant neutralization in the staged database before replacement
    - Failure-safe atomic `os.replace()` leaving `db_path` and `safety_snapshot_id` intact on error
    """
    dbp = Path(db_path)
    if dbp.is_symlink():
        raise ValueError("database symbolic links are not supported")

    with DatabaseServiceLock(dbp, exclusive=True):
        ver = verify_snapshot(dbp, snapshot_id, expected_archive_id=expected_archive_id)
        if not ver["ok"]:
            raise ValueError(ver.get("error") or "snapshot verification failed")

        target_aid = ver["archive_id"]
        live_paused = _read_live_kill_switch(dbp)
        _probe_and_checkpoint_live_db(dbp)

        safety_id = None
        if create_safety_snapshot and dbp.is_file() and dbp.stat().st_size > 0:
            safety = create_snapshot(
                dbp,
                reason="pre-rollback",
                note=f"auto safety snapshot before restoring {snapshot_id}",
                max_keep=max_keep,
                archive_id=target_aid,
                protect_ids=(snapshot_id,),
            )
            safety_id = safety["id"]

        # Re-verify target snapshot after safety creation to guarantee it survived intact.
        reverify = verify_snapshot(dbp, snapshot_id, expected_archive_id=target_aid)
        if not reverify["ok"]:
            raise RuntimeError(reverify.get("error") or "restore target verification failed")

        snap_dir = _snapshot_dir(dbp, target_aid)
        _, entries, _ = _read_manifest_strict(snap_dir, target_aid)
        entry = next(e for e in entries if e["id"] == snapshot_id)
        snap_file = snap_dir / entry["filename"]

        dbp.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp_restore = dbp.parent / f".restore-{secrets.token_hex(6)}.sqlite3"
        fd = os.open(tmp_restore, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        try:
            src_uri = snap_file.resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(src_uri, uri=True, timeout=10)) as src:
                with closing(sqlite3.connect(tmp_restore, timeout=10)) as dst:
                    src.backup(dst)
                    dst.commit()
            if os.name != "nt":
                tmp_restore.chmod(0o600)
            neutralized = _neutralize_restored_credentials(
                tmp_restore,
                target_archive_id=target_aid,
                preserve_kill_switch=live_paused,
            )
            recheck = _inspect_sqlite(tmp_restore)
            if (
                not recheck["public_db_id_ok"]
                or not recheck["integrity_ok"]
                or recheck["archive_id"] != target_aid
            ):
                raise RuntimeError("restored database failed post-neutralization verification")
            os.replace(tmp_restore, dbp)
        except BaseException:
            try:
                tmp_restore.unlink(missing_ok=True)
            except OSError:
                pass
            raise

        # Clean up stale WAL/SHM sidecars ONLY after atomic os.replace succeeds (while still holding exclusive lock).
        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(dbp) + suffix)
            if sidecar.exists() and not sidecar.is_symlink():
                try:
                    sidecar.unlink()
                except OSError:
                    pass

        return {
            "ok": True,
            "restored_id": snapshot_id,
            "archive_id": target_aid,
            "safety_snapshot_id": safety_id,
            "schema_version": recheck["schema_version"],
            "sha256": reverify["sha256"],
            "counts": recheck["counts"],
            "neutralized": neutralized,
        }


def _default_db_path() -> Path:
    from .server import default_database

    return default_database()


def _configure_utf8_stdio() -> None:
    """Ensure CLI stdout/stderr emit UTF-8 even on Windows pipes when PYTHONUTF8 is unset."""
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except (OSError, ValueError, AttributeError):
                pass


def main(argv=None) -> int:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(
        description="RecallLeaf (续页) local SQLite snapshot & safe rollback utility."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="List available local snapshots for this archive.")
    p_list.add_argument("--data", type=Path, default=_default_db_path())

    p_create = sub.add_parser("create", help="Create a verified local SQLite snapshot.")
    p_create.add_argument("--data", type=Path, default=_default_db_path())
    p_create.add_argument("--reason", choices=sorted(SNAPSHOT_REASONS), default="manual")
    p_create.add_argument("--note", default="")

    p_verify = sub.add_parser("verify", help="Verify a snapshot's manifest, archive_id, SHA-256, and integrity.")
    p_verify.add_argument("snapshot_id")
    p_verify.add_argument("--data", type=Path, default=_default_db_path())
    p_verify.add_argument("--archive-id", default=None, help="Optional expected archive_id binding.")

    p_restore = sub.add_parser(
        "restore",
        help="Stop all RecallLeaf services first, then atomically restore a verified snapshot (revoking all old tokens/grants).",
    )
    p_restore.add_argument("snapshot_id")
    p_restore.add_argument("--data", type=Path, default=_default_db_path())
    p_restore.add_argument("--archive-id", default=None, help="Optional expected archive_id binding.")
    p_restore.add_argument(
        "--yes",
        action="store_true",
        help="Confirm offline replacement of the database (auto-saves pre-rollback snapshot and revokes restored tokens/grants).",
    )

    opts = parser.parse_args(argv)
    try:
        if opts.command == "list":
            print(json.dumps({"snapshots": list_snapshots(opts.data)}, ensure_ascii=False, indent=2))
            return 0
        if opts.command == "create":
            created = create_snapshot(opts.data, reason=opts.reason, note=opts.note)
            print(json.dumps(created, ensure_ascii=False, indent=2))
            return 0
        if opts.command == "verify":
            checked = verify_snapshot(opts.data, opts.snapshot_id, expected_archive_id=opts.archive_id)
            print(json.dumps(checked, ensure_ascii=False, indent=2))
            return 0 if checked["ok"] else 1
        if opts.command == "restore":
            if not opts.yes:
                print(
                    "请先停止正在运行的续页（RecallLeaf）本机服务与云端网关，再添加 --yes 确认执行回退。\n"
                    "注意：回退前会自动保存 pre-rollback 安全快照，且回退后所有旧 Agent 令牌与摘要/手记授权均会失效，需由机主重新签发与授权。\n"
                    "Stop all RecallLeaf services first, then re-run with --yes to restore.",
                    file=sys.stderr,
                )
                return 2
            restored = restore_snapshot(
                opts.data,
                opts.snapshot_id,
                expected_archive_id=opts.archive_id,
            )
            print(json.dumps(restored, ensure_ascii=False, indent=2))
            return 0
    except DatabaseInUseError as exc:
        print(
            "【无法恢复】当前还有正在运行的续页（RecallLeaf）服务占用了档案库。\n"
            "请先切回启动续页的终端窗口，输入 q 回车（或按 Ctrl+C）彻底关闭服务与云端网关，然后再重新执行本恢复命令。\n"
            f"Snapshot error: {exc}",
            file=sys.stderr,
        )
        return 1
    except (ValueError, KeyError, RuntimeError, OSError) as exc:
        msg = str(exc)
        if "manifest" in msg.lower():
            print("【提示】备份目录缺少可信清单或清单校验不通过，为保护数据安全已拒绝恢复。", file=sys.stderr)
        elif "archive_id" in msg.lower():
            print("【提示】该备份属于另一份独立档案库，已拒绝跨库覆盖。", file=sys.stderr)
        elif "sha-256" in msg.lower() or "size mismatch" in msg.lower():
            print("【提示】备份文件哈希或大小与清单不一致，文件可能已损坏，已拒绝恢复。", file=sys.stderr)
        elif "not found" in msg.lower():
            print("【提示】未找到指定的备份编号或文件，请先运行 list 核对备份编号与 --data 路径。", file=sys.stderr)
        print(f"Snapshot error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
