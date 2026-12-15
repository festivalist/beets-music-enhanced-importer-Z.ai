# -*- coding: utf-8 -*-
"""Smoke test for EPIC 14.7: the Plex section audit (musik/plex.py +
musik/doctor.py). A library section whose location encloses the music
library makes Plex walk the whole music tree on every scheduled scan and
on every beets-DB write it sees (live 15.12.: section "Filme" rooted at
the disk -> one CPU core permanently + 10 MB log/min).

Run:  python manual_tests/smoke_plex_sections.py
No network: requests.get is patched with canned /library/sections XML.
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

tmp = tempfile.mkdtemp(prefix="smoke-plexsec-")
from musik import doctor as D  # noqa: E402
from musik import plex as P  # noqa: E402

CFG = {"url": "http://plex:32400", "token": "x"}
DISK = os.path.join(tmp, "srv", "disk")
LIB = os.path.join(DISK, "Musik")
XML = f"""<MediaContainer size="3" allowSync="0" title1="Plex Library">
<Directory key="1" type="movie" title="Filme" agent="tv.plex.agents.movie"
            scanner="Plex Movie" language="de-DE">
<Location id="1" path="{DISK}"/>
</Directory>
<Directory key="2" type="show" title="Serien" agent="tv.plex.agents.series">
<Location id="3" path="{os.path.join(DISK, 'Serien2')}"/>
</Directory>
<Directory key="4" type="artist" title="Musik" agent="tv.plex.agents.music" scanner="Plex Music">
<Location id="6" path="{LIB}"/>
</Directory>
</MediaContainer>
"""


class FakeResponse:
    status_code = 200
    text = XML

    def raise_for_status(self):
        pass


P.requests.get = lambda url, headers=None, timeout=None, **kw: FakeResponse()

# 1) parsing: every section with its type + locations; music-only view kept
allsec = P.all_sections(CFG)
assert [(s["id"], s["type"], s["locations"]) for s in allsec] == [
    ("1", "movie", [DISK]), ("2", "show", [os.path.join(DISK, "Serien2")]),
    ("4", "artist", [LIB])], allsec
assert [(s["id"], s["title"]) for s in P._sections(CFG)] == [("4", "Musik")], \
    "refresh/upload targets stay music-only"
print("1) section parsing (id/type/locations) OK")

# 2) the live finding: a non-music section over the library root
found = P.overlapping_sections(allsec, LIB)
assert len(found) == 1, found
f = found[0]
assert f["section"] == "Filme" and f["type"] == "movie" and f["location"] == DISK, f
assert "walk" in f["reason"]
print("2) non-music section enclosing the library is reported OK")

# 3) clean layout (the fix): nothing to report
clean = [dict(s) for s in allsec]
clean[0]["locations"] = [os.path.join(DISK, "Filme")]
assert P.overlapping_sections(clean, LIB) == []
print("3) bounded locations: no finding OK")

# 4) a music section ABOVE the library root indexes staging + trash
above = [{"id": "9", "title": "Alles", "type": "artist", "locations": [DISK]}]
out = P.overlapping_sections(above, LIB)
assert len(out) == 1 and "_incoming" in out[0]["reason"], out
# ... while exactly the library root is the intended music location
assert P.overlapping_sections([{"id": "9", "title": "Musik", "type": "artist",
                                "locations": [LIB]}], LIB) == []
print("4) music section above the library root is reported OK")

# 5) siblings and children of the library are fine (no false positives)
ok = [
    {"id": "1", "title": "Serien", "type": "show", "locations": [os.path.join(DISK, "Serien2")]},
    {"id": "5", "title": "Konzerte", "type": "movie",
     "locations": [os.path.join(LIB, "_incoming", "konzerte")]},
    {"id": "6", "title": "Ohne Ort", "type": "movie", "locations": []},
]
assert P.overlapping_sections(ok, LIB) == []
print("5) siblings/children/empty locations: no finding OK")

# 6) doctor wiring: table row + listing with the fix hint, n/a without Plex
row, listing = D.plex_section_lines(found, LIB)
assert "enclosing the library | 1" in row, row
assert any("Filme" in ln and DISK in ln for ln in listing), listing
assert any("edit the library" in ln for ln in listing), listing
assert D.plex_section_lines([], LIB) == (
    "| plex sections enclosing the library | 0 |", [])
assert D.plex_section_lines(None, LIB) == (
    "| plex sections enclosing the library "
    "| n/a (plex not configured or unreachable) |", [])
print("6) doctor table row + listing OK")

# 7) enclosure: existing paths, lexical fallback for missing ones, and a
#    SYMLINKED library root (the live layout: /mnt/music -> disk/Musik) —
#    walking up the link's own path would end in /mnt and miss the disk
gone = os.path.join(tmp, "gone")
assert P._encloses(os.path.join(gone, "lib"), gone)
assert not P._encloses(os.path.join(tmp, "gone-2"), gone)
assert P._encloses(LIB, DISK) and not P._encloses(DISK, LIB)
link = os.path.join(tmp, "mnt", "music")
try:
    os.makedirs(os.path.dirname(link), exist_ok=True)
    os.symlink(LIB, link, target_is_directory=True)
except (OSError, NotImplementedError) as e:
    print(f"   (symlink case skipped on this machine: {type(e).__name__})")
else:
    assert P._encloses(link, DISK), "library root given as a symlink"
    via_link = [{"id": "1", "title": "Filme", "type": "movie",
                 "locations": [DISK]}]
    assert len(P.overlapping_sections(via_link, link)) == 1
    assert not P._encloses(os.path.join(tmp, "mnt"), DISK)   # /mnt is outside
print("7) _encloses: nested, lexical fallback, symlinked root OK")

# 8) unreachable Plex -> None, with the short gate timeout (doctor --quick)
import requests  # noqa: E402

SEEN = {}


def boom(url, headers=None, timeout=None, **kw):
    SEEN["timeout"] = timeout
    raise requests.ConnectionError("down")


P.requests.get = boom
P.plex_config = lambda: CFG
assert D.plex_section_findings(LIB) is None
assert SEEN["timeout"] == D.PLEX_AUDIT_TIMEOUT, SEEN
print("8) Plex unreachable -> n/a, doctor stays silent, gate timeout short OK")

print("ALL SMOKE TESTS PASSED")
