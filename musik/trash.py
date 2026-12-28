"""Displaced-file flow: move losers to _trash/<reason>/ with a manifest.

Nothing is ever deleted outright — every displaced file keeps a row in
_trash/manifest.csv so it can be audited and restored.

Story 5.7 adds the one sanctioned way to empty the quarantine after all:
`musik trash --empty --snapshot <name>` (see `empty_trash`). It deletes
what the owner asked to be rid of, inside the trash only, and keeps the
audit trail: the manifest stays and gets a `purged` row per folder.
"""

import csv
import os
import shutil
import stat
import time
from pathlib import Path

from . import guard, paths, trash_journal as journal
from . import state as state_mod
from .trash_journal import HEADER as MANIFEST_HEADER, PURGED


def manifest_file() -> str:
    return str(journal.manifest())


def trash_files(files: list[str], reason: str, detail: str = "",
                base_dir: str | None = None, *, expected=None) -> list[str]:
    """Record each move before dispatch, then confirm it before the next."""
    if not files:
        return []
    if not reason or reason in (".", "..", PURGED) or Path(reason).name != reason:
        raise ValueError(f"invalid trash reason: {reason}")
    moved = []
    with journal.locked():
        if journal.recover_move():
            raise OSError("unfinished purge: resume musik trash --empty first")
        base = Path(base_dir or journal.root()).absolute()
        folder = base / reason / time.strftime("%Y%m%d-%H%M%S")
        for f in files:
            source = Path(f).absolute()
            if not journal.regular(source):
                continue
            for directory in (folder.parent, folder):
                if directory.is_symlink() or getattr(directory, "is_junction", lambda: False)():
                    raise OSError(f"redirected quarantine: {directory}")
            folder.mkdir(parents=True, exist_ok=True)
            journal.sync_dir(base)
            journal.sync_dir(folder.parent)
            target = folder / source.name
            index = 1
            while journal.regular(target):
                target = folder / f"{source.stem}-{index}{source.suffix}"
                index += 1
            checksum = journal.digest(source)
            if expected is not None and checksum != expected[f]["sha256"]:
                raise OSError(f"file content changed before quarantine: {source}")
            data = journal.prepare(reason, source, target, detail, sha256=checksum)
            if expected is not None:
                try:
                    if journal.file_version(source) != expected[f]["version"]:
                        raise OSError(f"file version changed before quarantine: {source}")
                except OSError:
                    journal.clear()  # no move was dispatched
                    raise
            shutil.move(str(source), str(target))
            journal.finish_move(data)
            moved.append(str(target))
    return moved


def archive_switch(data, path, checksum, reason="duplicate"):
    """On retry require a receipt from this switch, never just a missing file."""
    path = Path(path)
    detail = f"{data['kind']} #{data['item_id']} switch={data['id']}"
    with journal.locked():
        if journal.pending(journal.switch_path()) != data or journal.recover_move():
            raise OSError("unconfirmed replacement journal")
        if not journal.regular(path):
            with journal.manifest().open(encoding="utf-8-sig", newline="") as stream:
                for _, why, source, target, note in csv.reader(stream, strict=True):
                    if (why == reason and source == str(path)
                            and note.startswith(detail + " | op=")
                            and note.endswith(" sha256=" + checksum)
                            and journal.digest(target) == checksum):
                        return
            raise OSError(f"missing replacement receipt: {path}")
        if journal.digest(path) != checksum:
            raise ValueError(f"replacement source changed: {path}")
    moved = trash_files([str(path)], reason, detail)
    if len(moved) != 1 or journal.regular(path) or journal.digest(moved[0]) != checksum:
        raise OSError(f"replacement move not confirmed: {path}")


def prune_empty_dirs(files: list[str], stop_at: str) -> None:
    """Remove now-empty directories above the moved files, up to stop_at."""
    stop_at = state_mod.norm_key(stop_at)
    seen = set()
    for f in files:
        d = os.path.dirname(os.path.abspath(f))
        while d and os.path.normcase(d) != stop_at and d not in seen:
            seen.add(d)
            try:
                if os.listdir(d):
                    break
                os.rmdir(d)
            except OSError:
                break
            d = os.path.dirname(d)


# --------------------------------------------------------------------------
# story 5.7: emptying the quarantine — the one sanctioned bulk delete
# --------------------------------------------------------------------------

