# -*- coding: utf-8 -*-
"""Smoke test for the DB path guard (`musik guard`, Stories 12.1 + 12.4).

Run:  python manual_tests/smoke_guard.py
Pure logic: a tiny real beets Library is built in a temp dir — no
network, no Pi.

Covers: DB rows under the target path block it (exit 1, sample hits
listed), ancestor dir + library root + parent of library root veto,
relative DB paths resolved against library_root, custom --limit > 10
honored, unrelated folder inside library passes (exit 0), outside-
library passes, referenced staging files veto, case-insensitive matching
on Windows, real CLI dispatch, and fail-closed read-only DB access.
"""

import os
import shutil
import sqlite3
import sys
import tempfile
from contextlib import closing
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

tmp = tempfile.mkdtemp()
libdir = os.path.join(tmp, "musik")
incoming = os.path.join(libdir, "_incoming", "windows")
trash = os.path.join(libdir, "_trash")
artist = os.path.join(libdir, "Test Artist", "Album")
bulk = os.path.join(libdir, "Bulk Artist", "Big Album")
for d in (incoming, trash, artist, bulk):
    os.makedirs(d)

from musik import paths   # noqa: E402

os.environ["BEETSDIR"] = tmp
db = os.path.join(tmp, "lib #1.db")
cfg = {"directory": libdir, "library": db,
       "musik": {"incoming_dir": os.path.join(libdir, "_incoming"),
                 "trash_dir": trash, "state_dir": os.path.join(tmp, "state")}}
paths._config_data = lambda: cfg

from musik import guard, trash as quarantine   # noqa: E402
from musik.engine import open_library   # noqa: E402
from beets.library import Item   # noqa: E402
from beets import config as beets_config   # noqa: E402

beets_config["library"] = db
beets_config["directory"] = libdir
with open(os.path.join(artist, "01.mp3"), "wb") as track:
    track.write(b"library fixture")


def assert_unverified(target):
    """Direct callers must be able to distinguish failure from an empty list."""
    try:
        guard.db_rows_under(target)
    except guard.GuardError:
        pass
    else:
        raise AssertionError("unverified DB accepted")
    code, reasons = guard.check_path(target)
    assert code == 1 and "cannot verify" in reasons[0], (code, reasons)


