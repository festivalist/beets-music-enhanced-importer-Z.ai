# -*- coding: utf-8 -*-
"""Smoke test for the tier-3 own-metadata gate (musik/session.py).

Run:  python manual_tests/smoke_tier3.py
Pure logic: tag readers are monkeypatched, "files" are empty dummies —
no beets lookups, no network, temp-isolated.

Covers the 2026-10-08 fetch-staging change (EPIC 4.2): downloader staging
units skip the folder-agreement corroboration because their folder name is
job metadata and playlist tracks span releases by design.
"""

import os
import sys
import tempfile
import logging
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

tmp = tempfile.mkdtemp()

from musik import scan as scan_mod   # noqa: E402
from musik.session import Decider, NetworkErrorRecorder  # noqa: E402

# Fake per-file tags: {absolute path: {field: value}}
TAGS: dict[str, dict[str, str]] = {}


def fake_tag(f: str, field: str) -> str:
    return TAGS.get(os.path.normcase(f), {}).get(field, "")


# tags_complete lives in scan since Story 6.4 and resolves tag_of via the
# scan module globals — patching there reaches the gate.
scan_mod.tag_of = fake_tag


def make_unit(name: str, files: list[tuple[str, dict[str, str]]],
              guessed: dict, singleton: bool = False) -> dict:
    d = os.path.join(tmp, name)
    os.makedirs(d, exist_ok=True)
    paths = []
    for fname, tags in files:
        p = os.path.join(d, fname)
        open(p, "wb").close()
        TAGS[os.path.normcase(p)] = tags
        paths.append(p)
    return {
        "path": d, "files": paths, "n_files": len(paths),
        "singleton": singleton, "guessed": guessed,
    }


def decide(unit: dict) -> dict | None:
    d = Decider(NetworkErrorRecorder(), auto_accept_distance=0.25, unit=unit)
    return d._tier3_check()


# 1) normal album, folder guess agrees with the tags -> asis
u = make_unit("scene-release", [
    ("01.mp3", {"albumartist": "Anas", "artist": "Anas",
                "album": "FUENGIROLA", "title": "Fuengirola"}),
], {"artist": "Anas", "album": "FUENGIROLA"})
r = decide(u)
assert r is not None and r["status"] == "asis", r
assert "folder and tags agree" in r["reason"], r
print("1) scene album, folder+tags agree -> asis OK")

# 2) normal album, folder parse contradicts the tags -> no tier 3
#    (names must differ clearly: beets string_dist is letter-level, so
#    "Artist A" vs "Artist B" would still count as minor spelling noise)
u = make_unit("wrong-folder", [
    ("01.mp3", {"albumartist": "Nine Inch Nails", "artist": "Nine Inch Nails",
                "album": "Pretty Hate Machine", "title": "Head Like a Hole"}),
], {"artist": "Abba", "album": "Waterloo"})
assert decide(u) is None
print("2) folder/tags disagree -> stays review OK")

# 3) fetch staging: folder name is job metadata (guessed is garbage),
#    per-track album tags differ (playlist spans releases) -> asis NOW
u = make_unit("fetch-20260921-190500-spotify-playlist-bestof", [
    ("a.m4a", {"artist": "Lebanon Hanover", "album": "Besides the Abyss",
               "title": "Gallowdance"}),
    ("b.m4a", {"artist": "Lebanon Hanover", "album": "Spiral Girls",
               "title": "Sadness Is Rebellion"}),
], {"artist": "", "album": "bestof"})
r = decide(u)
assert r is not None and r["status"] == "asis", r
assert "fetch staging" in r["reason"], r
print("3) fetch playlist unit -> asis at import time OK (EPIC 4.2)")

# 4) fetch staging, but one track lacks artist/title -> no tier 3
u = make_unit("fetch-20260921-191000-youtube-playlist-gaps", [
    ("a.m4a", {"artist": "X", "album": "Y", "title": "Z"}),
    ("b.m4a", {"artist": "", "album": "", "title": ""}),
], {"artist": "", "album": "gaps"})
assert decide(u) is None
print("4) fetch unit with incomplete tags -> stays out of tier 3 OK")

# 5) singleton with per-track albums, complete artist/title -> asis
u = make_unit("chart-dump", [
    ("01.mp3", {"artist": "A One", "album": "Single A", "title": "T1"}),
    ("02.mp3", {"artist": "B Two", "album": "Single B", "title": "T2"}),
], {"artist": "", "album": ""}, singleton=True)
r = decide(u)
assert r is not None and r["status"] == "asis", r
print("5) singleton unit, tags complete -> asis OK")