def trash_folders(trash: str) -> list[dict]:
    """One row per top-level FOLDER of the quarantine: name, files, bytes,
    newest file mtime. Files directly in the trash (the manifest, notes)
    and links are not folders and are never a purge target."""
    rows: list[dict] = []
    for name in sorted(os.listdir(trash)):
        path = os.path.join(trash, name)
        if os.path.islink(path) or not os.path.isdir(path):
            continue
        files = size = 0
        newest = 0.0
        for dirpath, _dirs, names in os.walk(path):
            for n in names:
                try:
                    st = os.lstat(os.path.join(dirpath, n))
                except OSError:
                    continue
                files += 1
                size += st.st_size
                newest = max(newest, st.st_mtime)
        rows.append({"name": name, "path": path, "files": files,
                     "bytes": size, "newest": newest})
    return rows


def _fmt(n: float, unit: float = 1e9) -> str:
    return f"{n / unit:.1f}"


def empty_trash(snapshot: str | None = None, dry_run: bool = False) -> int:
    """`musik trash --empty`: delete every top-level folder of the
    quarantine. This is the only place in musik that deletes library
    files for good, so it is fenced (AGENTS.md, Löschverbot + guard):

    - only under the ingest lock — no import may move a file into a
      folder that is being deleted;
    - only when the verified library has no references into the trash;
    - only with `--snapshot <name>`: a btrfs snapshot must exist before
      a mass intervention. musik cannot look into the root-only snapshot
      dir, so the name is recorded in the manifest, not verified;
    - only real folders directly in the trash; `manifest.csv` stays and
      receives one `purged` row per deleted folder.

    Returns 0 when done (or nothing to do), 1 when refused because of a
    veto or a failed delete, 2 when a precondition is missing.
    Afterwards run `musik doctor --quick` (batch integrity gate)."""
    from .guard import _is_under, _norm
    from .paths import cfg_dir_default_trash, ingest_lock, library_root, trash_path

    # Inspect the configured folder without creating it on an absent mount.
    disp = os.path.abspath(trash_path())
    try:
        trash = _norm(disp)
        root = _norm(library_root())
        homes = (_norm(cfg_dir_default_trash()), root)
    except (OSError, ValueError) as e:
        print(f"trash: refusing - cannot resolve library or trash ({e})")
        return 1
    # A quarantine is a folder INSIDE the library or next to it (the
    # default lives under <home>/Music). Anything else — a mistyped
    # path, a drive root, the home folder — is never emptied, whatever
    # the config says.
    if trash in homes or not any(_is_under(trash, h) for h in homes):
        print(f"trash: refusing - {trash} is not a folder inside the library "
              "or its default location (config `musik: trash_dir`)")
        return 1
    if not os.path.isdir(disp):
        print(f"trash: refusing - quarantine directory unavailable: {disp}")
        return 1
    rows = trash_folders(disp)
    files = sum(r["files"] for r in rows)
    size = sum(r["bytes"] for r in rows)
    kept = sorted(n for n in os.listdir(disp)
                  if os.path.isfile(os.path.join(disp, n))
                  or os.path.islink(os.path.join(disp, n)))
    print(f"trash: {len(rows)} folder(s), {files} file(s), {_fmt(size)} GB in {disp}")
    for r in rows:
        age = time.strftime("%Y-%m-%d", time.localtime(r["newest"])) if r["newest"] else "-"
        print(f"  {r['name']:<32} {r['files']:>6} file(s) {_fmt(r['bytes']):>8} GB  newest {age}")
    if kept:
        print(f"  kept (no folders): {', '.join(kept)}")
    if dry_run:
        return 0
    if not rows and not os.path.lexists(journal.pending_path()):
        print("trash: nothing to empty")
        return 0
    if not snapshot or not snapshot.strip():
        print("trash: refusing - no snapshot named. Take one first "
              "(sudo musik-fs-snapshot pre-import) and pass its name with "
              "--snapshot; it is written to the manifest.")
        return 2
    snapshot = snapshot.strip()
    try:
        with ingest_lock() as locked:
            if not locked:
                print("trash: refusing - ingest lock busy")
                return 2
            hits = guard.db_rows_under(disp, limit=5)
            if hits:
                raise guard.GuardError(f"beets still references quarantine: {hits}")
            with journal.locked():
                if (_norm(disp) != trash or _norm(library_root()) != root
                        or journal.root() != Path(disp) or trash_folders(disp) != rows):
                    raise guard.GuardError("quarantine or library changed")
                purged = _purge(Path(disp), snapshot)
    except (guard.GuardError, OSError, ValueError, csv.Error, KeyError, TypeError) as exc:
        print(f"trash: VETO - {exc}")
        return 1
    print(f"trash: purged {len(purged)} folder(s), {sum(r['files'] for r in purged)} "
          f"file(s), {_fmt(sum(r['bytes'] for r in purged))} GB "
          f"(snapshot {snapshot}) — now run `musik doctor --quick`")
    return 0


