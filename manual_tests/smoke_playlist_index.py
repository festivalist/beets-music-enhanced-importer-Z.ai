# -*- coding: utf-8 -*-
"""Smoke test for EPIC 14.6: lossless candidate index (_ItemIndex) and the
per-process library snapshot cache in musik/playlists.py.

Run:  python manual_tests/smoke_playlist_index.py
No beets, no network. Two parts:
1) Differential test — the indexed _match_entries must return exactly what
   an exhaustive search returns, for seeded random entries/items
   (remasters, typos, featuring credits, short titles, empty artists).
2) The snapshot cache loads the library once per DB state; the dead-file
   filter is applied on every call; an unknown token caches nothing.
"""

import json
import os
import random
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

tmp = tempfile.mkdtemp(prefix="smoke-plidx-")
st_dir = os.path.join(tmp, "state")
os.makedirs(st_dir)

from musik import paths as paths_mod  # noqa: E402

_real_musik_config = paths_mod.musik_config


def fake_cfg():
    cfg = dict(_real_musik_config())
    cfg["state_dir"] = st_dir
    return cfg


paths_mod.musik_config = fake_cfg
import musik.playlists as P  # noqa: E402


# --------------------------------------------------------------------------
# 1) identity, ambiguity and differential test against a full scan
# --------------------------------------------------------------------------

def track(i, artist, title="Quartz"):
    return dict(id=i, artist=artist, title=title, path=os.path.join(tmp, f"{i}.flac"))


def check(artist, items, expected, title="Quartz"):
    for order in (items, items[::-1]):
        entry = dict(artist=artist, title=title)
        P._match_entries([entry], order)
        assert entry.get("item_id") == expected, (entry, order, expected)


alpha, beta = track(1, "Alpha"), track(2, "Beta")
check("Beta", [alpha], None)
check("Beta", [alpha, beta], 2)
check("Beta", [track(3, "Betamax")], None)
check("Artist A", [track(3, "Artist B")], None)
check("AB", [track(3, "A & B")], None)
check("Beta", [track(3, "Alpha feat. Beta")], 3)
check("Beta & Alpha", [beta], 2)
check("Beta feat. Alpha", [track(3, "Beta feat. Gamma")], None)
check("東京", [track(3, "京都")], None)
check("", [alpha], 1)
check("", [alpha, beta], None)
check("Beta", [beta, track(3, "Beta")], None)
check("Beta", [track(3, "Beta", "Quartz (Live)")], None)
check("Beta", [track(3, "Beta", "Quartz (Dub Remix)")], None, "Quartz (Radio Edit)")
check("Beta", [track(3, "Beta", "Quartz (2011 Remaster)"), beta], 2)
check("Beta", [beta, track(3, "Beta", "Quartz (Live)")], 3, "Quartz (Live)")

job = SimpleNamespace(job_id="test", job_dir=tmp, query="")
spec = dict(name="Repeated", entries=[
    dict(file=artist, artist=artist, title="Quartz") for artist in ("Beta", "Alpha", "Beta")
])
remaster = track(3, "Beta", "Quartz (2011 Remaster)")
for library in ([alpha, remaster, beta], [beta, remaster, alpha]):
    for old in ({1}, {2}):
        for item in library:
            with open(item["path"], "ab"):
                pass

        with patch.object(P, "_library_items", return_value=library), patch.object(P, "_load_state", return_value=None), \
                patch.object(P, "_save_state"), patch.object(P, "library_token", return_value="test"), \
                patch.object(P, "m3u_dir", return_value=tmp):
            pl, = P.build(job, [spec], ids_before=old)
            assert [t.get("item_id") for t in pl["tracks"]] == [2, 1, 2], pl
            with open(pl["m3u"], encoding="utf-8") as fh:
                paths = [line.strip() for line in fh if not line.startswith("#")]
            assert paths == [beta["path"], alpha["path"], beta["path"]], paths


def reference_match(entries, items):
    for entry in entries:
        scores = [P._score(entry, item) for item in items]
        best = max(scores, default=0)
        if best >= 3 and scores.count(best) == 1:
            item = items[scores.index(best)]
            entry["dest"] = item["path"]
            entry["item_id"] = item["id"]
        else:
            entry["dest"] = None
            entry.pop("item_id", None)


WORDS = ["Winter", "Amor", "Believe", "Love", "Feuer", "Deutschland",
         "Song", "Noise", "Street", "Spirits", "Limits", "Control"]
SUFFIX = ["", "", " (2011 Remaster)", " Remastered", " (Extended Techno Mix)",
          " - Techno Mix", " (feat. CERES)", " (Radio Edit)", " 2010",
          " - Remastered 2011"]
