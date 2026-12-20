# -*- coding: utf-8 -*-
"""Smoke test for the EPIC 13/14 perf gates in musik/ingest.py:
13.5/14.5 watchlist steady-state skip (DB-file token since 14.5), 13.7
Plex-refresh-only-after-import, 14.5 playlist chain + Plex refresh ONCE
per run instead of once per staging root, 5.6 scan for removal-only
changes and for a scan an earlier run had to skip.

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

# 13.7 + 5.6 — the run's refresh gate is the DB-file token: unchanged
# means no scan, a committed write means scan, an unknown token fails open
before = PL.library_token()
assert PLEX._changed_since(before) is False
db_write()
assert PLEX._changed_since(before) is True
assert PLEX._changed_since(None) is True and PLEX._changed_since("never-seen") is True
print("9) 13.7/5.6 refresh gate: DB-file token, fail open OK")

# 14.11: compare six lookups on the same warm rows and the same JSON files.
from pathlib import Path
from statistics import median
import time
import tracemalloc
from unittest.mock import patch


def measure(label, trial):
    times = []
    for _ in range(3):
        start = time.perf_counter()
        expected = trial()
        times.append(time.perf_counter() - start)
    tracemalloc.start()
    try:
        assert trial() == expected
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    print(f"14.11 {label}: {expected} checks, {median(times)*1000:.1f} ms, "
          f"{peak/1024:.0f} KiB peak")


def test_matching():
    song = Path(tmp, "actual.flac")
    song.touch()
    rows = [dict(id=i, title=f"{i:04d} Song", artist=f"Band {i}",
                 albumartist="", path=str(song)) for i in range(2000)]
    source = [{"artist": rows[i]["artist"], "title": rows[i]["title"]}
              for i in (27, 8, 27)]
    real_isfile = os.path.isfile
    checks = 0

    def counted(path):
        nonlocal checks
        checks += 1
        return real_isfile(path)

    def six(indexed):
        nonlocal checks
        checks = 0
        run = PL.MatchRun()
        with patch.object(os.path, "isfile", counted):
            for _ in range(6):
                entries = [dict(e) for e in source]
                if indexed:
                    run.match(entries)
                else:
                    PL._match_entries(entries, PL._items_since(None))
                assert [e["item_id"] for e in entries] == [27, 8, 27]
        assert checks == (18 if indexed else 12000), checks
        return checks

    with patch.object(PL, "_ITEMS", {"token": fake_token(), "items": rows}):
        measure("paths reference", lambda: six(False))
        measure("paths indexed", lambda: six(True))
        run = PL.MatchRun()
        run.match(source)
        aside = song.with_suffix(".away")
        song.rename(aside)
        run.match(source)
        assert all(not e["dest"] and "item_id" not in e for e in source)
        aside.rename(song)
        run.match(source)
        assert [e["item_id"] for e in source] == [27, 8, 27]
        # A dead rival cannot create ambiguity. Restoring it without
        # touching the DB must immediately restore the tie.
        rival = dict(rows[27], id=2001, path=str(aside))
        PL._ITEMS["items"] = rows + [rival]
        for present in (False, True):
            if present:
                aside.touch()
            reference = [dict(e) for e in source]
            PL._match_entries(reference, PL._items_since(None))
            run.match(source)
            assert source == reference
            assert [e.get("item_id") for e in source] == (
                [None, 8, None] if present else [27, 8, 27])
        Path(FAKE_DB + "-wal").write_bytes(b"commit")
        with patch.object(PL, "_lib") as lib:
            lib.return_value.items.return_value = []
            run.match(source)
            assert all(not e["dest"] for e in source)
            lib.return_value.items.assert_called_once()


def test_states():
    tracks = [dict(artist="Artist", title=f"Track {i}") for i in range(100)]
    for i in range(100):
        PL._save_state(dict(job_id=f"job-{i}", tracks=tracks))
    real_load = PL._load_state
    loads = 0

    def counted(name):
        nonlocal loads
        loads += 1
        return real_load(name)

    def six(direct, cold=False):
        nonlocal loads
        loads = 0
        with patch.object(PL, "_load_state", counted):
            for _ in range(6):
                states = PL.state_for_job("job-1") if direct else [
                    s for s in PL.all_states() if s["job_id"] == "job-1"]
                assert len(states) == 1 and states[0]["tracks"] == tracks
        assert loads == (106 if cold else 6 if direct else 600), loads
        return loads

    measure("JSON reference", lambda: six(False))
    measure("JSON direct", lambda: six(True))

    def restart():
        PL._STATE_JOBS.clear()
        PL._job_files.cache_clear()
        return six(True, cold=True)

    measure("JSON restart", restart)
    PL._save_state(dict(job_id="job-1", state_file="job-1--B", tracks=tracks))
    PL._save_state(dict(job_id="job-1--A", state_file="legacy", tracks=tracks))
    PL._STATE_JOBS.clear()  # restart: also recover arbitrary legacy filenames
    PL._job_files.cache_clear()
    states = PL.state_for_job("job-1")
    assert [s.get("state_file") for s in states] == ["job-1--B", None, "legacy"]
    # A second process can replace a legacy alias without calling our save.
    alias = Path(PL._state_path("legacy"))
    replacement = alias.with_suffix(".tmp")
    replacement.write_text(json.dumps({"job_id": "job-11", "tracks": []}))
    os.replace(replacement, alias)
    assert len(PL.state_for_job("job-1")) == 2
    assert len(PL.state_for_job("job-11")) == 2
    pl = states[1]
    missing = Path(tmp, "late.flac")
    pl.update(name="Late", tracks=[dict(artist="Artist", title="Late", dest=str(missing))],
              m3u=os.path.join(tmp, "late.m3u"), plex={"uploaded": 42})
    with patch.object(PLEX, "upload_playlist") as send:
        PL.upload([pl])
        send.assert_not_called()
        PL._STATE_JOBS.clear()
        PL._job_files.cache_clear()
        retry = PL.state_for_job("job-1")[1]
        assert retry["plex_pending"] and retry["plex"] == {"uploaded": 42}
        missing.touch()
        PL.write_m3u(retry)
        send.return_value = True, "ok"
        PL.upload([retry])
        send.assert_called_once()
        assert not PL.needs_upload(PL.state_for_job("job-1")[1])


test_matching()
with patch.object(PL, "state_dir", return_value=os.path.join(tmp, "bench")), \
        patch.object(PL, "_STATE_JOBS", {}):
    test_states()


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
        db_write()                               # ... and beets committed it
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


def fake_watchlist(root, ids=None, active_names=None):
    active_names.update(p["specs"][0]["name"] for p in WL)
    CALLS["watchlist"] += 1
    CALLS["run"] = None
    CALLS["watchlist_root"] = root
    return WL


def fake_build(job, specs, ids, *, run):
    CALLS["build"] += 1
    if CALLS["run"] is None:
        CALLS["run"] = run
    assert CALLS["run"] is run
    return [{"job_id": "x", "name": specs[-1]["name"],
             "tracks": [{"dest": "/lib/a"}], "m3u": os.path.join(tmp, "x.m3u")}]


def fake_upload(states):
    CALLS["upload"] += 1
    CALLS["sent"] = states
    return []


def fake_snapshot_ids():
    return set(IDS["cur"])


def fake_refresh(max_wait=None):
    CALLS["refresh"] += 1
    CALLS["max_wait"] = max_wait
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


def empty_repath(*, run):
    assert run is CALLS["run"]
    return [{"m3u": os.path.join(tmp, "x.m3u"), "tracks": [{"dest": None}]}]


PL.repath = empty_repath
PL.snapshot_ids = fake_snapshot_ids
PLEX.refresh_library = fake_refresh
# 5.6: the run's end hook is the REAL sync_library() — it needs a
# configured Plex (so it is not silent), the DB token and the pending
# marker, both isolated in the temp dir
PLEX.plex_config = lambda: {"url": "http://plex:32400", "token": "T", "section": "Musik"}
PLEX.state_dir = lambda: os.path.join(tmp, "state")
# 5.4: the layout step would write a .plexignore into whatever the
# config calls the library root and record a pending scan — isolated
# here; smoke_plex_ignore covers the step itself
PLEX.ensure_plexignore = lambda: []

IN.cmd_ingest()
assert CALLS["roots"] == [r1, r2], CALLS
assert CALLS["watchlist"] == 1, "watchlist planned once per run, not per root"
assert CALLS["watchlist_root"] == r1, "watchlist keyed on the MusicGrabber root"
assert CALLS["build"] == 3, ("mg + fetch (root-specific) + watchlist = 3 builds", CALLS)
assert CALLS["refresh"] == 0, "DB unchanged -> no Plex scan (13.7)"
assert CALLS["upload"] == 1, "one combined upload after repath"
assert not CALLS["sent"], "empty repath supersedes the older nonempty build"
PL.repath = lambda **kw: []
print("10) 14.5 two roots: playlist chain + uploads once, Plex scan skipped OK")

CALLS.update(build=0, refresh=0, upload=0)
CALLS["roots"].clear()
IDS["import_in"].add(r2)                    # the Windows dropzone imports a track
IN.cmd_ingest()
assert CALLS["build"] == 3 and CALLS["refresh"] == 1, CALLS
assert CALLS["max_wait"] is None, "the run's own import may wait for a playback gap"
print("11) 14.5 an import (DB write) -> exactly one Plex scan for the run OK")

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

# 5.6: no new item ids, but the DB changed during the run (dedupe removed
# rows, an upgrade replaced a file) — the run still gets its scan, decided
# on the DB token taken before the spool drain
CALLS.update(refresh=0)
CALLS["roots"].clear()
PLEX._LAST_ATTEMPT["token"] = PLEX._NEVER      # a fresh process (the fake refresh forgets)
_orig_ingest_one = IN._ingest_one


def removing_ingest_one(root, ids_before):
    if not CALLS["roots"]:
        db_write()            # rows gone, nothing added
    return _orig_ingest_one(root, ids_before)


IN._ingest_one = removing_ingest_one
IN.cmd_ingest()
assert CALLS["refresh"] == 1, "DB changed without new ids -> scan (5.6)"
print("13) 5.6 removal-only change -> the run still asks Plex OK")

# ... and a scan an earlier run could not request (playback active) is
# caught up by a run that imported nothing — WITHOUT waiting for a gap:
# an idle timer run must not sit on the ingest lock while someone watches
CALLS.update(refresh=0)
CALLS["roots"].clear()
IN._ingest_one = _orig_ingest_one
PLEX._LAST_ATTEMPT["token"] = PLEX._NEVER
PLEX._set_pending("Plex-Scan übersprungen: 1 aktive Playback-Session(s)")
assert PLEX.has_pending_refresh()
IN.cmd_ingest()
assert CALLS["refresh"] == 1, "a pending scan is caught up by an idle run"
assert CALLS["max_wait"] == 0.0, "catching up an older scan never waits"
print("14) 5.6 pending scan (playback skip) -> caught up by an idle run, no wait OK")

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