def _receipts(base):
    """Read legacy five-column CSV as well as digest-bearing confirmations."""
    by_folder = {}
    if not journal.regular(journal.manifest()):
        raise ValueError("no quarantine manifest")
    with journal.manifest().open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        if next(rows, None) != MANIFEST_HEADER:
            raise ValueError("invalid quarantine manifest")
        for timestamp, reason, source, destination, detail in rows:
            path = Path(destination)
            if reason == PURGED:
                by_folder.pop(path, None)
                continue
            folder = base / reason
            if (not timestamp or not reason or not Path(source).is_absolute()
                    or folder.parent != base or not path.is_relative_to(folder)
                    or ".." in path.parts):
                continue  # other trash_base or unusable receipt
            records = by_folder.setdefault(folder, {})
            if path in records:
                records[path] = None  # ambiguous legacy destination
            else:
                checksum = detail.rpartition(" sha256=")[2] if " | op=" in detail else None
                records[path] = (source, checksum)
    return by_folder


def _inventory(folder):
    """Do not follow links, junctions or mounts, or swallow walk errors."""
    info = folder.lstat()
    if (not stat.S_ISDIR(info.st_mode) or os.path.ismount(folder)
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError(f"unsafe quarantine directory: {folder}")
    for path in folder.iterdir():
        if stat.S_ISDIR(path.lstat().st_mode):
            yield from _inventory(path)
        else:
            yield path, journal.digest(path)


def _remove_recorded(folder, files):
    # No recursive bulk delete: an unplanned arrival must survive.
    expected = os.path.join(guard._norm(folder.parent), os.path.normcase(folder.name))
    if guard._norm(folder) != expected:
        raise ValueError(f"redirected folder: {folder}")
    for path, checksum in files.items():
        if guard._norm(path) != os.path.join(expected, os.path.normcase(path.relative_to(folder))):
            raise ValueError(f"redirected path: {path}")
        if journal.digest(path) != checksum:
            raise ValueError(f"changed quarantine file: {path}")
        path.unlink()
    for current, _, _ in os.walk(folder, topdown=False):
        os.rmdir(current)
    journal.sync_dir(folder.parent)


def _purge(base, snapshot):
    if journal.pending(journal.switch_path()):
        raise ValueError("resume the interrupted replacement before emptying trash")
    active = journal.recover_move()
    if active:
        folder = Path(active["target"])
        if folder.parent != base or active["snapshot"] != snapshot:
            raise ValueError("resume the interrupted purge with its original snapshot")
        try:
            folder.lstat()
        except FileNotFoundError:
            # Even the final folder may have gone before the CSV write.
            journal.confirm(active)
            active = None
    rows = trash_folders(str(base))
    if active and not rows:
        raise ValueError("interrupted folder unavailable")
    if not rows:
        return []
    ledger = _receipts(base)
    plans = []
    origins = set()
    for row in rows:
        folder = Path(row["path"])
        files = dict(_inventory(folder))
        receipts = ledger.get(folder, {})
        for path, checksum in files.items():
            entry = receipts.get(path)
            if not entry or entry[1] not in (None, checksum):
                raise ValueError(f"missing, ambiguous or changed receipt: {path}")
            origins.add(entry[0])
        if active and folder == Path(active["target"]):
            if any(active["files"].get(str(p)) != h for p, h in files.items()):
                raise ValueError(f"changed interrupted purge: {folder}")
            plans.insert(0, (folder, files, row, active))
        else:
            plans.append((folder, files, row, None))
    if active and plans[0][-1] is None:
        raise ValueError("interrupted folder unavailable")
    hits = guard.db_rows_under(str(base), limit=5, origins=origins)
    if hits:
        raise guard.GuardError(f"beets still references quarantine or missing originals: {hits}")
    for index, (folder, files, row, data) in enumerate(plans):
        if index and guard.db_rows_under(str(base), limit=1, origins=origins):
            raise guard.GuardError("beets references changed during purge")
        if data is None:
            detail = f"{row['files']} files, {row['bytes']} bytes, snapshot {snapshot}"
            data = journal.prepare(PURGED, "", folder, detail, snapshot=snapshot,
                                   files={str(p): h for p, h in files.items()})
        _remove_recorded(folder, files)
        journal.confirm(data)
    return rows
