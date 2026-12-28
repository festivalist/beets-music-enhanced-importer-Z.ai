# -*- coding: utf-8 -*-
"""Smoke test for Story 5.7: emptying the quarantine is fenced.

`musik trash --empty` is the only place in musik that deletes library
files for good. It must refuse — without a snapshot name, while an
import holds the ingest lock, when a beets item still points into the
trash, for a "quarantine" that is not a folder inside the library — and
it must keep manifest.csv (plus one `purged` row per folder) and every
file that lies directly in the trash.

Run:  python manual_tests/smoke_trash_empty.py
No library, no network: the config is a variable, the DB check and the
lock are fakes.
"""

import contextlib
import csv
import io
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

tmp = tempfile.mkdtemp(prefix="smoke-trash-")
LIB = os.path.join(tmp, "Music")
TRASH = os.path.join(LIB, "_trash")
from musik import cli as C  # noqa: E402
from musik import guard as G  # noqa: E402
from musik import paths as paths_mod  # noqa: E402
from musik import trash as T  # noqa: E402

CFG = {"directory": LIB,
       "musik": {"state_dir": os.path.join(tmp, "state"),
                 "reports_dir": os.path.join(tmp, "reports"),
                 "trash_dir": TRASH}}
paths_mod._config_data = lambda: CFG

DB = {"hits": [], "asked": 0}       # fake beets rows under the trash
LOCK = {"locked": True, "taken": 0}


def fake_rows(target, limit=10, *, origins=None):
    DB["asked"] += 1
    return list(DB["hits"])


@contextlib.contextmanager
def fake_lock(wait=0.0):
    LOCK["taken"] += 1
    yield LOCK["locked"]


G.db_rows_under = fake_rows
paths_mod.ingest_lock = fake_lock


