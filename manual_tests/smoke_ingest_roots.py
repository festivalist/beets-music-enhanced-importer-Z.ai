# -*- coding: utf-8 -*-
"""Smoke test for configurable ingest roots (musik/ingest.py, Story 7.8).

Run:  python manual_tests/smoke_ingest_roots.py
Pure logic: beets config is set in-process, _ingest_one and the MG
layout healing are monkeypatched — no library, no network.

Covers: default root when the config key is unset (backward compat),
config list honored and normalized, ad-hoc --root override (exactly one
root, never auto-created), configured roots auto-created, iteration
order preserved.

Story 10.4 (2026-11-16): confuse's ConfigView hat in der beets-2.14-
Kette KEIN __delitem__ — der alte Trick „Key löschen, um 'nicht
gesetzt' zu simulieren" scheiterte lautlos (AttributeError im try/except)
und ließ den REALen Config-Wert in den Default-Fall leaken (jede
Maschine, deren config.yaml den Key trägt — live nur der Pi). Der Fix
emuliert Unset stattdessen über eine LEERE Liste: _configured_roots'
Produktionszweig `if not roots:` ist für fehlenden UND leeren Key
identisch, und setitem funktioniert zuverlässig.
"""

import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

tmp = tempfile.mkdtemp()

from musik import ingest as ingest_mod   # noqa: E402
from musik import plex as plex_mod   # noqa: E402

# Story 5.6: cmd_ingest ends in the Plex hook — "no Plex" in this smoke
# means the hook sees no configuration (no request, no marker on disk)
plex_mod.plex_config = lambda: None

from beets import config as beets_config   # noqa: E402


def set_roots(v) -> None:
    # v is None = "unwirksam/abwesend" emulieren (leere Liste — NICHT
    # del: confuse hat kein __delitem__, siehe Story 10.4 oben).
    beets_config["musik"]["ingest"]["roots"] = [] if v is None else v


# 1) config key unset/empty -> default MG staging root (normpath'd)
set_roots(None)
roots = ingest_mod._configured_roots()
assert len(roots) == 1 and roots[0].endswith(os.sep + "musicgrabber"), roots
print("1) default root without config key OK:", roots[0])

# 2) config list honored, normalized, blanks dropped
set_roots(["/data/staging/mg ", "", "C:\\drop\\windows"])
roots = ingest_mod._configured_roots()
assert len(roots) == 2, roots
assert roots[0] == os.path.normpath("/data/staging/mg"), roots
assert roots[1] == os.path.normpath("C:\\drop\\windows"), roots
print("2) configured roots honored + normalized OK")

# 3) single string instead of list is tolerated
set_roots("/only/one")
roots = ingest_mod._configured_roots()
assert roots == [os.path.normpath("/only/one")], roots
print("3) single-string config tolerated OK")
set_roots(None)

# 4) cmd_ingest iteration: patched _ingest_one sees configured roots in
#    order; configured roots get created; ad-hoc --root is NOT created
seen = []


def fake_ingest_one(root: str, ids_before=None):
    seen.append(root)
    return []                 # 14.5: the root's playlist plans


def fake_layout() -> None:
    seen.append("<layout>")


ingest_mod._ingest_one = fake_ingest_one
# 14.5: the playlist/watchlist phase moved out of _ingest_one into
# cmd_ingest — isolate it exactly like the import chain (no library, no
# Plex, no MusicGrabber in this smoke)
from musik import playlists as pl_mod   # noqa: E402

ingest_mod._watchlist_playlist_plans = lambda root, ids=None, active_names=None: []
pl_mod.snapshot_ids = lambda: set()
pl_mod.repath = lambda **kw: []
pl_mod.upload = lambda states: []
from musik import musicgrabber as mg_mod   # noqa: E402

mg_mod.ensure_staging_layout = fake_layout


def fake_ignore() -> list[str]:
    # 5.4: the layout step also keeps <library>/.plexignore complete
    seen.append("<plexignore>")
    return []


plex_mod.ensure_plexignore = fake_ignore

drop_a = os.path.join(tmp, "drop-a")
drop_b = os.path.join(tmp, "drop-b")
set_roots([drop_a, drop_b])
seen.clear()
assert ingest_mod.cmd_ingest() == 0
assert seen[:3] == [drop_a, drop_b, "<layout>"] and seen[3] == "<plexignore>", seen
assert os.path.isdir(drop_a) and os.path.isdir(drop_b), "dropzones not created"
print("4) cmd_ingest iterates configured roots, creates dropzones OK")

adhoc = os.path.join(tmp, "ad-hoc", "sub")
seen.clear()
assert ingest_mod.cmd_ingest(root=adhoc) == 0
assert seen == [adhoc, "<layout>", "<plexignore>"], seen
assert not os.path.exists(os.path.join(tmp, "ad-hoc")), "ad-hoc root must not be auto-created"
print("5) ad-hoc --root: exactly one root, never auto-created OK")

shutil.rmtree(tmp, ignore_errors=True)
print("smoke_ingest_roots: all assertions passed")
