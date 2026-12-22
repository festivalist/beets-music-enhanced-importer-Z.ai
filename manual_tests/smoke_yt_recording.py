"""2.19 – exact playlist recordings through retry, import and publication."""
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import paths, fetch, playlists as p, yt_playlist as yt
paths.bootstrap()
from musik.session import MusikSession, Action, DuplicateAction

info = {"title": "List", "entries": [
    {"id": "abcdefghijk", "title": "Song (Extended Version)", "channel": "Band", "duration": 304},
    {"id": "12345678901", "title": "Song", "channel": "Band", "duration": 293}]}
data = yt.spec(info)
long, short = data["entries"]
assert not yt.credits(long, "Band", "Song")
assert not yt.credits(short, "Band", "Song", "Festival (Live '92)")
assert not yt.close_length(long, 293)
assert not yt.close_length(long, 437)
assert yt.close_length(long, 305)
assert not yt.close_length(long, None)
assert not yt.credits(long, "Band", "Song (Radio Edit)")

with tempfile.TemporaryDirectory(prefix="fetch-") as root:
    folder = Path(root)
    with patch.object(p, "_music_info", return_value=info) as lookup:
        for _ in range(2):
            assert yt.source(folder, "https://youtube.com/playlist?list=PLx", None) == data
        lookup.assert_called_once()
    j = fetch.FetchJob("x", "youtube", "yt_playlist", "https://youtube.com/playlist?list=PLx",
                       root, str(folder / "run.log"))
    assert all(t["library_only"] for t in p.prepare(j)[0]["entries"])
    assert "musik.yt_playlist" in fetch._tool_argv(j, "")
    path = folder / long["file"]
    assert yt.staged(path) == long
    wrong = NS(extract_info=lambda *a, **kw: {"id": short["video_id"]})
    try:
        yt.fetch_one(wrong, folder, long)
        raise AssertionError("different ID accepted")
    except ValueError:
        assert not path.exists()
    with patch.object(yt, "valid_file", return_value=True):
        path.touch()
        yt.fetch_one(wrong, folder, long)  # verified on resume, no download

    audio = NS(info=NS(length=304), get=lambda *_: [b"https://www.youtube.com/watch?v=12345678901"])
    with patch.object(yt.mutagen, "File", return_value=audio):
        assert yt.evidence(long, path) == 0
        audio.get = lambda *_: []
        assert yt.evidence(long, path) == 0
        assert yt.evidence(dict(long, library_only=True), path) == 1
        audio.get = lambda *_: [b"https://music.youtube.com/watch?v=abcdefghijk"]
        assert yt.evidence(long, path) == 2
        audio.info.length = 293
        assert yt.evidence(long, path) == 0

    live = dict(path="concert", title=long["title"], artist="Band", album="Live", length=304, id=1)
    studio = dict(live, path="studio", album="Original", id=2)
    wrong_id = dict(studio, path="other", id=3)
    shorter = dict(studio, path="radio", length=293, id=4)
    entries = [long.copy(), long.copy()]
    with patch.object(yt, "evidence", side_effect=lambda e, f: 2 if f != "other" else 0):
        p._match_entries(entries, [live, wrong_id, shorter, studio])
        assert [e["item_id"] for e in entries] == [2, 2]

    session = MusikSession.__new__(MusikSession)
    session.results = []
    session.duplicate_losers = []
    session.lib = NS(items=lambda q: [NS(**live)])
    session.decider = NS(decide_item=lambda t: ("apply", {"status": "auto"}))
    task = NS(item=NS(**dict(studio, path=str(path))), paths=[str(path)],
              candidates=[NS(info=NS(artist="Band", title="Song", length=293))],
              imported_items=lambda: [])
    with patch.object(yt, "evidence", return_value=2):
        assert session.choose_item(task) == Action.ASIS
        assert session.get_duplicate_action(task, [NS(**live)]) == DuplicateAction.KEEP
        assert not session.duplicate_losers
    state = {"name": "List", "m3u": str(folder / "x.m3u"), "tracks": entries}
    with patch.object(yt, "evidence", return_value=0), patch("musik.plex.upload_playlist") as send:
        p.upload([state])
        assert state["upload_failed"]
        send.assert_not_called()
print("YouTube recording guard OK")