ARTISTS = ["Rammstein", "Someone", "Someone Else", "Charlotte de Witte",
           "Charlotte de Witte feat. CERES", "Kraftklub", "The Band",
           "Band", ""]


def _title(rnd):
    r = rnd.random()
    if r < 0.04:
        return ""
    if r < 0.10:
        return rnd.choice(["X", "1999", "AB", "Io", "O", "7"])
    t = " ".join(rnd.sample(WORDS, rnd.randint(1, 3))) + rnd.choice(SUFFIX)
    if rnd.random() < 0.15 and len(t) > 4:
        i = rnd.randrange(len(t))              # typo: drop a letter
        t = t[:i] + t[i + 1:]
    if rnd.random() < 0.1:
        t = t.upper()
    return t


def _case(rnd, n_items, n_entries):
    items = []
    for i in range(n_items):
        artist = rnd.choice(ARTISTS)
        items.append({
            "id": i + 1,
            "path": os.path.join(tmp, f"lib-{i}.m4a"),
            "title": _title(rnd),
            "artist": artist,
            "albumartist": rnd.choice(ARTISTS) if rnd.random() < 0.3 else artist,
        })
    entries = [{"file": f"{rnd.choice(ARTISTS)} - {i}",
                "artist": rnd.choice(ARTISTS),
                "title": _title(rnd)} for i in range(n_entries)]
    # Independent random pairs mostly contradict each other. Include a
    # real library title alongside those negatives in every case.
    sample = rnd.choice(items)
    entries.append(dict(file="known", artist=sample["artist"], title=sample["title"]))
    return entries, items


rnd = random.Random(1414)
cases = matched = 0
for _ in range(600):
    entries, items = _case(rnd, rnd.randint(1, 70), rnd.randint(1, 12))
    want, got = [dict(e) for e in entries], [dict(e) for e in entries]
    reference_match(want, items)
    P._match_entries(got, items)
    key = lambda es: [(e.get("dest"), e.get("item_id")) for e in es]  # noqa: E731
    assert key(got) == key(want), (cases, entries, key(want), key(got))
    cases += 1
    matched += sum(1 for e in got if e.get("dest"))
assert matched > 500, "generator must produce real matches to be meaningful"
print(f"1) differential: {cases} seeded cases, {matched} matches — "
      "indexed == full scan OK")

# explicit edge: a short entry title (<4 chars) falls back to the full scan
items = [{"id": 1, "path": os.path.join(tmp, "x.m4a"), "title": "1999",
          "artist": "Prince", "albumartist": "Prince"}]
e = {"file": "Prince - 1999", "artist": "Prince", "title": "1999"}
P._match_entries([e], items)
assert e.get("dest") == items[0]["path"], e
e2 = {"file": "Prince - 199", "artist": "Prince", "title": "199"}
P._match_entries([e2], items)
assert e2.get("dest") == items[0]["path"], e2     # substring + exact artist
e3 = {"file": "x", "artist": "Prince", "title": ""}
P._match_entries([e3], items)
assert e3.get("dest") is None
print("2) short/empty entry titles OK")

# cost: the index must keep _score calls far below entries x items
calls = {"n": 0}
_real_score = P._score


def counting_score(entry, item):
    calls["n"] += 1
    return _real_score(entry, item)


P._score = counting_score
# realistic spread (one bucket per artist — a 9-artist library would make
# every artist bucket hold a fifth of the library)
N_ART = 2000
# and ~400 distinct title openings (12 words would put a 12th of the
# library into every prefix bucket — real libraries are long-tailed)
BIG_WORDS = ["".join(random.Random(w).choices(
                  "abcdefghijklmnopqrstuvwxyz",
                  k=random.Random(w).randint(3, 8))) for w in range(400)]
big_items = []
for i in range(20000):
    t = " ".join(random.Random(i).sample(BIG_WORDS, 2)) + random.Random(i).choice(SUFFIX)
    big_items.append({"id": i, "path": os.path.join(tmp, f"big-{i}.m4a"),
                      "title": t, "artist": f"Artist {i % N_ART}",
                      "albumartist": f"Artist {i % N_ART}"})
big_entries = [{"file": f"Artist {i} - {i}", "artist": f"Artist {i}",
                "title": " ".join(random.Random(10_000 + i).sample(BIG_WORDS, 2))}
               for i in range(16)]
