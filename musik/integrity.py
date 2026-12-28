"""Shared file gate for doctor and report --verify (Story 12.6)."""

import os
import sqlite3
import stat
from contextlib import contextmanager
from dataclasses import dataclass, field

from confuse import ConfigError
from yaml import YAMLError

from . import engine, guard, paths
from .scan import openable

CHECK_ERRORS = (guard.GuardError, OSError, ValueError, sqlite3.Error, ConfigError, YAMLError)


def _identity():
    db, root = guard._verified_paths()
    info = os.stat(db)
    if not stat.S_ISREG(info.st_mode):
        raise guard.GuardError(f"invalid library DB: {db}")
    directory = os.stat(root)
    return (guard._norm(db), root, info.st_dev, info.st_ino,
            directory.st_dev, directory.st_ino)


def open_checked():
    # Library() would silently create a missing database.
    engine.setup_beets()
    identity = _identity()
    lib = engine.open_library()
    if (guard._norm(os.fsdecode(lib.path)), guard._norm(os.fsdecode(lib.directory))) != identity[:2]:
        raise guard.GuardError("wrong DB or library directory")
    return lib, identity


def item_path(lib, item):
    if not item.path:
        raise guard.GuardError(f"empty path for #{item.id}")
    return os.path.join(os.fsdecode(lib.directory), os.fsdecode(item.path))


def _missing(path, root):
    try:
        info = os.stat(openable(path))
    except FileNotFoundError:
        # ENOENT can also mean a dangling link. Check the first surviving
        # component, even on Python versions without realpath(ALLOW_MISSING).
        current = path
        while True:
            try:
                os.lstat(openable(current))
            except FileNotFoundError:
                parent = os.path.dirname(current)
                if parent == current:
                    raise
                current = parent
                continue
            resolved = os.path.normcase(os.path.realpath(current, strict=True))
            if (current == path or not guard._is_under(resolved, root)
                    or not stat.S_ISDIR(os.stat(openable(current)).st_mode)):
                raise guard.GuardError(f"ambiguous missing path: {path}")
            return True
    if not stat.S_ISREG(info.st_mode):
        raise guard.GuardError(f"not a regular file: {path}")
    return False


@dataclass
class Findings:
    missing: dict[int, str] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    present: set[str] = field(default_factory=set)
    removed: int = 0


def inspect_items(lib, identity, items):
    result = Findings()
    anchored = False
    for item in items:
        try:
            path = item_path(lib, item)
            if _missing(path, identity[1]):
                result.missing[item.id] = path
            else:
                result.present.add(os.path.normcase(os.path.abspath(path)))
                if not anchored:
                    anchored = guard._is_under(guard._norm(path), identity[1])
        except CHECK_ERRORS as exc:
            result.errors.append(f"#{item.id}: {exc}")
    count = len(result.missing)
    if count and not anchored:
        result.errors.append("no existing item confirms the library root")
    if count and (count >= 10 or
                  (count >= 2 and count * 10 >= len(items))):
        result.errors.append(f"too many missing files ({count}/{len(items)})")
    if _identity() != identity:
        raise guard.GuardError("library changed during scan")
    return result


def _remove(lib, identity, result):
    # beets commits even on exceptional transaction exit. Explicitly
    # reserve the SQLite writer and roll back the entire set on failure.
    with lib.transaction() as tx:
        tx.query("BEGIN IMMEDIATE")
        try:
            fresh = inspect_items(lib, identity, list(lib.items()))
            if fresh.errors or fresh.missing != result.missing:
                raise guard.GuardError("; ".join(fresh.errors) or "missing paths changed")
            for iid, path in result.missing.items():
                item = lib.get_item(iid)
                if (item is None or item_path(lib, item) != path
                        or not _missing(path, identity[1])):
                    raise guard.GuardError(f"row or file changed: #{iid}")
                item.remove(delete=False)
            if _identity() != identity:
                raise guard.GuardError("library changed during repair")
        except BaseException:
            tx.query("ROLLBACK")
            raise
    result.removed = len(result.missing)


@contextmanager
def repair(lib, identity, result):
    """Keep the shared lock through doctor's remaining backfills."""
    if result.errors:
        yield False
        return
    with paths.ingest_lock() as locked:
        try:
            if not locked:
                raise guard.GuardError("ingest.lock busy")
            if _identity() != identity:
                raise guard.GuardError("library changed before repair")
            if result.missing:
                _remove(lib, identity, result)
        except CHECK_ERRORS as exc:
            result.errors.append(str(exc))
        yield not result.errors
