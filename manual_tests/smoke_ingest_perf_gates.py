# -*- coding: utf-8 -*-
"""Smoke test for the EPIC 13/14 perf gates in musik/ingest.py:
13.5/14.5 watchlist steady-state skip (DB-file token since 14.5), 13.7
Plex-refresh-only-after-import, 14.5 playlist chain + Plex refresh ONCE
per run instead of once per staging root.

Run:  python manual_tests/smoke_ingest_perf_gates.py
All collaborators are monkeypatched; state isolated in a temp dir.
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

tmp = tempfile.mkdtemp(prefix="smoke-perfgates-")
os.makedirs(os.path.join(tmp, "state"))

from musik import ingest as IN  # noqa: E402
from musik import paths as paths_mod  # noqa: E402

_real_musik_config = paths_mod.musik_config
paths_mod.musik_config = lambda: {**_real_musik_config(), "state_dir": os.path.join(tmp, "state")}

from musik import musicgrabber as MG  # noqa: E402
from musik import plex as PLEX  # noqa: E402
from musik import playlists as PL  # noqa: E402
from musik import spool as SPOOL  # noqa: E402

# ---- shared fake world (patch the REAL modules — _watchlist_playlist_
# plans imports `from . import playlists/musicgrabber` inside itself) ----

ENTRIES = [
    {"file": f"A{i} - Song {i}", "artist": f"A{i}", "title": f"Song {i}"}
    for i in range(3)
]

API = {
    "playlists": {"playlists": [{"id": 1, "enabled": True, "name": "WL"}]},
    "tracks": {"tracks": [{"artist": e["artist"], "title": e["title"]}
                          for e in ENTRIES]},
}

MG.available = lambda: True
MG._api = lambda method, path: (
    API["playlists"] if path == "/api/watched-playlists" else API["tracks"])

# The gate reads the playlist state from DISK (state_for_job) and compares
# the library token stored there — so this smoke goes through the real
# JSON round trip. Bench finding 15.12.: an in-memory state hid that a
# tuple token comes back from JSON as a list and never compares equal.
FAKE_DB = os.path.join(tmp, "beets-library.db")
with open(FAKE_DB, "wb") as fh:
    fh.write(b"SQLite format 3")
STATE = {"token_calls": 0}


def fake_token():
    """Built like the real library_token() (a STRING), on a fake DB file."""
    STATE["token_calls"] += 1
    return f"{PL._file_token(FAKE_DB)}|{PL._file_token(FAKE_DB + '-wal')}"


PL.library_token = fake_token


def db_write():
    """A committed beets write: the DB file changes."""
    with open(FAKE_DB, "ab") as fh:
        fh.write(b"x")


def set_prev(matched, tracks):
    """Persist a watchlist state the way build() does (JSON, on disk)."""
    path = PL._state_path("mg-WL")
    if tracks is None:
        if os.path.isfile(path):
            os.remove(path)
        return
    st = {"job_id": "mg-WL", "name": "WL", "tracks": tracks,
          "matched": matched, "lib_token": PL.library_token()}
    PL._save_state(st)


def tracks_with(dest_count):
    out = []
    for i, e in enumerate(ENTRIES):
        t = dict(e)
        t.pop("dest", None)
        if i < dest_count:
            t["dest"] = f"/lib/{i}.m4a"
        out.append(t)
    return out


ROOT = os.path.join(tmp, "root")


def plans_count():
    return len(IN._watchlist_playlist_plans(ROOT, ids=set()))


# 13.5 — complete but 1 permanently unmatched entry, nothing changed:
# the OLD guard (requires zero unmatched) would rebuild every cycle.
set_prev(matched=2, tracks=tracks_with(2))
assert plans_count() == 0, "steady state must skip the rebuild (13.5/14.5)"
print("1) 13.5 steady-state skip with permanently-unmatched entries OK "
      "(state via JSON round trip)")

# library written (new import) -> rebuild must happen (heal path)
db_write()
assert plans_count() == 1
print("2) 13.5 rebuild after a library write OK")

# watchlist itself changed (entry list differs) -> rebuild
set_prev(matched=2, tracks=tracks_with(2))          # token is current again
API["tracks"] = {"tracks": [{"artist": "A0", "title": "Song 0"},
                            {"artist": "A9", "title": "New Song"}]}
assert plans_count() == 1
print("3) 13.5 rebuild on watchlist change OK")

# no prior state at all -> planned
set_prev(matched=0, tracks=None)
assert plans_count() == 1
print("4) 13.5 missing state -> planned OK")

# 14.5: an unknown DB state must never read as "unchanged"
API["tracks"] = {"tracks": [{"artist": e["artist"], "title": e["title"]}
                            for e in ENTRIES]}
PL.library_token = lambda: None
set_prev(matched=2, tracks=tracks_with(2))
PL.library_token = fake_token
assert plans_count() == 1, "unknown library token must not skip"
print("5) 14.5 unknown library token -> rebuild (fail-open) OK")

# 14.5: state healed by rebuild()/repath() -> match count moved on -> rebuild
set_prev(matched=1, tracks=tracks_with(2))     # marker says 1, state has 2
assert plans_count() == 1
print("6) 14.5 stale match marker -> rebuild OK")

# 14.5: pre-14.5 state (13.5 counted items, no token) -> one rebuild, then
# the token is in place
set_prev(matched=2, tracks=tracks_with(2))
import json  # noqa: E402

legacy = json.load(open(PL._state_path("mg-WL"), encoding="utf-8"))
legacy.pop("lib_token")
legacy["lib_items"] = 42
PL._save_state(legacy)
assert plans_count() == 1
print("7) 14.5 legacy 13.5 state -> planned once OK")

# complete and fully matched: skipped without even asking for the token
set_prev(matched=3, tracks=tracks_with(3))
STATE["token_calls"] = 0                     # set_prev asked for the token itself
assert plans_count() == 0 and STATE["token_calls"] == 0
print("8) 13.5 complete watchlist skips without a token lookup OK")

# 13.7 — refresh gate helper semantics
assert IN._should_plex_refresh({"a", "b"}, {"a", "b"}) is False
assert IN._should_plex_refresh({"a"}, {"a", "b"}) is True
assert IN._should_plex_refresh({1}, {1, 2}) is True     # new id = import
assert IN._should_plex_refresh(None, {"a"}) is True     # fail-open
assert IN._should_plex_refresh({"a"}, None) is True     # fail-open
print("9) 13.7 refresh gate OK")

# ---- 14.5: the whole chain runs ONCE per run, not once per root ----
r1 = os.path.join(tmp, "_incoming", "musicgrabber")
r2 = os.path.join(tmp, "_incoming", "windows")
CALLS = {"roots": [], "watchlist": 0, "build": 0, "refresh": 0, "upload": 0}
IDS = {"cur": {1, 2}, "import_in": set(), "crash_in": set()}
WL = [{"job": "wl-job", "specs": [{"name": "WL", "entries": ENTRIES}],
       "ids": {1, 2}}]


def fake_ingest_one(root, ids_before):
    CALLS["roots"].append(root)
    if len(CALLS["roots"]) == 1:
        IDS["before"] = ids_before          # the run's single pre-import snapshot
    assert ids_before == IDS["before"], "every root gets the same snapshot"
    if root in IDS["import_in"]:
        IDS["cur"].add(max(IDS["cur"]) + 1)      # this root imported a track
    if root in IDS["crash_in"]:
        raise OSError("staging disk on fire")
    # root-specific specs live under their own root: an MG playlist in the
    # MusicGrabber root, an interrupted fetch job in the Windows dropzone
    out = []
    if root == r1:
        out.append({"job": "mg-job", "specs": [{"name": "MG", "entries": []}],
                    "ids": ids_before})
    if root == r2:
        out.append({"job": "fetch-job",
                    "specs": [{"name": "F", "entries": []}], "ids": ids_before})
    return out


def fake_watchlist(root, ids=None):
    CALLS["watchlist"] += 1
    CALLS["watchlist_root"] = root
    return WL


def fake_build(job, specs, ids):
    CALLS["build"] += 1
    return [{"job_id": "x", "name": specs[-1]["name"],
             "tracks": [{"dest": "/lib/a"}], "m3u": os.path.join(tmp, "x.m3u")}]


def fake_upload(states):
    CALLS["upload"] += 1
    return []


def fake_snapshot_ids():
    return set(IDS["cur"])


def fake_refresh():
    CALLS["refresh"] += 1
    return True, "Plex-Scan angestoßen"


IN._configured_roots = lambda: [r1, r2]
IN._ingest_one = fake_ingest_one
IN._watchlist_playlist_plans = fake_watchlist
IN._prune_empty_children = lambda root, keep=(): None
IN._activity = lambda phase, detail="": None
MG.ensure_staging_layout = lambda: None
SPOOL.drain_and_execute = lambda log=None: None
PL.build = fake_build
PL.upload = fake_upload
PL.repath = lambda: []
PL.snapshot_ids = fake_snapshot_ids
PLEX.refresh_library = fake_refresh

IN.cmd_ingest()
assert CALLS["roots"] == [r1, r2], CALLS
assert CALLS["watchlist"] == 1, "watchlist planned once per run, not per root"
assert CALLS["watchlist_root"] == r1, "watchlist keyed on the MusicGrabber root"
assert CALLS["build"] == 3, ("mg + fetch (root-specific) + watchlist = 3 builds", CALLS)
assert CALLS["refresh"] == 0, "no new item ids -> no Plex scan (13.7)"
assert CALLS["upload"] == 2, "one upload round: built states + repath"
print("10) 14.5 two roots: playlist chain + uploads once, Plex scan skipped OK")

CALLS.update(build=0, refresh=0, upload=0)
CALLS["roots"].clear()
IDS["import_in"].add(r2)                    # the Windows dropzone imports a track
IN.cmd_ingest()
assert CALLS["build"] == 3 and CALLS["refresh"] == 1, CALLS
print("11) 14.5 new item ids -> exactly one Plex scan for the run OK")

# a crashing root must not cost the surviving root its tail: plans built,
# Plex refreshed for the tracks it imported, and the run still fails
CALLS.update(build=0, refresh=0)
CALLS["roots"].clear()
IDS["import_in"] = {r1}
IDS["crash_in"] = {r2}
try:
    IN.cmd_ingest()
    raise AssertionError("a failing root must fail the run")
except OSError as e:
    assert "disk on fire" in str(e)
assert CALLS["build"] == 2, ("mg plan of the surviving root + watchlist", CALLS)
assert CALLS["refresh"] == 1, "the surviving root's import still gets its scan"
print("12) 14.5 failing root: tail of the surviving root runs, run fails OK")
IDS["import_in"] = set()
IDS["crash_in"] = set()

# _mg_root: the root carrying MusicGrabber's layout wins; without one the
# default MG staging root (ad-hoc --root runs), else the first root
assert IN._mg_root([r2, r1]) == r1                                   # by name
assert IN._mg_root([r2, os.path.dirname(r1)]) == os.path.dirname(r1)  # musicgrabber/ child
elsewhere = os.path.join(tmp, "elsewhere")
paths_mod.incoming_dir = lambda: elsewhere                            # default root absent
other = os.path.join(elsewhere, "windows")
assert IN._mg_root([other]) == other
os.makedirs(os.path.join(elsewhere, "musicgrabber"))
assert IN._mg_root([other]) == os.path.join(elsewhere, "musicgrabber")
print("13) 14.5 _mg_root selection OK")

print("ALL INGEST PERF GATE SMOKE TESTS PASSED")
