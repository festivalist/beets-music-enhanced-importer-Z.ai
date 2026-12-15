# -*- coding: utf-8 -*-
"""Smoke test for Story 5.4: the music section must not index the
library's system folders (staging, quarantine, tool backups).

Before 5.4 the music section stood on the library root and indexed
everything under it — live on 15.12.2026 a third of what Plexamp listed
was trashed or staged material. `musik` owns `<library>/.plexignore`:
written whenever a layout is ensured (ingest run, `doctor --fix`),
idempotent, never dropping a line the owner added; `musik doctor`
reports missing patterns.

Run:  python manual_tests/smoke_plex_ignore.py
No network: config and library root are variables, the library is a
temp dir.
"""

import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

tmp = tempfile.mkdtemp(prefix="smoke-plexignore-")
LIB = os.path.join(tmp, "Music")
os.makedirs(LIB)
from musik import doctor as D  # noqa: E402
from musik import paths as paths_mod  # noqa: E402
from musik import plex as P  # noqa: E402

CFG = {"directory": LIB,
       "musik": {"state_dir": os.path.join(tmp, "state"),
                 "reports_dir": os.path.join(tmp, "reports"),
                 "trash_dir": os.path.join(LIB, "_trash"),
                 "incoming_dir": os.path.join(LIB, "_incoming"),
                 "backup_dir": os.path.join(LIB, "_backups"),
                 "plex": {"url": "http://plex:32400", "token": "T", "section": "Musik"}}}
paths_mod._config_data = lambda: CFG
IGNORE = os.path.join(LIB, ".plexignore")
PATTERNS = ["_trash/*", "_incoming/*", "_backups/*"]


def read():
    with open(IGNORE, encoding="utf-8") as fh:
        return fh.read()


def lines():
    return [ln for ln in read().splitlines() if ln.strip() and not ln.startswith("#")]


# 1) Plex not configured -> nothing is missing, nothing is written
no_plex = {**CFG, "musik": {k: v for k, v in CFG["musik"].items() if k != "plex"}}
paths_mod._config_data = lambda: no_plex
assert P.plexignore_missing() == [] and P.ensure_plexignore() == []
assert not os.path.exists(IGNORE), "no Plex -> no file in the library root"
assert D.plex_ignore_findings() is None
paths_mod._config_data = lambda: CFG
print("1) Plex not configured -> silent OK")

# 2) patterns follow the configured system folders inside the library
assert P.plexignore_patterns() == PATTERNS, P.plexignore_patterns()
assert not os.path.exists(LIB + "/_trash"), "looking up a folder never creates it"
# a staging/quarantine folder on another disk is nothing Plex sees here;
# one nested deeper keeps its relative path
other = {**CFG, "musik": {**CFG["musik"],
                          "trash_dir": os.path.join(tmp, "elsewhere", "trash"),
                          "backup_dir": os.path.join(LIB, "_system", "backups")}}
paths_mod._config_data = lambda: other
assert P.plexignore_patterns() == ["_incoming/*", "_system/backups/*"], \
    P.plexignore_patterns()
# the library root itself can never end up in the file
bad = {**CFG, "musik": {**CFG["musik"], "trash_dir": LIB}}
paths_mod._config_data = lambda: bad
assert P.plexignore_patterns() == ["_incoming/*", "_backups/*"], P.plexignore_patterns()
# Windows: a folder on another DRIVE has no relative path (relpath raises
# ValueError) — that must mean "outside", never a crash in the ingest tail
real_relpath = os.path.relpath
os.path.relpath = lambda a, b: (_ for _ in ()).throw(ValueError("path is on mount 'D:'"))
try:
    assert P.plexignore_patterns() == []
finally:
    os.path.relpath = real_relpath
paths_mod._config_data = lambda: CFG
print("2) patterns derive from the configured folders OK")

# 3) missing file -> written with header + patterns, idempotent
assert P.plexignore_missing() == PATTERNS
assert P.ensure_plexignore() == PATTERNS
text = read()
assert text.startswith("# "), "header comment first"
assert lines() == PATTERNS, lines()
assert P.has_pending_refresh(), "a changed .plexignore must reach Plex"
assert P.ensure_plexignore() == [] and P.plexignore_missing() == []
assert read() == text, "second run must not touch the file"
assert P.has_pending_refresh(), "the marker stays until a scan went through"
print("3) missing .plexignore -> written once, idempotent OK")