def build():
    shutil.rmtree(TRASH, ignore_errors=True)
    os.makedirs(os.path.join(TRASH, "duplicate", "20261201-000000"))
    os.makedirs(os.path.join(TRASH, "va-redundant", "20261210-101500"))
    os.makedirs(os.path.join(TRASH, "stray", "20261215-204931"))
    open(os.path.join(TRASH, "duplicate", "20261201-000000", "a.mp3"), "wb").write(b"x" * 10)
    open(os.path.join(TRASH, "duplicate", "20261201-000000", "b.mp3"), "wb").write(b"y" * 5)
    open(os.path.join(TRASH, "va-redundant", "20261210-101500", "c.flac"), "wb").write(b"z" * 7)
    open(os.path.join(TRASH, "stray", "20261215-204931", "s.m4a"), "wb").write(b"s" * 3)
    open(os.path.join(TRASH, "notes.txt"), "w").write("keep me\n")
    with open(os.path.join(TRASH, "manifest.csv"), "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(T.MANIFEST_HEADER)
        # Legacy manifest without operation IDs, one receipt per file.
        for folder, stamp, name in [
                ("duplicate", "20261201-000000", "a.mp3"),
                ("duplicate", "20261201-000000", "b.mp3"),
                ("stray", "20261215-204931", "s.m4a"),
                ("va-redundant", "20261210-101500", "c.flac")]:
            w.writerow(["2026-12-01 00:00:00", folder, os.path.join(LIB, name),
                        os.path.join(TRASH, folder, stamp, name), "test"])


def run(snapshot=None, dry_run=False):
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        rc = T.empty_trash(snapshot=snapshot, dry_run=dry_run)
    return rc, said.getvalue()


def manifest():
    with open(T.manifest_file(), encoding="utf-8-sig") as fh:
        return list(csv.reader(fh))


def alive():
    return sorted(os.path.relpath(os.path.join(d, f), TRASH)
                  for d, _ds, fs in os.walk(TRASH) for f in fs)


build()
BEFORE = alive()
assert len(BEFORE) == 6, BEFORE            # 4 in folders + manifest + notes

# 1) status (and --dry-run): lists folders and the kept files, deletes
#    nothing, takes no lock, asks no DB
DB.update(hits=[], asked=0)
LOCK.update(locked=True, taken=0)
rc, out = run(dry_run=True)
assert rc == 0 and "3 folder(s), 4 file(s)" in out and "duplicate" in out and "stray" in out, out
assert "kept (no folders): manifest.csv, notes.txt" in out, out
assert alive() == BEFORE and LOCK["taken"] == 0 and DB["asked"] == 0
print("1) status / dry run lists and touches nothing OK")

# 2) --empty without a snapshot name -> refuse (exit 2), nothing happens
rc, out = run(snapshot=None)
assert rc == 2 and "no snapshot named" in out, (rc, out)
assert alive() == BEFORE and LOCK["taken"] == 0
rc, out = run(snapshot="   ")
assert rc == 2 and alive() == BEFORE
print("2) no snapshot -> refuse OK")

# 3) an import holds the ingest lock -> refuse (exit 2), no DB read
LOCK.update(locked=False, taken=0)
DB["asked"] = 0
rc, out = run(snapshot="Musik-pre-import-20261215-210000")
assert rc == 2 and "ingest lock" in out and LOCK["taken"] == 1, (rc, out)
assert DB["asked"] == 0 and alive() == BEFORE
print("3) ingest lock busy -> refuse OK")

# 4) a beets item still points into the trash -> VETO (exit 1)
LOCK.update(locked=True)
DB["hits"] = [os.path.join(TRASH, "duplicate", "20261201-000000", "a.mp3")]
rc, out = run(snapshot="Musik-pre-import-20261215-210000")
assert rc == 1 and "VETO" in out and "a.mp3" in out, (rc, out)
assert alive() == BEFORE
DB["hits"] = []
print("4) DB rows under the trash -> VETO OK")

# 5) all clear: folders go, manifest + loose files stay, one `purged`
#    row per folder carrying the snapshot name
rows = run(snapshot="Musik-pre-import-20261215-210000")
rc, out = rows
assert rc == 0 and "purged 3 folder(s), 4 file(s)" in out and "doctor --quick" in out, out
assert alive() == [".trash.lock", "manifest.csv", "notes.txt"], alive()
m = manifest()
assert m[0] == T.MANIFEST_HEADER and m[1][1] == "duplicate", m[:2]
purged = [r for r in m if r[1] == T.PURGED]
assert [r[3] for r in purged] == [os.path.join(TRASH, "duplicate"),
                                  os.path.join(TRASH, "stray"),
                                  os.path.join(TRASH, "va-redundant")], purged
assert purged[0][4].startswith("2 files, 15 bytes, snapshot Musik-pre-import-20261215-210000 | op="), purged[0]
assert all(r[2] == "" for r in purged)
print("5) empty: folders deleted, manifest kept + purged rows OK")

# 6) nothing left: says so, exit 0, no lock, manifest unchanged
LOCK.update(taken=0)
rc, out = run(snapshot="again")
assert rc == 0 and "nothing to empty" in out and LOCK["taken"] == 0, (rc, out)
assert manifest() == m
print("6) already empty -> nothing to do OK")

# 7) a "quarantine" that is not a folder inside the library (or its
#    default place) is never emptied — mistyped config, drive root, the
#    library root itself
build()
shutil.copytree(TRASH, os.path.join(tmp, "elsewhere", "trash"))
CFG["musik"]["trash_dir"] = os.path.join(tmp, "elsewhere", "trash")
rc, out = run(snapshot="x")
assert rc == 1 and "refusing" in out and os.path.isdir(os.path.join(tmp, "elsewhere", "trash", "duplicate")), (rc, out)
CFG["musik"]["trash_dir"] = LIB
rc, out = run(snapshot="x")
assert rc == 1 and "refusing" in out and alive() == BEFORE, (rc, out)
CFG["musik"]["trash_dir"] = TRASH
print("7) quarantine outside the library / the root itself -> refuse OK")

# 8) CLI wiring: `musik trash` lists, --empty acts, the command counts as
#    mutating for the Plex hook (a fresh checkout has no config.yaml — the
#    CLI's setup gate wants one, so this call borrows it)
from _smoke_support import lent_config_yaml   # noqa: E402

assert "trash" in C._MUTATING
CALLS = []
real = T.empty_trash
T.empty_trash = lambda snapshot=None, dry_run=False: (CALLS.append((snapshot, dry_run)), 0)[1]
try:
    with lent_config_yaml(LIB):
        assert C.main(["trash"]) == 0 and CALLS[-1] == (None, True), CALLS
        assert C.main(["trash", "--empty", "--snapshot", "snap-1"]) == 0
        assert CALLS[-1] == ("snap-1", False), CALLS
        assert C.main(["trash", "--empty", "--dry-run", "--snapshot", "snap-2"]) == 0
        assert CALLS[-1] == ("snap-2", True), CALLS
finally:
    T.empty_trash = real
print("8) CLI: trash lists, --empty acts, hook-relevant OK")

shutil.rmtree(tmp, ignore_errors=True)
print("ALL TRASH EMPTY SMOKE TESTS PASSED")