lib = open_library()
try:
    lib.add(Item(title="T1", artist="A", album="Album",
                 path=os.path.join(artist, "01.mp3").encode("utf-8")))
    lib.add(Item(title="T2", artist="A", album="Album",
                 path=os.path.join(artist, "02.mp3").encode("utf-8")))
    lib.add(Item(title="Rel", artist="R", album="RelAlb",
                 path=os.path.join("RelArtist", "RelAlb", "01.mp3").encode("utf-8")))
    for i in range(1, 13):
        lib.add(Item(title=f"B{i}", artist="B", album="Big Album",
                     path=os.path.join(bulk, f"{i:02d}.mp3").encode("utf-8")))
    lib._connection().commit()
    lib._close()

    # 1) rows under the path -> exit 1, sample hits shown
    code, hits = guard.check_path(artist)
    assert code == 1 and len(hits) == 2, (code, hits)
    print("1) DB rows under path block (exit 1, 2 hits) OK")

    # 2) unrelated folder inside the library -> exit 0
    code, hits = guard.check_path(os.path.join(libdir, "Other Artist"))
    assert code == 0 and not hits, (code, hits)
    print("2) folder without DB rows passes OK")

    # 3) outside the library root -> exit 0
    code, hits = guard.check_path(os.path.join(tmp, "elsewhere"))
    assert code == 0, (code, hits)
    print("3) path outside library passes OK")

    # 4) configured incoming/trash zones -> exit 0
    code, hits = guard.check_path(incoming)
    assert code == 0, (code, hits)
    code, hits = guard.check_path(trash)
    assert code == 0, (code, hits)
    print("4) configured incoming/trash zones pass OK")

    # 5) case-insensitive + ancestor (artist dir above album)
    code, hits = guard.check_path(artist.upper() if os.name == "nt" else artist)
    assert code == 1 and len(hits) == 2, (code, hits)
    code, hits = guard.check_path(os.path.dirname(artist))
    assert code == 1 and len(hits) == 2, (code, hits)
    print("5) case-insensitive + ancestor matching OK")

    # 6) library root itself and parent of library root MUST veto
    code, hits = guard.check_path(libdir)
    assert code == 1, ("library root must veto", code, hits)
    code, hits = guard.check_path(tmp)
    assert code == 1, ("parent of library root must veto", code, hits)
    print("6) library root + parent veto OK")

    # 7) relative DB path resolves against library_root
    code, hits = guard.check_path(os.path.join(libdir, "RelArtist"))
    assert code == 1 and len(hits) == 1, (code, hits)
    print("7) relative DB path resolution OK")

    # 8) limit > 10 is honored (not capped silently at 10)
    code, hits = guard.check_path(bulk, limit=12)
    assert code == 1 and len(hits) == 12, (code, len(hits))
    print("8) limit > 10 honored (12 hits) OK")

    # 9) CLI wiring: real argparse dispatches to guard.cmd_guard. The CLI
    #    refuses to run without a config.yaml (setup gate) — a fresh
    #    checkout (CI, isolated copy) has none, so this call borrows one
    #    (CI was red on exactly this from 12.1 until 15.12.2026).
    from musik import cli   # noqa: E402
    from _smoke_support import lent_config_yaml   # noqa: E402

    seen = {}
    orig = guard.cmd_guard
    guard.cmd_guard = lambda path, limit=10: (seen.update(path=path, limit=limit), 1)[1]
    try:
        with lent_config_yaml(libdir) as lent:
            rc = cli.main(["guard", artist, "--limit", "1"])
    finally:
        guard.cmd_guard = orig
    assert rc == 1 and seen == {"path": artist, "limit": 1}, (rc, seen)
    from musik.paths import CONFIG_FILE   # noqa: E402

    assert not lent or not os.path.exists(CONFIG_FILE), "lent config.yaml must be gone"
    print("9) CLI wiring guard --limit OK")

    # 10) Existing parent, absent DB. A real purge candidate ensures the
    # trash command cannot exit early on an empty quarantine.
    candidate = os.path.join(trash, "duplicate", "kept.mp3")
    os.makedirs(os.path.dirname(candidate))
    with open(candidate, "wb") as kept:
        kept.write(b"keep")
    missing = os.path.join(tmp, "missing.db")
    beets_config["library"] = cfg["library"] = missing
    assert_unverified(artist)
    assert guard.cmd_guard(incoming) == 1
    assert quarantine.empty_trash(snapshot="fixture") == 1
    assert os.path.isfile(candidate) and not os.path.exists(missing)
    print("10) missing DB vetoes guard and trash without creation OK")

    # 11) Unrelated SQLite schema, empty beets DB, nonempty beets DB
    # for another library, and even a valid copy if beets and YAML differ.
    other = os.path.join(tmp, "other.db")
    beets_config["library"] = cfg["library"] = other
    with closing(sqlite3.connect(other)) as con:
        con.execute("CREATE TABLE items(path BLOB)")
        con.execute("INSERT INTO items VALUES (?)", (os.fsencode(track.name),))
        con.commit()
    assert_unverified(incoming)
    shutil.copyfile(db, other)
    with closing(sqlite3.connect(other)) as con:
        con.execute("DELETE FROM items")
        con.commit()
        assert_unverified(incoming)
        con.execute("INSERT INTO items(path) VALUES (?)", (b"foreign/item.mp3",))
        con.commit()
        assert_unverified(incoming)
    shutil.copyfile(db, other)
    cfg["library"] = db
    assert_unverified(incoming)
    beets_config["library"] = cfg["library"] = db
    with patch.object(sqlite3, "connect", side_effect=sqlite3.OperationalError("unreadable")):
        assert_unverified(incoming)
        assert quarantine.empty_trash(snapshot="fixture") == 1
        assert os.path.isfile(candidate)
    assert guard.check_path(db)[0] == 1
    assert guard.check_path(db + "-wal")[0] == 1
    print("11) wrong DB, no local item, config mismatch, read failure and DB files veto OK")

    # 12) A missing mount (directory gone or just an empty mount point)
    # must veto even when a separately configured DB is still accessible.
    absent = os.path.join(tmp, "unmounted")
    beets_config["directory"] = cfg["directory"] = absent
    assert_unverified(incoming)
    os.mkdir(absent)
    assert_unverified(incoming)
    beets_config["directory"] = cfg["directory"] = libdir
    with patch.object(os.path, "ismount", return_value=False):
        try:
            guard._check_mount("/mnt/music", libdir)
        except guard.GuardError:
            pass
        else:
            raise AssertionError("bare mount point accepted")
    with patch.object(os.path, "ismount", side_effect=lambda p: str(p) == tmp):
        guard._check_mount("/mnt/music", libdir)
    assert guard.db_rows_under(incoming) == []
    with closing(sqlite3.connect(db)) as writer:
        lost = os.path.join(libdir, "lost.mp3")
        writer.execute("INSERT INTO items(path) VALUES (?)", (b"lost.mp3",))
        writer.commit()
        assert guard.db_rows_under(trash, origins={lost}) == [guard._norm(lost)]
        with open(lost, "wb") as replacement:
            replacement.write(b"replacement")
        assert not guard.db_rows_under(trash, origins={lost})
    assert guard.check_path(incoming) == (0, [])
    print("12) absent/empty mount veto, correct root clears unreferenced path OK")

    # 13) A staging link must not hide a referenced album. Windows
    # machines without the symlink privilege emulate the OS resolution.
    alias = os.path.join(incoming, "link")
    if os.name == "nt":
        realpath = os.path.realpath

        def resolve(path, **kwargs):
            return realpath(artist if path == alias else path, **kwargs)

        with patch.object(os.path, "realpath", resolve):
            assert guard.check_path(alias) == (1, guard.db_rows_under(artist))
            assert len(guard.db_rows_under(alias)) == 2
    else:
        os.symlink(artist, alias)
        assert guard.check_path(alias) == (1, guard.db_rows_under(artist))
        assert len(guard.db_rows_under(alias)) == 2
    print("13) staging link to an album vetoes OK")

    # 14) Keep the writer open: these committed relative BLOB paths
    # exist only in the WAL. Neither zone may bypass the reference check.
    with closing(sqlite3.connect(db)) as writer:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        writer.execute("PRAGMA wal_autocheckpoint=0")
        for item in (os.path.join(incoming, "kept.mp3"), candidate):
            rel = os.path.relpath(item, libdir).replace(os.sep, "/")
            writer.execute("INSERT INTO items(path) VALUES (?)", (rel.encode(),))
        writer.commit()
        assert os.path.getsize(db + "-wal") > 0
        for folder, item in ((incoming, os.path.join(incoming, "kept.mp3")), (trash, candidate)):
            hits = guard.db_rows_under(folder)
            assert hits == [guard._norm(item)], hits
            assert guard.check_path(folder) == (1, hits)
        assert quarantine.empty_trash(snapshot="fixture") == 1
        assert os.path.isfile(candidate)
        assert not os.path.exists(os.path.join(trash, "manifest.csv"))
        assert guard.check_path(os.path.join(libdir, "free")) == (0, [])
        print("14) WAL references veto both zones and trash purge OK")

        # A concurrent commit must invalidate an otherwise clean scan.
        original_scan = guard._scan

        def commit_during_scan(conn, root, target, limit):
            hits = original_scan(conn, root, target, limit)
            writer.execute("INSERT INTO items(path) VALUES (?)", (b"free/new.mp3",))
            writer.commit()
            return hits

        with patch.object(guard, "_scan", commit_during_scan):
            code, reasons = guard.check_path(os.path.join(libdir, "free"))
            assert code == 1 and "changed during check" in reasons[0], reasons
    print("15) concurrent WAL write invalidates clean result OK")

    cfg["musik"]["trash_dir"] = os.path.join(libdir, "_test_quarantine")
    saved, = quarantine.trash_files([lost], "duplicate")
    for _ in range(2):
        assert quarantine.empty_trash(snapshot="fixture") == 1
        assert os.path.isfile(saved)
    print("16) missing original still referenced by beets blocks purge OK")

    print("\nsmoke_guard: all checks passed")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
