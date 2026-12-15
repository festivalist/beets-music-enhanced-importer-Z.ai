# -*- coding: utf-8 -*-
"""Smoke test for the DB path guard (`musik guard`, Story 12.1).

Run:  python manual_tests/smoke_guard.py
Pure logic: a tiny real beets Library is built in a temp dir — no
network, no Pi.

Covers: DB rows under the target path block it (exit 1, sample hits
listed), ancestor dir + library root + parent of library root veto,
relative DB paths resolved against library_root, custom --limit > 10
honored, unrelated folder inside library passes (exit 0), outside-
library passes, configured incoming/trash zones pass, case-insensitive
matching on Windows, and real CLI dispatch.
"""

import os
import shutil
import sys
import tempfile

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

paths._bootstrapped = True   # keep bootstrap away from the real repo
paths.library_root = lambda: libdir
paths.musik_config = lambda: {
    "incoming_dir": os.path.join(libdir, "_incoming"),
    "trash_dir": trash,
}

from musik import guard   # noqa: E402
from musik.engine import open_library   # noqa: E402
from beets.library import Item   # noqa: E402
from beets import config as beets_config   # noqa: E402

beets_config["library"] = os.path.join(tmp, "lib.db")
beets_config["directory"] = libdir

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

    print("\nsmoke_guard: all checks passed")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
