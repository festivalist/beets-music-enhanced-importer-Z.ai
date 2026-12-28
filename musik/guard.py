"""`musik guard`: refuse destructive work on paths the library still uses.

Incident 2026-12-03 (Story 7.7): batch cleanup scripts `rmtree`'d source
folders whose name equaled the canonical album artist — beets had written
the imported files to the SAME path, so the sweep destroyed library data.
Check actual references even in staging and trash. An inconclusive
check is a veto (Story 12.4).
"""

import os
import sqlite3
import stat
from contextlib import closing
from pathlib import Path

from confuse import ConfigError
from yaml import YAMLError

from . import paths


class GuardError(Exception):
    """The library could not be verified. Never interpret this as zero hits."""


def _norm(p: str) -> str:
    # Rows may point to missing files. Resolve their existing ancestors,
    # including links, before collapsing '..'.
    strict = getattr(os.path, "ALLOW_MISSING", False)
    return os.path.normcase(os.path.realpath(p, strict=strict))


def _is_under(child: str, parent: str) -> bool:
    return child == parent or child.startswith(os.path.join(parent, ""))


def _check_mount(directory: str, root: str) -> None:
    # /mnt/music can itself be a link into an OMV mount. A bare mount
    # directory left on the system disk after a failed mount is not enough.
    if directory.startswith(("/mnt/", "/media/", "/run/media/")):
        volume = Path(root)
        while volume != volume.parent:
            if os.path.ismount(volume):
                return
            volume = volume.parent
        raise GuardError(f"no mounted volume for {directory}")


def _verified_paths() -> tuple[str, str]:
    """Cross-check the project's explicit settings against beets' active config."""
    from .engine import library_paths

    cfg = paths._config_data()
    db, directory = library_paths()
    for key, effective in (("library", db), ("directory", directory)):
        value = cfg.get(key)
        if not isinstance(value, str) or not value.strip():
            raise GuardError(f"missing {key} in config.yaml")
        expected = os.path.join(os.path.dirname(paths.CONFIG_FILE), os.path.expanduser(value))
        if _norm(expected) != _norm(effective):
            raise GuardError(f"beets {key} differs from config.yaml")

    root = _norm(directory)
    if not stat.S_ISDIR(os.stat(root).st_mode):
        raise GuardError(f"not a library directory: {root}")
    _check_mount(directory, root)
    return db, root


def _scan(conn: sqlite3.Connection, root: str, target: str, limit: int,
          origins: set[str] | None = None) -> list[str]:
    """Read one SQLite snapshot. A beets schema alone could be a fresh/wrong DB."""
    conn.execute("SELECT id, album, albumartist FROM albums LIMIT 0")
    conn.execute("SELECT id, album_id, title, artist FROM items LIMIT 0")
    hits = []
    anchored = False
    for (raw,) in conn.execute("SELECT path FROM items"):
        if not raw or not isinstance(raw, (bytes, str)):
            raise GuardError("invalid beets item path")
        path = os.path.join(root, os.fsdecode(raw))
        real = _norm(path)
        # Also protect the link itself when the DB points through a link
        # inside the directory about to be removed.
        lexical = os.path.normcase(os.path.normpath(path))
        # A move may have succeeded before its caller removed the old row.
        # A replacement at that path is fine, a dangling DB reference isn't.
        missing_origin = False
        if origins and (real in origins or lexical in origins):
            try:
                missing_origin = not stat.S_ISREG(os.stat(path).st_mode)
            except FileNotFoundError:
                missing_origin = True
        if missing_origin or _is_under(real, target) or _is_under(lexical, target):
            hits.append(real)
            if len(hits) >= limit:
                return hits
        elif not anchored and _is_under(real, root):
            try:
                anchored = stat.S_ISREG(os.stat(real).st_mode)
            except FileNotFoundError:
                continue
    if not hits and not anchored:
        raise GuardError(f"no existing beets item confirms the library at {root}")
    return hits


def db_rows_under(target: str, limit: int = 10, *,
                  origins: set[str] | None = None) -> list[str]:
    """Return matching paths or raise GuardError. No zone exemptions.

    The normal beets Library constructor creates and migrates databases.
    SQLite mode=ro never creates the DB and, unlike immutable=1, sees WAL
    commits. Keep the read transaction short and close even on early veto.
    """
    try:
        db, root = _verified_paths()
        requested = target
        target = _norm(requested)
        db_stat, root_stat = os.stat(db), os.stat(root)
        if not stat.S_ISREG(db_stat.st_mode):
            raise GuardError(f"not a database file: {db}")
        for suffix in ("", "-wal", "-shm", "-journal"):
            if _is_under(_norm(db + suffix), target):
                raise GuardError(f"protected database path: {db + suffix}")
        with closing(sqlite3.connect(Path(db).as_uri() + "?mode=ro", uri=True)) as conn:
            version = conn.execute("PRAGMA data_version").fetchone()
            conn.execute("BEGIN")
            if origins:
                hits = _scan(conn, root, target, max(1, limit), {_norm(p) for p in origins})
            else:
                hits = _scan(conn, root, target, max(1, limit))
            conn.rollback()
            if conn.execute("PRAGMA data_version").fetchone() != version:
                raise GuardError("library changed during check")
        if (not os.path.samestat(db_stat, os.stat(db))
                or not os.path.samestat(root_stat, os.stat(root))
                or _norm(requested) != target):
            raise GuardError("database, library or target replaced during check")
        return hits
    except (OSError, sqlite3.Error, ValueError, ConfigError, YAMLError) as exc:
        raise GuardError(str(exc)) from exc


def check_path(path: str, limit: int = 10) -> tuple[int, list[str]]:
    """Return (exit code, sample hits or refusal reason). Only 0 clears a path."""
    try:
        target = _norm(path)
        root = _norm(paths.library_root())
        if _is_under(root, target):
            return 1, [root]
        hits = db_rows_under(path, limit=limit)
        return (1, hits) if hits else (0, [])
    except (GuardError, OSError, ValueError, YAMLError) as exc:
        return 1, [f"cannot verify library: {exc}"]


def cmd_guard(path: str, limit: int = 10) -> int:
    cap = max(1, limit)
    code, hits = check_path(path, limit=cap)
    if code == 0:
        print(f"guard: OK - no DB rows under {path}")
        return 0
    more = f" (showing first {cap})" if len(hits) >= cap else ""
    print(f"guard: VETO - cannot clear {path}{more}")
    for h in hits:
        print("  ", h)
    print("do not delete or move anything here")
    return 1
