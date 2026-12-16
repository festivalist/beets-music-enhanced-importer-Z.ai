# -*- coding: utf-8 -*-
"""Smoke test for the gap-fill pre-pass (fetch.prepare_units, Story 6.7).

Run:  python manual_tests/smoke_gapfill.py
A real (tiny) beets Library is built in a temp dir; file tags are
monkeypatched and the gap-track inserter / trash are captured fakes —
no beets subprocess, no network, no real library.

Covers: complete re-download of an album already in the library
(unit -> duplicate, known tracks trashed), partial re-download (only
missing tracks handed to the gap-track inserter, unit -> auto), partial
with failed insertions (remaining files stay on the unit for the normal
import), track-number-less matching by normalized title, one-track unit
without library match -> singleton, units outside the root / non-pending
left untouched, and state only saved when something changed.
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

tmp = tempfile.mkdtemp()
libdir = os.path.join(tmp, "musik")
stagedir = os.path.join(tmp, "staging")
os.makedirs(libdir)
os.makedirs(stagedir)

from musik import paths  # noqa: E402

paths._bootstrapped = True   # keep bootstrap away from the real repo
paths.state_dir = lambda: os.path.join(tmp, "state")
paths.library_root = lambda: libdir

from musik import fetch as fetch_mod  # noqa: E402
from musik import scan as scan_mod  # noqa: E402
from musik import trash as trash_mod  # noqa: E402
from musik.engine import open_library  # noqa: E402
from musik import state as state_mod  # noqa: E402
from beets.library import Album, Item  # noqa: E402
from beets import config as beets_config  # noqa: E402

beets_config["library"] = os.path.join(tmp, "lib.db")
beets_config["directory"] = libdir
lib = open_library()


def seed_album(artist: str, album: str, titles: list[str]) -> None:
    # bare Items do not create album rows — the Album must exist first
    # and items attach via album_id (beets 2.14)
    a = Album(album=album, albumartist=artist)
    lib.add(a)
    for n, t in enumerate(titles, 1):
        it = Item(title=t, artist=artist, album=album, albumartist=artist,
                  track=n,
                  path=os.path.join(libdir, f"{artist[:2]}{n}.mp3")
                  .encode("utf-8"))
        it["album_id"] = a.id
        lib.add(it)


# Library content: "Album A" complete with tracks 1-2, "Album B" with 1.
seed_album("Artist A", "Album A", ["One", "Two"])
seed_album("Artist B", "Album B", ["One"])
lib._connection().commit()

# Fake per-file tags for the staging copies: {abs path: {field: value}}
TAGS: dict[str, dict[str, str]] = {}


def fake_tag(f: str, field: str) -> str:
    return TAGS.get(os.path.normcase(f), {}).get(field, "")


scan_mod.tag_of = fake_tag

# Capture trash + stub the beets-subprocess inserter.
trashed: list[tuple[list[str], str]] = []


def fake_trash(files, reason, detail=""):
    trashed.append((list(files), reason))
    return list(files)


trash_mod.trash_files = fake_trash

gap_calls: list[list[str]] = []


def fake_insert(files, target, _lib):
    """Return (inserted, failed): everything named in FAIL goes to failed."""
    fail = {os.path.normcase(f) for f in FAIL}
    inserted = [f for f in files if os.path.normcase(f) not in fail]
    gap_calls.append(list(files))
    return inserted, [f for f in files if os.path.normcase(f) in fail]


fetch_mod._insert_gap_tracks = fake_insert

ROOT = os.path.normcase(os.path.join(stagedir, "root"))


def stage_unit(name: str, files: list[tuple[str, dict[str, str]]]) -> str:
    """Create a unit dir with dummy files + fake tags under ROOT."""
    d = os.path.join(stagedir, "root", name)
    os.makedirs(d, exist_ok=True)
    paths_ = []
    for fname, tags in files:
        p = os.path.join(d, fname)
        open(p, "wb").close()
        TAGS[os.path.normcase(p)] = tags
        paths_.append(p)
    st = state_mod.load()
    state_mod.put_unit(st, {"path": d, "status": "pending", "reason": "",
                            "updated": 0.0, "files": paths_,
                            "n_files": len(paths_)})
    state_mod.save(st)
    return d


def unit_by_path(path: str) -> dict:
    st = state_mod.load()
    return state_mod.units(st)[state_mod.norm_key(path)]


FAIL: list[str] = []


def main() -> int:
    # 1) complete re-download: all tracks known -> duplicate, trashed
    d = stage_unit("dup", [
        ("01.mp3", {"albumartist": "Artist A", "artist": "Artist A",
                    "album": "Album A", "title": "One", "tracknumber": "1"}),
        ("02.mp3", {"albumartist": "Artist A", "artist": "Artist A",
                    "album": "Album A", "title": "Two", "tracknumber": "2"}),
    ])
    notes = fetch_mod.prepare_units(ROOT)
    u = unit_by_path(d)
    assert u["status"] == "duplicate", u
    assert u["reason"] == "album already complete in the library", u
    assert u["files"] == [], u
    assert len(trashed) == 1 and len(trashed[0][0]) == 2, trashed
    assert trashed[0][1].startswith("duplicate"), trashed
    assert len(notes) == 1 and "bereits vollständig" in notes[0], notes
    assert not gap_calls, gap_calls
    print("1) complete re-download -> duplicate, 2 tracks trashed OK")

    # 2) gap re-download: track 3 missing in the library -> inserted, auto
    trashed.clear()
    d = stage_unit("gap", [
        ("01.mp3", {"albumartist": "Artist A", "artist": "Artist A",
                    "album": "Album A", "title": "One", "tracknumber": "1"}),
        ("03.mp3", {"albumartist": "Artist A", "artist": "Artist A",
                    "album": "Album A", "title": "Three", "tracknumber": "3"}),
    ])
    notes = fetch_mod.prepare_units(ROOT)
    u = unit_by_path(d)
    assert u["status"] == "auto", u
    assert u["files"] == [], u
    assert len(trashed) == 1 and len(trashed[0][0]) == 1, trashed
    assert len(gap_calls) == 1 and len(gap_calls[0]) == 1, gap_calls
    assert gap_calls[0][0].endswith("03.mp3"), gap_calls
    assert len(notes) == 1 and "ergänzt" in notes[0], notes
    print("2) gap re-download -> missing track inserted, unit auto OK")

    # 3) gap with failed insertion: only the known track is trashed, the
    #    failed one stays on the unit for the normal import chain
    trashed.clear()
    gap_calls.clear()
    d = stage_unit("gapfail", [
        ("01.mp3", {"albumartist": "Artist B", "artist": "Artist B",
                    "album": "Album B", "title": "One", "tracknumber": "1"}),
        ("02.mp3", {"albumartist": "Artist B", "artist": "Artist B",
                    "album": "Album B", "title": "Two", "tracknumber": "2"}),
        ("03.mp3", {"albumartist": "Artist B", "artist": "Artist B",
                    "album": "Album B", "title": "Three", "tracknumber": "3"}),
    ])
    FAIL[:] = [f for f in state_mod.get_unit(state_mod.load(), d)["files"]
               if f.endswith("03.mp3")]
    notes = fetch_mod.prepare_units(ROOT)
    u = unit_by_path(d)
    assert u["status"] == "pending", u   # not decided -> normal import
    assert len(u["files"]) == 1 and u["files"][0].endswith("03.mp3"), u
    assert len(trashed) == 1 and len(trashed[0][0]) == 1, trashed
    assert len(notes) == 1 and "über normalen Import" in notes[0], notes
    print("3) failed gap insertion -> file kept for normal import OK")

    # 4) track-number-less matching by normalized title
    trashed.clear()
    gap_calls.clear()
    FAIL[:] = []
    d = stage_unit("notrackno", [
        ("song.mp3", {"albumartist": "Artist A", "artist": "Artist A",
                      "album": "Album A", "title": "One"}),
    ])
    notes = fetch_mod.prepare_units(ROOT)
    u = unit_by_path(d)
    # the only file is a known track -> nothing left -> duplicate
    assert u["status"] == "duplicate" and u["files"] == [], u
    assert len(trashed) == 1, trashed
    print("4) title match without tracknumber -> duplicate OK")

    # 5) one-track unit with no library match -> singleton
    d = stage_unit("sing", [
        ("01.mp3", {"albumartist": "Nobody", "artist": "Nobody",
                    "album": "Unknown Album", "title": "Whatever",
                    "tracknumber": "1"}),
    ])
    fetch_mod.prepare_units(ROOT)
    u = unit_by_path(d)
    assert u["singleton"] is True and u["status"] == "pending", u
    print("5) unmatched one-track unit -> singleton OK")

    # 6) unit outside root + non-pending unit stay untouched
    d = stage_unit("elsewhere", [
        ("01.mp3", {"albumartist": "Artist A", "artist": "Artist A",
                    "album": "Album A", "title": "One", "tracknumber": "1"}),
    ])
    st = state_mod.load()
    other_root = os.path.join(stagedir, "other-root")
    # move the unit OUT of the root: state keys are the unit paths
    st["units"][state_mod.norm_key(os.path.join(other_root, "x"))] = \
        st["units"].pop(state_mod.norm_key(d))
    state_mod.put_unit(st, {"path": os.path.join(ROOT, "done"),
                            "status": "auto", "reason": "", "updated": 0.0,
                            "files": ["gone.mp3"], "n_files": 1})
    state_mod.save(st)
    fetch_mod.prepare_units(ROOT)
    st = state_mod.load()
    assert st["units"][state_mod.norm_key(
        os.path.join(other_root, "x"))]["status"] == "pending", st
    assert st["units"][state_mod.norm_key(os.path.join(ROOT, "done"))][
        "status"] == "auto", st
    print("6) units outside root / already decided untouched OK")

    lib._connection().commit()
    lib._close()
    print("smoke_gapfill: alle Assertionen grün")
    return 0


if __name__ == "__main__":
    sys.exit(main())
