# -*- coding: utf-8 -*-
"""Smoke test for musik/plex.py upload_playlist with mocked HTTP.

Run:  python manual_tests/smoke_plex_upload.py
No Plex server needed: requests is monkeypatched; state is isolated.
"""

import os
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import quoteattr

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

scratch = tempfile.TemporaryDirectory()
tmp = scratch.name
audio = os.path.join(tmp, "x.m4a")
Path(audio).touch()
m3u = os.path.join(tmp, "Best of 2026.m3u")
with open(m3u, "w", encoding="utf-8") as f:
    f.write(f"#EXTM3U\n{audio}\n")

from musik import plex as PX  # noqa: E402

CFG = {"url": "http://plex:32400", "token": "T", "section": "Musik",
       "playlists": True, "playlist_attempts": 3, "playlist_wait": 0}

PX.plex_config = lambda: dict(CFG)
PX._resolve_section = lambda cfg: ("7", "Musik")

calls = {"post": 0, "get": 0, "put": []}


class FakeResp:
    def __init__(self, status_code=200, text=""):
        self.status_code = status_code
        self.text = text

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


guid = quoteattr("file://" + Path(m3u).as_posix().replace(" ", "%20"))
PLAYLISTS_EMPTY = (
    f'<Playlist ratingKey="42" guid={guid} title="Best of 2026" leafCount="0"/>'
)
PLAYLISTS_FILLED = PLAYLISTS_EMPTY.replace('leafCount="0"', 'leafCount="1"')


def fake_post(url, **kw):
    calls["post"] += 1
    return FakeResp(200)


def fake_get(url, **kw):
    if url.endswith("/items"):
        return FakeResp(200, f'<MediaContainer><Track><Media><Part file={quoteattr(audio)}/>'
                        '</Media></Track></MediaContainer>')
    calls["get"] += 1
    # first poll: playlist there but tracks not scanned yet -> retry
    if calls["get"] == 1:
        return FakeResp(200, "<MediaContainer>" + PLAYLISTS_EMPTY + "</MediaContainer>")
    return FakeResp(200, "<MediaContainer>" + PLAYLISTS_FILLED + "</MediaContainer>")


def fake_put(url, **kw):
    calls["put"].append((url, kw.get("params")))
    return FakeResp(200)


PX.requests.post = fake_post
PX.requests.get = fake_get
PX.requests.put = fake_put

ok, note = PX.upload_playlist(m3u, title="Best of 2026 – Sommer")
print("result:", ok, "|", note)
assert ok, note
assert calls["post"] == 2, calls          # retried once while leafCount=0
assert calls["put"] and calls["put"][0][1]["title"] == "Best of 2026 – Sommer"
assert "1 Track(s)" in note

# error path: server rejects the upload
PX.requests.post = lambda url, **kw: FakeResp(404, "nope")
ok2, note2 = PX.upload_playlist(m3u, title="X")
print("result2:", ok2, "|", note2)
assert not ok2 and "HTTP 404" in note2

# A track can disappear during the retry wait, even without a DB write.
from unittest.mock import patch

with patch.object(PX.time, "sleep", side_effect=lambda _: Path(audio).rename(audio + ".away")), \
        patch.object(PX.requests, "post", return_value=FakeResp(503)) as post_attempt:
    success, message = PX.upload_playlist(m3u)
    assert not success and "Ziel fehlt" in message
    post_attempt.assert_called_once()

# disabled via config
PX.plex_config = lambda: dict(CFG, playlists=False)
ok3, note3 = PX.upload_playlist(m3u)
assert not ok3 and note3 == ""

# 2.14: real planner, build, JSON, m3u and HTTP client against fake MG/PMS.
from musik import playlists as PL, ingest as IN, musicgrabber as MG

PL.state_dir = PL.m3u_dir = lambda: tmp
PL.library_token = lambda: "stable"
MG.available = lambda: True
source = [{"artist": "Artist", "title": title, "track_id": i}
          for i, title in enumerate(["Quartz", "Piano", "Ocean", "Bells"])]
current = source[:3]
MG._api = lambda method, path: ({"tracks": current} if path.endswith("/tracks")
                                else {"playlists": [{"enabled": True, "id": 7, "name": "Mix"}]})
items = [dict(t, id=i+1, path=os.path.join(tmp, str(i)+".flac"), albumartist="Artist")
         for i, t in enumerate(source)]
for item in items:
    Path(item["path"]).touch()
PL._library_items = lambda: items
PX.plex_config = lambda: dict(CFG)
posts = []
accepted = [items[0]["path"]]


