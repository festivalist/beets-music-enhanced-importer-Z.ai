# -*- coding: utf-8 -*-
"""Smoke test for musik/playlists.py pure logic (no beets, no Plex).

Run:  python manual_tests/smoke_playlists.py
Isolates state_dir and the m3u dir into a temp folder.
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

tmp = tempfile.mkdtemp()
st_dir = os.path.join(tmp, "state")
os.makedirs(st_dir)
m3u_dir = os.path.join(tmp, "m3u")
os.makedirs(m3u_dir)

from musik import paths as paths_mod  # noqa: E402

_real_musik_config = paths_mod.musik_config


def fake_cfg():
    cfg = dict(_real_musik_config())
    cfg["state_dir"] = st_dir
    return cfg


paths_mod.musik_config = fake_cfg
import musik.playlists as P  # noqa: E402

# 1) is_playlist_query
tests = [
    ("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M?si=x", True),
    ("https://open.spotify.com/album/abc123", False),
    ("https://open.spotify.com/track/xyz", False),
    ("https://music.youtube.com/playlist?list=PLxyz", True),
    ("https://www.youtube.com/watch?v=abc", False),
    ("https://youtu.be/abc", False),
    ("Rammstein - Deutschland", False),
]
for q, want in tests:
    got = P.is_playlist_query(q)
    assert got == want, (q, got, want)
print("is_playlist_query OK")

# 2) sidecar parsing (EXTINF + rel/abs paths + plain lines)
job_dir = os.path.join(tmp, "fetch-20260921-120000-spotify-BestOf")
os.makedirs(job_dir)
sc = os.path.join(job_dir, "Best of 2026.m3u8")
lines = [
    "#EXTM3U",
    "#EXTINF:214,Rammstein - Deutschland",
    "Rammstein - Deutschland.m4a",
    "#EXTINF:200,Kraftklub - Song fuer mich",
    job_dir.replace("\\", "/") + "/Kraftklub - Song fuer mich.m4a",
    "Plain - No Meta.m4a",
]
with open(sc, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
entries = P._parse_sidecar(sc)
assert entries[0] == {"file": "Rammstein - Deutschland.m4a",
                      "artist": "Rammstein", "title": "Deutschland"}, entries[0]
assert entries[1]["file"] == "Kraftklub - Song fuer mich.m4a"
assert entries[1]["title"] == "Song fuer mich"
assert entries[2]["title"] == "No Meta", entries[2]
print("sidecar parse OK", len(entries))

# 3) matching: remastered suffix + artist anchor + duplicate-title disambiguation
items = [
    {"id": 1, "path": "C:\\Music\\R\\2019 - RAMMSTEIN\\01 Deutschland.m4a",
     "title": "Deutschland", "artist": "Rammstein", "albumartist": "Rammstein"},
    {"id": 2, "path": "C:\\Music\\K\\2012 - Mit K\\04 Song fuer mich (2012 Remaster).m4a",
     "title": "Song fuer mich (2012 Remaster)", "artist": "Kraftklub",
     "albumartist": "Kraftklub"},
    {"id": 3, "path": "C:\\Music\\X\\Singles\\A - Feuer.m4a",
     "title": "Feuer", "artist": "Andreas", "albumartist": "Andreas"},
    {"id": 4, "path": "C:\\Music\\X\\Singles\\B - Feuer.m4a",
     "title": "Feuer", "artist": "Beatrice", "albumartist": "Beatrice"},
]
e1 = {"file": "Rammstein - Deutschland.m4a", "artist": "Rammstein",
      "title": "Deutschland"}
e2 = {"file": "Kraftklub - Song fuer mich.m4a", "artist": "Kraftklub",
      "title": "Song fuer mich"}
e3 = {"file": "Beatrice - Feuer.m4a", "artist": "Beatrice", "title": "Feuer"}
e4 = {"file": "Nirvana - Smells Like Teen Spirit.m4a", "artist": "Nirvana",
      "title": "Smells Like Teen Spirit"}
P._match_entries([e1, e2, e3, e4], items)
assert e1["dest"].endswith("01 Deutschland.m4a"), e1
assert "2012 Remaster" in e2["dest"], e2
assert e3["dest"].endswith("B - Feuer.m4a"), e3   # artist disambiguates
assert e4.get("dest") is None                     # not in the library
print("matching OK")

# 3b) Story 2.9 matcher rules: mid-title variants + featuring credits
e5 = {"file": "l - w.m4a", "artist": "LANNÉ", "title":
      "Winter (The Four Seasons) - Techno Mix"}
i5 = {"id": 5, "path": "C:\\Music\\L\\Winter.m4a", "title":
      "Winter (The Four Seasons) (Extended Techno Mix)", "artist": "LANNÉ",
      "albumartist": "LANNÉ"}
P._match_entries([e5], [i5])
assert (e5.get("dest") or "").endswith("Winter.m4a"), \
    "mid-title variant must match (prefix>=12 + compatible tails)"
e6 = {"file": "c - amor.m4a", "artist": "Charlotte de Witte",
      "title": "Amor (feat. CERES)"}
i6 = {"id": 6, "path": "C:\\Music\\C\\Amor.m4a", "title": "Amor",
      "artist": "Charlotte de Witte feat. CERES",
      "albumartist": "Charlotte de Witte"}
P._match_entries([e6], [i6])
assert (e6.get("dest") or "").endswith("Amor.m4a"), \
    "feat-credit entry must match the canonical core title"
e7 = {"file": "x - y.m4a", "artist": "Someone", "title": "Totalmente Demais"}
i7 = {"id": 7, "path": "C:\\Music\\S\\Amor da minha vida.m4a", "title":
      "Amor da minha vida (feat. Alguem)", "artist": "Someone Else",
      "albumartist": "Someone Else"}
P._match_entries([e7], [i7])
assert e7.get("dest") is None, "unrelated titles must not match"
print("2.9 matcher rules OK (mid-title + feat)")

# 4) state io + m3u write via a fake job
class FakeJob:  # noqa: D401 - minimal FetchJob stand-in
    job_id = "fetch-20260921-120000-spotify-BestOf"
    job_dir = job_dir
    query = "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"


P.m3u_dir = lambda: m3u_dir
# isolate build() from the REAL library (on the Pi it matches
# 'Smells Like Teen Spirit' to the live Nirvana item, leaving
# case 5's rebuild nothing to fill)
def local_file(item):
    item["path"] = os.path.join(tmp, item["path"].replace("\\", "_").replace(":", ""))
    with open(item["path"], "ab"):
        pass


for item in items:
    local_file(item)
P._library_items = lambda: items
spec = {"name": "Best of 2026", "entries": [dict(e1), dict(e2), dict(e4)]}
states = P.build(FakeJob(), [spec], ids_before=set())  # empty diff = all new
assert len(states) == 1
pl = states[0]
have = sum(1 for t in pl["tracks"] if t.get("dest"))
assert have == 2, pl["tracks"]
m3u = os.path.join(m3u_dir, "Best of 2026.m3u")
content = open(m3u, encoding="utf-8").read()
assert content.startswith("#EXTM3U")
assert "01 Deutschland.m4a" in content
assert "Smells" not in content
print("m3u OK ->", m3u)
print(P.summarize(pl))

# A library fallback without a match must preserve the previous export.
empty = dict(spec, entries=[dict(e4, library_only=True)])
assert not P.build(FakeJob(), [empty], ids_before=None)
assert open(m3u, encoding="utf-8").read() == content
assert P._load_state(FakeJob.job_id)["matched"] == 2

# 5) rebuild after '/asis': e4's track now exists -> filled, order kept
items.append({"id": 9, "path": "C:\\Music\\S\\1991 - Nevermind\\01 Smells Like Teen Spirit.m4a",
              "title": "Smells Like Teen Spirit", "artist": "Nirvana",
              "albumartist": "Nirvana"})
local_file(items[-1])
touched = P.rebuild([job_dir])
assert len(touched) == 1, touched
assert all(t.get("dest") for t in touched[0]["tracks"]), touched[0]["tracks"]
content = open(m3u, encoding="utf-8").read()
assert "Nevermind" in content
print("rebuild OK:", P.summarize(touched[0]))

# 6) filename safety (umlauts kept, path chars dropped)
assert P._safe_filename('Best: "Hits"/2026?') == "Best Hits2026"
assert P._safe_filename("AE OE UE - Foen") == "AE OE UE - Foen"
print("filename safety OK")

# 7) yt-dlp order extraction (pure part): name match, loose match,
#    tag-title match, skipped unavailable entry, leftovers appended
info = {
    "_type": "playlist",
    "title": "Cursum Perficio (2026)",
    "entries": [
        {"title": "Persistence of Memory", "channel": "Anthrax"},
        {"title": "The Long Goodbye", "channel": "Anthrax"},   # loose match
        {"title": "Gone (Official Video)", "channel": "Anthrax"},  # tag match
        {"title": "Unavailable Song", "channel": "Anthrax"},   # no file
    ],
}
# platform-neutral fixture paths: os.path.basename must split them on
# BOTH Windows and Linux (hardcoded backslashes broke the test on the Pi)
dl_dir = os.path.join(tmp, "dl")
files = [
    os.path.join(dl_dir, "The Long Goodbye (Official Audio).m4a"),  # loose
    os.path.join(dl_dir, "Persistence of Memory.m4a"),               # exact
    os.path.join(dl_dir, "03 It's For The Kids.m4a"),                # leftover
    os.path.join(dl_dir, "track4.m4a"),                              # via tag
]
tags = {
    "track4.m4a": {"file": "track4.m4a", "artist": "Anthrax", "title": "Gone"},
}
got = P._order_from_info(info, files, tags)
assert got is not None
name, ordered = got
assert name == "Cursum Perficio (2026)"
assert [o["file"] for o in ordered] == [
    "Persistence of Memory.m4a",
    "The Long Goodbye (Official Audio).m4a",
    "track4.m4a",
    "03 It's For The Kids.m4a",          # leftover appended at the end
]
assert ordered[2]["title"] == "Gone"     # tag title preferred
print("yt-dlp order matching OK")


# 8) prepare(): youtube job uses yt-dlp order; mtime fallback otherwise
class FakeYTJob:
    job_id = "fetch-20260922-090000-youtube-Anthrax"
    job_dir = os.path.join(tmp, "fetch-20260922-090000-youtube-Anthrax")
    query = "https://www.youtube.com/playlist?list=PLxyz"
    kind = "youtube"
    files = ["f3.m4a", "f1.m4a", "f2.m4a"]


os.makedirs(FakeYTJob.job_dir, exist_ok=True)  # no sidecar inside
from unittest.mock import patch

empty = FakeYTJob()
empty.files = []
source = {"title": "Library", "entries": [
    {"title": "One", "channel": "Band", "id": "a"},
    {"title": "Two", "channel": "Band", "id": "b"}]}
with patch.object(P, "_music_info", return_value=source):
    entries = P.prepare(empty)[0]["entries"]
assert [e["title"] for e in entries] == ["One", "Two"]
P._match_entries(entries, [
    {"artist": "Other", "title": "One", "id": 1, "path": "wrong"},
    {"artist": "Band", "title": "Two", "id": 2, "path": "right"}])
assert [e.get("dest") for e in entries] == [None, "right"]
mixed = P._order_from_info(source, ["Two.m4a"], {})[1]
assert [e["file"] for e in mixed] == ["youtube:a", "Two.m4a"]
log = os.path.join(tmp, "somedl.log")
with open(log, "w", encoding="utf-8") as fh:
    fh.write("  Downloaded successfully:  2/2 New Artist - One\nVersion\n")
files = ["New Artist - One Version.m4a"]
positions = P._download_positions(log, files, 2)
assert positions == {2: files[0]}
assert not P._download_positions(log, files, 3)
mixed = P._order_from_info(source, files, {}, positions)[1]
assert [e["file"] for e in mixed] == ["youtube:a", files[0]]
# real _tag_entries is safe on missing files (tag_of swallows errors)
P._youtube_order = lambda job: ("Echte Reihenfolge", [
    {"file": "f2.m4a", "artist": "A", "title": "T2"},
    {"file": "f1.m4a", "artist": "A", "title": "T1"},
])
specs = P.prepare(FakeYTJob)
assert specs and specs[0]["name"] == "Echte Reihenfolge"
assert [e["file"] for e in specs[0]["entries"]] == ["f2.m4a", "f1.m4a"]
print("prepare (yt order) OK")

# mtime fallback: older mtime first, not alphabetical
P._youtube_order = lambda job: None
real = []
for i, (nm, age) in enumerate((("b.m4a", 300), ("a.m4a", 200), ("c.m4a", 100))):
    pth = os.path.join(FakeYTJob.job_dir, nm)
    with open(pth, "w") as fh:
        fh.write("x")
    os.utime(pth, (age, age))
    real.append(pth)
FakeYTJob.files = real
specs = P.prepare(FakeYTJob)
assert [e["file"] for e in specs[0]["entries"]] == ["c.m4a", "a.m4a", "b.m4a"]
assert specs[0]["name"] == FakeYTJob.job_id.split("-", 3)[3]
print("prepare (mtime fallback) OK")
# 9) Story 2.2: MusicGrabber playlist dir — m3u gives name+order,
#    without m3u the tags in alphabetical order are the fallback
mg_dir = os.path.join(tmp, "musicgrabber", "Playlists", "Sommer 2026")
os.makedirs(mg_dir)
with open(os.path.join(mg_dir, "Zedd - Candy.m4a"), "w") as fh:
    fh.write("x")
with open(os.path.join(mg_dir, "Ava - Sunrise.m4a"), "w") as fh:
    fh.write("x")
with open(os.path.join(mg_dir, "Sommer 2026.m3u"), "w", encoding="utf-8") as fh:
    fh.write("#EXTM3U\n"
             "#EXTINF:200,Ava - Sunrise\n"
             "Ava - Sunrise.m4a\n"
             "#EXTINF:190,Zedd - Candy\n"
             "Zedd - Candy.m4a\n")
got = P.prepare_mg(mg_dir)
assert got is not None
name, spec = got
assert name == "Sommer 2026"
assert [e["title"] for e in spec["entries"]] == ["Sunrise", "Candy"], spec
print("prepare_mg (m3u order) OK")

class FakeMGJob:
    job_id = "mg-Sommer 2026"
    job_dir = mg_dir
    query = ""


states = P.build(FakeMGJob(), [spec], ids_before=set())
assert len(states) == 1 and states[0]["name"] == "Sommer 2026"
assert states[0]["job_dir"] == mg_dir, states[0]  # rebuild() keyed on this
print("prepare_mg build OK:", P.summarize(states[0]))

mg2 = os.path.join(tmp, "musicgrabber", "Playlists", "Ohne M3U")
os.makedirs(mg2)
for nm in ("B - Zwei.m4a", "A - Eins.m4a"):
    with open(os.path.join(mg2, nm), "w") as fh:
        fh.write("x")
got2 = P.prepare_mg(mg2)
assert got2[0] == "Ohne M3U"
assert [e["file"] for e in got2[1]["entries"]] == ["A - Eins.m4a", "B - Zwei.m4a"]
print("prepare_mg (alphabetical fallback) OK")

print("ALL SMOKE TESTS PASSED")
