# -*- coding: utf-8 -*-
"""Smoke test for `doctor.find_orphans` drop-zone routing (Story 5.2).

Run:  python manual_tests/smoke_doctor_orphans.py
Pure logic: a temp library tree, no beets DB, no network.

Covers: files under the CONFIGURED incoming root (`_incoming/windows`,
`_incoming/musicgrabber`) land in the incoming bucket, not orphans;
the legacy `<library>/unsorted` zone still routes to incoming; a
non-staging file without a DB row is a true orphan; `_trash` is
skipped entirely; non-audio files are ignored; and a custom
`incoming_dir` config (not the `<library>/_incoming` default) is
honored.
"""

import os
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

tmp = tempfile.mkdtemp()
libdir = os.path.join(tmp, "musik")
incoming_default = os.path.join(libdir, "_incoming")
incoming_custom = os.path.join(libdir, "_stage-custom")
for d in (os.path.join(incoming_default, "windows"),
          os.path.join(incoming_default, "musicgrabber", "Singles", "Unknown"),
          os.path.join(libdir, "unsorted"),
          os.path.join(libdir, "_trash", "duplicate"),
          os.path.join(libdir, "Some Artist", "Album")):
    os.makedirs(d)

files = {
    "incoming/mg": os.path.join(incoming_default, "musicgrabber",
                                "Singles", "Unknown", "01 song.mp3"),
    "incoming/win": os.path.join(incoming_default, "windows", "02 track.flac"),
    "legacy": os.path.join(libdir, "unsorted", "03 old.mp3"),
    "orphan": os.path.join(libdir, "Some Artist", "Album", "04 orphan.mp3"),
    "trash": os.path.join(libdir, "_trash", "duplicate", "05 junk.mp3"),
    "notaudio": os.path.join(incoming_default, "windows", "notes.txt"),
}
for f in files.values():
    open(f, "wb").close()

from musik import paths   # noqa: E402

paths._bootstrapped = True   # keep bootstrap away from the real repo
paths.musik_config = lambda: {"incoming_dir": incoming_default}

from musik.doctor import find_orphans   # noqa: E402

failures = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        failures.append(name)


orphans, incoming = find_orphans(libdir, db_paths=set())
norm = os.path.normcase
inc, orph = [norm(p) for p in incoming], [norm(p) for p in orphans]

check("mg staging file -> incoming", norm(files["incoming/mg"]) in inc)
check("windows staging file -> incoming", norm(files["incoming/win"]) in inc)
check("legacy unsorted file -> incoming", norm(files["legacy"]) in inc)
check("incoming count == 3", len(inc) == 3)
check("non-staging file -> true orphan", norm(files["orphan"]) in orph)
check("orphan count == 1", len(orph) == 1)
check("_trash never walked", norm(files["trash"]) not in inc + orph)
check("non-audio ignored", norm(files["notaudio"]) not in inc + orph)

# custom incoming_dir (not the <library>/_incoming default)
paths.musik_config = lambda: {"incoming_dir": incoming_custom}
os.makedirs(os.path.join(incoming_custom, "root"), exist_ok=True)
custom_file = os.path.join(incoming_custom, "root", "09 x.mp3")
open(custom_file, "wb").close()
orphans2, incoming2 = find_orphans(libdir, db_paths=set())
check("custom incoming_dir honored",
      norm(custom_file) in [norm(p) for p in incoming2]
      and norm(custom_file) not in [norm(p) for p in orphans2])

# known DB rows are not reported anywhere
db_paths = {norm(os.path.abspath(files["orphan"]))}
orphans3, incoming3 = find_orphans(libdir, db_paths=db_paths)
check("known DB row -> no orphan", norm(files["orphan"]) not in
      [norm(p) for p in orphans3])

print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'ALL PASS'}")
sys.exit(1 if failures else 0)