# 3b) writing patterns changes what Plex lists without a DB write — the
#     scan is recorded as pending (catched up by the run's hook without
#     waiting), and only when something was really written
os.remove(IGNORE)
P._clear_pending()
assert P.ensure_plexignore() == PATTERNS
assert P.has_pending_refresh(), "a changed .plexignore must reach Plex"
note = open(P._pending_file(), encoding="utf-8").read()
assert "_trash/*" in note and ".plexignore" in note, note
assert P.ensure_plexignore() == [] and P.has_pending_refresh(), "no rewrite, marker stays"
P._clear_pending()
print("3b) changed .plexignore -> pending scan OK")

# 4) the owner's own lines stay; only what is missing gets appended
with open(IGNORE, "w", encoding="utf-8") as fh:
    fh.write("# meine Regeln\n_Diverse/*\n_trash/*\n")
assert P.plexignore_missing() == ["_incoming/*", "_backups/*"]
assert P.ensure_plexignore() == ["_incoming/*", "_backups/*"]
assert lines() == ["_Diverse/*", "_trash/*", "_incoming/*", "_backups/*"], lines()
assert D.plex_ignore_findings() == []
os.remove(IGNORE)
print("4) owner lines survive, missing patterns appended OK")

# 5) doctor: table row + listing with the fix, n/a without Plex; a missing
#    file and an incomplete one read differently
missing = D.plex_ignore_findings()
assert missing == PATTERNS, missing
row, listing = D.plex_ignore_lines(missing)
assert row == "| plex ignore file (.plexignore) | 3 pattern(s) missing |", row
assert listing and "no `.plexignore`" in listing[3] and "musik doctor --fix" in listing[-1], listing
with open(IGNORE, "w", encoding="utf-8") as fh:
    fh.write("_trash/*\n")
assert D.plex_ignore_findings() == ["_incoming/*", "_backups/*"]
row, listing = D.plex_ignore_lines(["_incoming/*", "_backups/*"])
assert row == "| plex ignore file (.plexignore) | 2 pattern(s) missing |", row
assert "does not carry: `_incoming/*`, `_backups/*`" in listing[3], listing
os.remove(IGNORE)
row, listing = D.plex_ignore_lines([])
assert row == "| plex ignore file (.plexignore) | 0 pattern(s) missing |" and listing == []
assert D.plex_ignore_lines(None) == (
    "| plex ignore file (.plexignore) | n/a (plex not configured) |", [])
print("5) doctor row + listing OK")

# 5b) a file the owner saved in another encoding (Notepad ANSI) must
#     neither crash the ingest nor lose a byte when it is extended
with open(IGNORE, "wb") as fh:
    fh.write(b"# K\xfcnstler-Kommentar\r\n_Diverse/*\r\n")
assert P.plexignore_missing() == PATTERNS
assert P.ensure_plexignore() == PATTERNS
raw = open(IGNORE, "rb").read()
assert raw.startswith(b"# K\xfcnstler-Kommentar\r\n_Diverse/*\r\n_trash/*\r\n"), raw
os.remove(IGNORE)
print("5b) non-UTF-8 owner file survives byte for byte OK")

# 5c) a quarantine folder that is a LINK to another disk still sits in
#     the tree Plex walks — it needs its pattern like any other (the
#     link is simulated: Windows without the symlink privilege)
real_realpath = os.path.realpath
os.path.realpath = lambda p, **kw: (os.path.join(tmp, "elsewhere") if os.path.basename(p) == "_trash"
                                   else real_realpath(p, **kw))
try:
    assert P.plexignore_patterns() == PATTERNS, P.plexignore_patterns()
finally:
    os.path.realpath = real_realpath
print("5c) linked system folder keeps its pattern OK")

# 6) an unwritable library root is reported, never an ingest crash
P.library_root = lambda: os.path.join(tmp, "nope", "deep")
assert P.ensure_plexignore() == []
del P.library_root
print("6) unwritable library -> warning, no exception OK")

# 7) the lookups behind the patterns never create a folder; the classic
#    accessors still do
from musik import backup as B  # noqa: E402

assert os.path.normcase(B.backup_path()) == os.path.normcase(os.path.join(LIB, "_backups"))
assert not os.path.exists(os.path.join(LIB, "_backups")), "backup_path() never creates"
assert os.path.isdir(B.backup_dir()), "backup_dir() still creates it"
print("7) pure lookups do not create, accessors still do OK")

shutil.rmtree(tmp, ignore_errors=True)
print("ALL PLEX IGNORE SMOKE TESTS PASSED")