def post(url, **kw):
    posts.append(kw["params"]["path"])
    return FakeResp()


def get(url, **kw):
    if url.endswith("/items"):
        xml = "".join(f'<Track><Media><Part file={quoteattr(p)}/></Media></Track>'
                      for p in accepted)
    else:
        xml = (f'<Playlist ratingKey="42" guid={quoteattr("file://" + posts[-1])} '
               f'title="Mix" leafCount="{len(accepted)}"/>')
    return FakeResp(200, "<MediaContainer>" + xml + "</MediaContainer>")


PX.requests.post, PX.requests.get = post, get


def plans():
    return IN._watchlist_playlist_plans(tmp)


# 2.21: an append list retains old positions, a mirror follows removals.
for mode, size in (("append", 3), ("mirror", 2)):
    with patch.object(MG, "_api", side_effect=lambda method, path:
            {"tracks": current[:2] + [dict(current[2], removed_at="yesterday")]}
            if path.endswith("/tracks") else {"playlists": [
                dict(enabled=True, id=7, name="Mix", sync_mode=mode)]}):
        entries = plans()[0]["specs"][0]["entries"]
        assert len(entries) == size
        assert bool(entries[-1].get("departed")) == (mode == "append")
        if size == 3:
            entries[0]["dest"] = "ok"
            assert "aktuell 1/2, früher 0/1" in PL.summarize(
                dict(name="Mix", tracks=entries, watchlist=True))

pair = [dict(artist="Alpha & Beta", title="Example", path="test."+ext, id=i)
        for i, ext in enumerate(("mp3", "flac"), 1)]
watch = dict(artist="The Alpha vs. Beta", title="Example (with Beta)", source_id="a")
PL._match_entries([watch], pair)
assert watch["unmatched_reason"] == "ambiguous"
for field in ("fingerprint", "mb_trackid"):
    copies = [dict(t, **{field: "same"}) for t in pair]
    for order in (copies, copies[::-1]):
        PL._match_entries([watch], order)
        assert watch["item_id"] == 2 and "unmatched_reason" not in watch
assert not PL._score(dict(watch, title="Example VIP"), pair[0])
assert not PL._score(dict(watch, title="Example (with Gamma)"), pair[0])
positions = [dict(artist=a, title="Example", source_id=a)
             for a in ("Beta × Alpha", "Alpha + Beta")]
PL._match_entries(positions, pair[:1])
assert positions[0]["unmatched_reason"] == "collision" and positions[1]["item_id"] == 1

from musik import state as ST

def historical(folder, recording):
    return dict(status="auto", paths=[os.path.join(tmp, "Playlists", folder,
                "Alpha, Beta - Cast, Delta - Example.m4a")],
                chosen=dict(source="MusicBrainz", id=recording, track_title="Example"))


for folder, other, expected in (("Mix", "one", True), ("Other", "one", False),
                                 ("Mix", "two", False)):
    track = dict(artist="Alpha, Beta", title="Cast, Delta - Example",
                 file="Alpha, Beta - Cast, Delta - Example", source_id="track")
    results = [historical(folder, "one"), historical(folder, other)]
    with patch.object(ST, "load", return_value={"units": {"a": {"file_results": results}}}):
        IN._watch_recordings(tmp, [{"specs": [dict(name="Mix", entries=[track])]}])
    candidate = dict(pair[0], artist="Alpha & Delta & Beta", mb_trackid="one")
    PL._match_entries([track], [candidate])
    assert bool(track.get("dest")) == expected
    for changed in (dict(title="Other"), dict(artist="Alpha & Gamma"), dict(mb_trackid="x")):
        PL._match_entries([track], [dict(candidate, **changed)])
        assert not track.get("dest")


states = IN._build_plans(plans(), drop_empty=True)
assert states[0]["matched"] == 3
messages = PL.upload(states)
retry = plans()
changes = []
for current in (source[1:], source[2::-1], source[:2]):
    changes.append(len(plans()))
print("partial:", messages, "retry:", len(retry), "swap/order/shrink:", changes)
assert len(posts) == CFG["playlist_attempts"] and "1/3" in str(messages)
assert not PL._load_state("mg-Mix").get("plex")
assert len(retry) == 1 and changes == [1, 1, 1]
current = source[:3]
PX.plex_config = lambda: dict(CFG, playlists=False)
assert not plans()
PX.plex_config = lambda: dict(CFG)
Path(posts[-1]).write_text("#EXTM3U\nwrong.flac\n", encoding="utf-8")