P._match_entries(big_entries, big_items)
full = len(big_entries) * len(big_items)
P._score = _real_score
assert calls["n"] < full * 0.02, (calls["n"], full)
print(f"3) cost: {calls['n']} _score calls instead of {full} "
      f"({100.0 * calls['n'] / full:.2f} %) OK")

# --------------------------------------------------------------------------
# 2) library snapshot cache
# --------------------------------------------------------------------------


class FakeItem:
    def __init__(self, i, path):
        self.id, self.path = i, os.fsencode(path)
        self.title, self.artist, self.albumartist = f"T{i}", "A", "A"


class FakeConn:
    """beets' connection helper: rows come back indexable."""

    def __init__(self, lib):
        self.lib = lib

    def execute(self, sql):
        assert sql == "select id from items", sql
        FakeLib.statements += 1        # class-level, like loads (fresh instance per call)
        return [(i,) for i in range(len(FILES))]


class FakeLib:
    loads = 0          # ORM row loads (the expensive path)
    statements = 0     # raw SQL statements

    def _connection(self):
        return FakeConn(self)

    def items(self):
        FakeLib.loads += 1
        return [FakeItem(i, p) for i, p in enumerate(FILES)]


FILES = [os.path.join(tmp, f"snap-{i}.m4a") for i in range(3)]
for p in FILES:
    with open(p, "w") as fh:
        fh.write("x")
# the token is a STRING (it travels through the playlist-state JSON) and
# moves with every write
_db = os.path.join(tmp, "fake.db")
assert P._file_token(_db) == "-", "missing file"
with open(_db, "wb") as fh:
    fh.write(b"a")
_t1 = P._file_token(_db)
assert isinstance(_t1, str) and ":" in _t1, _t1
with open(_db, "ab") as fh:
    fh.write(b"b")
os.utime(_db, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))
_t2 = P._file_token(_db)
assert _t2 != _t1 and _t2.startswith("1700000000000000000:"), (_t1, _t2)
assert json.loads(json.dumps(_t2)) == _t2, "token must survive JSON"
print("4) _file_token: string, changes on write, JSON-stable OK")

TOK = {"v": "t1"}
P._lib = lambda: FakeLib()
P.library_token = lambda: TOK["v"]
P._IDS.update(token=None, ids=None)
P._ITEMS.update(token=None, items=None)

# ids without the rows: the ingest takes this snapshot even when it
# imports nothing — it must not cost the 12 s ORM load
ids = P.snapshot_ids()
assert ids == {0, 1, 2} and FakeLib.loads == 0, (ids, FakeLib.loads)
assert FakeLib.statements == 1, "ids come from one SQL statement, never the ORM"
ids.add(99)                                    # caller mutates its copy
assert P.snapshot_ids() == {0, 1, 2} and FakeLib.loads == 0
assert FakeLib.statements == 1, "unchanged DB token: no second statement"
first = P._items_since(None)
assert [it["id"] for it in first] == [0, 1, 2] and FakeLib.loads == 1
os.remove(FILES[1])                            # a file vanished since the load
second = P._items_since(None)
assert [it["id"] for it in second] == [0, 2], second   # filtered per call
assert FakeLib.loads == 1, "unchanged DB token must not reload"
assert [it["id"] for it in P._items_since({0})] == [2], "id diff on the raw rows (1 is dead)"
ids_cached = P.snapshot_ids() == {0, 1, 2} and FakeLib.loads == 1
assert ids_cached, "ids still cached (a dead file is still a row)"
TOK["v"] = "t2"                              # DB written -> reload
P._items_since(None)
assert FakeLib.loads == 2, FakeLib.loads
ids_reread = P.snapshot_ids() == {0, 1, 2} and FakeLib.loads == 2
assert ids_reread, "ids re-read for the new DB state, rows not again"
assert FakeLib.statements == 2
TOK["v"] = None                                # unknown token -> never cached
P._items_since(None)
P._items_since(None)
assert FakeLib.loads == 4, FakeLib.loads
print("5) snapshot cache: ids without rows, rows once per DB state, per-call dead-file filter OK")


class NoConnLib(FakeLib):
    """A beets without the connection helper: fall back to the ORM."""
    _connection = None


class BrokenConnLib(FakeLib):
    def _connection(self):
        raise RuntimeError("no such table: items")


FakeLib.loads = 0
assert P._all_ids(NoConnLib()) == {0, 1, 2} and FakeLib.loads == 1
assert P._all_ids(BrokenConnLib()) == {0, 1, 2} and FakeLib.loads == 2
print("6) _all_ids falls back to the ORM when raw SQL is unavailable OK")

print("ALL SMOKE TESTS PASSED")
