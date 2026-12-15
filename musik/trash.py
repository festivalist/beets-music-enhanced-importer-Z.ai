"""Displaced-file flow: move losers to _trash/<reason>/ with a manifest.

Nothing is ever deleted outright — every displaced file keeps a row in
_trash/manifest.csv so it can be audited and restored.

Story 5.7 adds the one sanctioned way to empty the quarantine after all:
`musik trash --empty --snapshot <name>` (see `empty_trash`). It deletes
what the owner asked to be rid of, inside the trash only, and keeps the
audit trail: the manifest stays and gets a `purged` row per folder.
"""

import contextlib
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
                base_dir: str | None = None) -> list[str]:
    """Move files into <trash>/<reason>/<stamp>-<n>/ and append the manifest."""
    if not files:
        return []
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest_root = os.path.join(base_dir or paths.trash_dir(), reason, stamp)
    os.makedirs(dest_root, exist_ok=True)

    moved = []
    used = set()
    for f in files:
        if not os.path.isfile(f):
            continue
        base = os.path.basename(f)
        target = os.path.join(dest_root, base)
        i = 1
        while target.lower() in used or os.path.exists(target):
            stem, ext = os.path.splitext(base)
            target = os.path.join(dest_root, f"{stem}-{i}{ext}")
            i += 1
        shutil.move(f, target)
        used.add(target.lower())
        moved.append((f, target))

    if moved:
        _manifest_append([[reason, orig, dest, detail] for orig, dest in moved])

    return [dest for _orig, dest in moved]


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