# 6) MusicGrabber staging paths count as downloader staging too (EPIC 2.1):
#    per-track album variance is by design there as well
u = make_unit("musicgrabber", [
    ("a.flac", {"artist": "The Fratellis", "album": "Eyes Wide, Tongue Tied",
                "title": "Baby Don't You Lie to Me!"}),
    ("b.flac", {"artist": "The Fratellis", "album": "Here We Stand",
                "title": "Mistress Mabel"}),
], {"artist": "", "album": ""})
r = decide(u)
assert r is not None and r["status"] == "asis", r
assert "fetch staging" in r["reason"] or "downloader" in r["reason"], r
print("6) MusicGrabber staging unit -> asis OK (EPIC 2.1)")

# 7) Story 10.3: an artist tag of "Unknown" is NOT an identity — the
#    unit must not slip through the own-tags gate as artist=Unknown
u = make_unit("unknown-artist", [
    ("01.mp3", {"artist": "Unknown", "albumartist": "Unknown",
                "album": "Some Album", "title": "T1"}),
], {"artist": "Some Artist", "album": "Some Album"})
assert decide(u) is None
print("7) unknown artist -> stays review OK (Story 10.3)")

# 4.8: use the real beets exception handler, including its log formatting.
from beets.metadata_plugins import maybe_handle_plugin_error
from musik import asis, cleanup, engine, fetch, ingest, playlists, state
from musik.session import MusikSession

unit = make_unit("new-release", [
    ("01.mp3", {"albumartist": "Anas", "artist": "Anas",
                "album": "Today", "title": "New Song"}),
], {"artist": "Anas", "album": "Today"})
rec = NetworkErrorRecorder()
dec = Decider(rec, 0.25, unit=unit)
empty = SimpleNamespace(candidates=[])
assert dec.decide_album(empty)[0] == "apply-asis"
rec.install()
try:
    for source in ("Discogs", "MusicBrainz"):
        for error in ("timeout", "HTTP 401", "HTTP 429"):
            rec.clear()
            with maybe_handle_plugin_error(SimpleNamespace(data_source=source), "candidates"):
                raise TimeoutError(error)
            for decide_task in (dec.decide_album, dec.decide_item):
                action, result = decide_task(empty)
                assert (action, result["status"]) == ("skip", "network"), result
                assert source in result["reason"] and error in result["reason"]
            assert dec._tier3_check() is None
    candidate = SimpleNamespace(info=SimpleNamespace(data_source="Discogs"), distance=0.01)
    task = SimpleNamespace(candidates=[candidate])
    with patch.object(dec, "_passes_all", return_value=False), \
            patch.object(dec, "_va_like", return_value=True), \
            patch.object(dec, "_va_assess", side_effect=AssertionError("premature VA")):
        assert dec.decide_album(task)[1]["status"] == "network"
    with patch.object(dec, "_passes_all", return_value=True):
        assert dec.decide_album(task)[1]["status"] == "auto"
    rec.clear()
    assert dec.decide_album(empty)[0] == "apply-asis"
finally:
    logging.getLogger("beets").removeHandler(rec)

unit.update(status="network", import_path=unit["path"])
with patch.object(state, "load", return_value={"units": {unit["path"]: unit}}), \
        patch.object(state, "save"), patch.object(engine, "setup_beets"), \
        patch.object(engine, "restrict_sources"), patch.object(engine, "open_library"), \
        patch.object(engine, "trash_unreadable"), patch.object(MusikSession, "run") as run:
    # Stop at cleanup, immediately after each real automatic as-is call.
    from contextlib import ExitStack
    with ExitStack() as stack:
        for module, name in ((scan_mod, "cmd_scan"), (engine, "cmd_import"),
                             (fetch, "prepare_units"), (playlists, "prepare"),
                             (playlists, "snapshot_ids"), (ingest, "_activity"),
                             (ingest, "_mg_playlist_plans"), (ingest, "_fetch_playlist_plans"),
                             (cleanup, "source_boundaries")):
            stack.enter_context(patch.object(module, name, return_value=[], create=True))
        stack.enter_context(patch.object(cleanup, "cmd_cleanup", side_effect=StopIteration))
        job = SimpleNamespace(job_dir=unit["path"], query="")
        for operation, arg in ((fetch._import_job, job), (ingest._ingest_one, unit["path"])):
            try:
                operation(arg)
            except StopIteration:
                pass
            else:
                raise AssertionError("did not reach cleanup")
            assert unit["status"] == "network"
            run.assert_not_called()
    # The mocked manual session must also provide the new beets ID (5.16).
    with patch.object(asis, "latest_id", side_effect=[10, 11]) as latest:
        asis.cmd_asis(only=unit["path"])
        assert latest.call_count == 2
    run.assert_called_once()
    assert unit["status"] == "asis", unit
print("smoke_tier3: all assertions passed")
