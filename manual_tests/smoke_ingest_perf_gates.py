# -*- coding: utf-8 -*-
"""Smoke test for the EPIC 13 perf gates: 13.5 watchlist steady-state
skip and 13.7 Plex-refresh-only-after-import in musik/ingest.py.

Run:  python manual_tests/smoke_ingest_perf_gates.py
All collaborators are monkeypatched; state isolated in a temp dir.
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

tmp = tempfile.mkdtemp()

from musik import ingest as IN  # noqa: E402
from musik import playlists as PL  # noqa: E402
from musik import musicgrabber as MG  # noqa: E402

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

STATE = {"prev": [], "ids": {i for i in range(100)}}
PL.state_for_job = lambda job_id: STATE["prev"]
PL.snapshot_ids = lambda: set(STATE["ids"])


def set_prev(matched, lib_items, tracks):
    STATE["prev"] = [{"tracks": tracks, "matched": matched,
                      "lib_items": lib_items}] if tracks is not None else []


def tracks_with(dest_count):
    out = []
    for i, e in enumerate(ENTRIES):
        t = dict(e)
        t.pop("dest", None)
        if i < dest_count:
            t["dest"] = f"/lib/{i}.m4a"
        out.append(t)
    return out


def plans_count():
    root = os.path.join(tmp, "root")
    return len(IN._watchlist_playlist_plans(root))


# 13.5 — complete but 1 permanently unmatched entry, nothing changed:
# the OLD guard (requires zero unmatched) would rebuild every cycle.
set_prev(matched=2, lib_items=100, tracks=tracks_with(2))
STATE["ids"] = {i for i in range(100)}
assert plans_count() == 0, "steady state must skip the rebuild (13.5)"
print("1) 13.5 steady-state skip with permanently-unmatched entries OK")

# library grew (new import) -> rebuild must happen (heal path)
STATE["ids"] = {i for i in range(101)}
assert plans_count() == 1
print("2) 13.5 rebuild after library growth OK")

# watchlist itself changed (entry list differs) -> rebuild
STATE["ids"] = {i for i in range(100)}
API["tracks"] = {"tracks": [{"artist": "A0", "title": "Song 0"},
                            {"artist": "A9", "title": "New Song"}]}
assert plans_count() == 1
print("3) 13.5 rebuild on watchlist change OK")

# no prior state at all -> planned
set_prev(matched=0, lib_items=0, tracks=None)
assert plans_count() == 1
print("4) 13.5 missing state -> planned OK")

# 13.7 — refresh gate helper semantics
assert IN._should_plex_refresh({"a", "b"}, {"a", "b"}) is False
assert IN._should_plex_refresh({"a"}, {"a", "b"}) is True
assert IN._should_plex_refresh({1}, {1, 2}) is True     # new id = import
assert IN._should_plex_refresh(None, {"a"}) is True     # fail-open
assert IN._should_plex_refresh({"a"}, None) is True     # fail-open
print("5) 13.7 refresh gate OK")

print("ALL INGEST PERF GATE SMOKE TESTS PASSED")
