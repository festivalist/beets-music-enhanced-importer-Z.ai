r"""Verified snapshots of the beets DB and selected metadata (`musik snapshot`).

One ZIP per run: beets DB (consistent copy via sqlite3 backup API),
config.yaml, run state and the local source tokens. Kept in the backup
dir (default: <library>\_backups, configurable via `musik: backup_dir:`),
oldest beyond `musik: backup_keep:` are deleted.
"""

from contextlib import closing
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import tempfile
import time
import uuid
import zipfile
import zlib

import yaml

from . import state as state_mod
from .paths import (
    CONFIG_FILE, DISCOGS_TOKEN_FILE, PROJECT_DIR, library_root, musik_config, sync_dir,
)

SNAPSHOT_RE = re.compile(r"musik-snapshot-\d{8}-\d{6}(?:-\d+-[0-9a-f]{32})?\.zip")
DB_NAME = "beets-library.db"
REQUIRED = {DB_NAME, "config.yaml"}
OPTIONAL = {"discogs_token.json", "beatport_token.json", "state.json"}
SNAPSHOT_ERRORS = (OSError, ValueError, sqlite3.Error, zipfile.BadZipFile,
                   zipfile.LargeZipFile, yaml.YAMLError, zlib.error, RuntimeError, EOFError)


def _beets_paths() -> tuple[str, str]:
    """(library db path, music directory) from config.yaml."""
    with open(CONFIG_FILE, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError("invalid config.yaml")
    db = data.get("library") or os.path.join(PROJECT_DIR, "library.db")
    directory = data.get("directory") or os.path.join(os.path.expanduser("~"), "Music")
    return db, directory


def backup_path() -> str:
    """Where tool backups go — looked up, never created here
    (`backup_dir()` creates it)."""
    return musik_config().get("backup_dir") or os.path.join(library_root(), "_backups")


def backup_dir() -> str:
    d = backup_path()
    os.makedirs(d, exist_ok=True)
    return d


def keep_count() -> int:
    return int(musik_config().get("backup_keep") or 10)


def _verify(archive, restored, expected=None):
    """Read each member through its CRC and open a standalone restored DB."""
    with zipfile.ZipFile(archive) as z:
        names = set(z.namelist())
        if (len(names) != len(z.infolist()) or not REQUIRED <= names
                or names - REQUIRED - OPTIONAL
                or (expected is not None and names != expected)):
            raise ValueError("unexpected, duplicate or missing snapshot members")
        if not isinstance(yaml.safe_load(z.read("config.yaml")), dict):
            raise ValueError("invalid config.yaml")
        for name in names & OPTIONAL:
            data = z.read(name)
            if name == "state.json" and not isinstance(json.loads(data), dict):
                raise ValueError("invalid state.json")
        with z.open(DB_NAME) as source, restored.open("wb") as target:
            shutil.copyfileobj(source, target)
    # Read-only SQLite connections can skip CHECK constraints during
    # integrity_check. This private restored copy is safe to open normally.
    with closing(sqlite3.connect(restored)) as db:
        db.execute("SELECT 1 FROM items LIMIT 1").fetchone()
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("restored database failed integrity_check")


def _candidates(d):
    return sorted((p for p in Path(d).iterdir()
                   if SNAPSHOT_RE.fullmatch(p.name) and not p.is_symlink() and p.is_file()),
                  key=lambda p: p.stem)


def _verified_names(candidates, *, scratch=None):
    valid = []
    with tempfile.TemporaryDirectory(dir=scratch, prefix=".musik-restore-") as tmp:
        for path in candidates:
            try:
                _verify(path, Path(tmp).absolute() / DB_NAME)
            except SNAPSHOT_ERRORS as exc:
                print(f"snapshot skipped, left untouched: {path.name} ({type(exc).__name__})",
                      file=sys.stderr)
            else:
                valid.append(path.name)
    return valid


def _list_snapshots(d: str) -> list[str]:
    return _verified_names(_candidates(d))


def _publish(d, db_path):
    """Stage on the destination volume. Only a verified ZIP gets a public name."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest = Path(d) / f"musik-snapshot-{stamp}-{time.time_ns()}-{uuid.uuid4().hex}.zip"
    with tempfile.TemporaryDirectory(dir=d, prefix=".snapshot-") as tmp:
        folder = Path(tmp).absolute()
        copy = folder / DB_NAME
        uri = Path(db_path).absolute().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as src, closing(sqlite3.connect(copy)) as dst:
            src.backup(dst)
        staged = folder / "archive.tmp"
        expected = REQUIRED.copy()
        with zipfile.ZipFile(staged, "x", zipfile.ZIP_DEFLATED) as z:
            if os.name != "nt":
                staged.chmod(0o600)  # configuration and tokens are private
            z.write(copy, DB_NAME)
            z.write(CONFIG_FILE, "config.yaml")
            for path in (Path(DISCOGS_TOKEN_FILE), Path(PROJECT_DIR) / "beatport_token.json",
                         Path(state_mod.state_file())):
                try:
                    path.stat()
                except FileNotFoundError:
                    continue
                expected.add(path.name)
                z.write(path, path.name)
        with staged.open("rb+") as stream:
            os.fsync(stream.fileno())
        _verify(staged, copy, expected)
        if os.path.lexists(dest):
            raise FileExistsError(dest)
        os.replace(staged, dest)
        sync_dir(d)
    return dest


def cmd_snapshot(list_only: bool = False, keep: int | None = None) -> int:
    try:
        return _snapshot(list_only, keep)
    except SNAPSHOT_ERRORS as exc:
        # A YAML parser message can contain credentials.
        reason = exc.strerror if isinstance(exc, OSError) else None
        print(f"snapshot failed: {reason or type(exc).__name__}", file=sys.stderr)
        return 1


def _snapshot(list_only, keep):
    d = backup_dir()
    if list_only:
        snaps = _list_snapshots(d)
        if not snaps:
            print("no snapshots yet in", d)
            return 0
        print(f"{len(snaps)} snapshot(s) in {d}:")
        for f in snaps:
            size = os.path.getsize(os.path.join(d, f))
            print(f"  {f}  {size / (1024 * 1024):.1f} MB")
        return 0

    db_path, _ = _beets_paths()
    if not os.path.isfile(db_path):
        print("beets library DB not found:", db_path)
        return 1

    keep_n = keep if keep is not None else keep_count()
    dest = _publish(d, db_path)
    size = os.path.getsize(dest)
    print(f"snapshot written: {dest} ({size / (1024 * 1024):.1f} MB)")

    # No extra restores until rotation is possible. Reuse space on the
    # backup volume, not the Pi's system disk. Never rotate newer runs.
    older = [p for p in _candidates(d) if p.stem < dest.stem]
    if keep_n <= 0 or len(older) < keep_n:
        return 0
    valid = _verified_names(older, scratch=d)
    for old in valid[:max(0, len(valid) + 1 - keep_n)]:
        os.remove(os.path.join(d, old))
        print("rotated away:", old)
    return 0
