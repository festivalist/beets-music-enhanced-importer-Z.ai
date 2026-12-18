"""Displaced-file flow: move losers to _trash/<reason>/ with a manifest.

Nothing is ever deleted outright — every displaced file keeps a row in
_trash/manifest.csv so it can be audited and restored.

Story 5.7 adds the one sanctioned way to empty the quarantine after all:
`musik trash --empty --snapshot <name>` (see `empty_trash`). It deletes
what the owner asked to be rid of, inside the trash only, and keeps the
audit trail: the manifest stays and gets a `purged` row per folder.
"""

from pathlib import Path
from . import trash_journal as journal
import csv
import os
import shutil
import time

from . import paths
from . import state as state_mod

MANIFEST_HEADER = [
    "timestamp", "reason", "original_path", "trash_path", "detail",
]
PURGED = "purged"


def manifest_file() -> str:
    return os.path.join(paths.trash_dir(), "manifest.csv")


def _manifest_append(rows: list[list[str]]) -> None:
    mf = manifest_file()
    new = not os.path.isfile(mf)
    with open(mf, "a", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(MANIFEST_HEADER)
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        for row in rows:
            w.writerow([ts, *row])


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
    - only when no beets item points into the trash (`musik guard`
      skips the DB check for safe zones, this one does not);
    - only with `--snapshot <name>`: a btrfs snapshot must exist before
      a mass intervention. musik cannot look into the root-only snapshot
      dir, so the name is recorded in the manifest, not verified;
    - only real folders directly in the trash; `manifest.csv` stays and
      receives one `purged` row per deleted folder.

    Returns 0 when done (or nothing to do), 1 when refused because of a
    veto or a failed delete, 2 when a precondition is missing.
    Afterwards run `musik doctor --quick` (batch integrity gate)."""
    from .guard import _is_under, _norm, db_rows_under
    from .paths import cfg_dir_default_trash, ingest_lock, library_root, trash_dir

    trash = _norm(trash_dir())
    root = _norm(library_root())
    # A quarantine is a folder INSIDE the library or next to it (the
    # default lives under <home>/Music). Anything else — a mistyped
    # path, a drive root, the home folder — is never emptied, whatever
    # the config says.
    homes = (_norm(cfg_dir_default_trash()), root)
    if trash in homes or not any(_is_under(trash, h) for h in homes):
        print(f"trash: refusing - {trash} is not a folder inside the library "
              "or its default location (config `musik: trash_dir`)")
        return 1
    # the path as configured (what the rest of the manifest records) —
    # the normalized one is for comparisons only
    disp = os.path.abspath(trash_dir())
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
    if not rows:
        print("trash: nothing to empty")
        return 0
    if not snapshot or not snapshot.strip():
        print("trash: refusing - no snapshot named. Take one first "
              "(sudo musik-fs-snapshot pre-import) and pass its name with "
              "--snapshot; it is written to the manifest.")
        return 2
    snapshot = snapshot.strip()
    purged: list[dict] = []
    failed = 0
    try:
        with ingest_lock() as locked:
            if not locked:
                print("trash: refusing - an ingest or bot action holds the ingest lock; try again later")
                return 2
            hits = db_rows_under(trash, limit=5)
            if hits:
                print(f"trash: VETO - {len(hits)} beets item(s) live under {trash}, e.g.")
                for h in hits:
                    print("  ", h)
                print("delete nothing here - restore or fix the DB rows first (musik doctor)")
                return 1
            for r in rows:
                # trash_folders() listed real folders only — a link out of
                # the trash is not among them, so rmtree never leaves it
                try:
                    shutil.rmtree(r["path"])
                except OSError as e:
                    print(f"  failed: {r['name']} ({e})")
                    failed += 1
                    continue
                # at once, not after the loop: a crash half-way must not
                # leave deleted folders without their manifest row
                _manifest_append([[PURGED, "", r["path"],
                                   f"{r['files']} files, {r['bytes']} bytes, snapshot {snapshot}"]])
                purged.append(r)
    except OSError as e:
        print(f"trash: refusing - cannot take the ingest lock ({e})")
        return 2
    print(f"trash: purged {len(purged)} folder(s), {sum(r['files'] for r in purged)} "
          f"file(s), {_fmt(sum(r['bytes'] for r in purged))} GB "
          f"(snapshot {snapshot}) — now run `musik doctor --quick`")
    return 1 if failed else 0