# Same saved state, valid paths, no new library lookup. A stale PMS result
# with the correct count is not confirmation either.
current = source[:3]
original_items = PL._library_items
PL._library_items = lambda: sys.exit("retry unexpectedly loaded the library")
accepted = [i["path"] for i in items[2::-1]]
assert "Reihenfolge" in str(PL.upload(IN._build_plans(retry)))
accepted.reverse()
assert "verfügbar" in str(PL.upload(IN._build_plans(plans())))
names = set()
assert not IN._watchlist_playlist_plans(tmp, active_names=names)
assert names == {"Mix"} and len(set(posts)) == 1
confirmed = PL._load_state("mg-Mix")["plex"]
PL._library_items = original_items

# A failure after a previous confirmation must not lose the old receipt
# or make the new source look delivered.
current = source[1:]
changed = IN._build_plans(plans())
assert [t["dest"] for t in changed[0]["tracks"]] == [i["path"] for i in items[1:]]
with patch.object(PX, "has_pending_refresh", return_value=True), patch.object(PX, "upload_playlist") as send:
    for _ in range(4):
        assert "wartet" in str(PL.upload(changed))
    send.assert_not_called()
deferred = PL._load_state("mg-Mix")
assert deferred["plex"] == confirmed and PL.needs_upload(deferred)
assert not deferred.get("plex_failures")
PX.requests.post = lambda *a, **kw: FakeResp(503)
assert "503" in str(PL.upload(changed))
saved = PL._load_state("mg-Mix")
assert saved["plex"] == confirmed and saved["plex_pending"]
assert not saved.get("plex_failures")  # transient outage, no accepted upload
PX.requests.post = post
accepted = [i["path"] for i in items[1:]]
assert "verfügbar" in str(PL.upload(IN._build_plans(plans())))
assert not plans() and PL._load_state("mg-Mix")["plex"] != confirmed

for current in (source[3:0:-1], source[2:0:-1]):
    accepted = [items[t["track_id"]]["path"] for t in current]
    assert "verfügbar" in str(PL.upload(IN._build_plans(plans())))
    assert not plans()

# Identity changes with unchanged display metadata, duplicates and gaps.
current[0] = dict(current[0], track_id=99)
assert plans()
current = [source[0], source[0], {"title": "Missing", "artist": "Unknown"}]
gap = IN._build_plans(plans())[0]
assert "2/3" in PL.summarize(gap) and "Missing" in PL.summarize(gap)
accepted = [items[0]["path"]] * 2
assert "2 Track(s)" in str(PL.upload([gap]))
assert not plans() and len(set(posts)) == 1
# Repath heals both copies, invalidating the old confirmation.
old_path = items[0]["path"]
items[0]["path"] = os.path.join(tmp, "upgraded.flac")
Path(old_path).rename(items[0]["path"])
touched = PL.repath()
assert len(touched) == 1 and PL.needs_upload(touched[0])
accepted = [items[0]["path"]] * 2
assert "2 Track(s)" in str(PL.upload(touched))
assert not plans() and not PL.repath()

# Real MG responses can expose only track_hash. A different version must
# not borrow the sole file from an exact match, even during a repath.
original = dict(artist="Artist", title="Quartz", track_hash="one")
variant = dict(original, title="Quartz VIP", track_hash="two")
current = [variant, original, original]
mixed, = IN._build_plans(plans())
assert [t.get("item_id") for t in mixed["tracks"]] == [None, 1, 1]
assert mixed["tracks"][0]["source_id"] == "track_hash:two"
assert mixed["matched"] == 2
mixed["tracks"][0]["dest"] = os.path.join(tmp, "gone.flac")
PL._save_state(mixed)
healed, = PL.repath()
assert [t.get("item_id") for t in healed["tracks"]] == [None, 1, 1]
accepted = [items[0]["path"]]
for i in range(3):
    messages = PL.upload([healed] if not i else IN._build_plans(plans()))
    assert "1/2" in str(messages)
assert "ausgeschöpft" in str(messages) and not plans()
assert PL._load_state("mg-Mix")["plex_pending"]
current = [original, dict(original, track_hash="another")]
ambiguous, = IN._build_plans(plans())
assert not ambiguous["matched"]
current = [original]
assert "verfügbar" in str(PL.upload(IN._build_plans(plans())))
assert not plans()
current = []
assert IN._build_plans(plans(), drop_empty=True) == []
assert PL._load_state("mg-Mix")["tracks"] == [] and not plans()
scratch.cleanup()
print("ALL PLEX SMOKE TESTS PASSED")
