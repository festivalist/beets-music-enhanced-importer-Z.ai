"""6.10 — singleton decisions with isolated files and no library writes."""
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import paths, session


def track(artist="Alpha", title="Quartz", **tags):
    return SimpleNamespace(artist=artist, title=title, path=b"held.mp3",
                           length=200, remove=Mock(), **tags)


def check(source, held, result, better=True, match=None):
    s = session.MusikSession.__new__(session.MusikSession)
    s.lib = SimpleNamespace(items=lambda: iter(held))
    s.duplicate_losers = []
    s.deferred_duplicate = ""
    source.path = os.fsencode(new)
    candidate = SimpleNamespace(info=match) if match else None
    with patch.object(session.quality, "better", return_value=better) as compare:
        skip = s._singleton_dupe(SimpleNamespace(item=source), candidate)
    for item in held:
        item.remove.assert_not_called()
    assert skip == (result != "pass"), (source.artist, source.title, result, skip)
    assert bool(s.deferred_duplicate) == (result in ("review", "upgrade"))
    assert s.duplicate_losers == ([str(new)] if result == "duplicate" else [])
    if result in ("pass", "review"):
        compare.assert_not_called()
    else:
        compare.assert_called_once_with([str(new)], ["held.mp3"])


with tempfile.TemporaryDirectory() as tmp:
    new = Path(tmp) / "new.flac"
    new.touch()
    check(track("水", "空"), [track("甲", "乙")], "pass")
    check(track(title="Quartz (Live)"), [track()], "pass")
    check(track(), [track(title="Quartz [Mix]")], "pass", better=False)
    check(track(title="Quartz (Live)"), [track()], "pass", match=track())
    check(track("!!!", "Quartz"), [track("!!!", "Quartz")], "pass")
    check(track(title="  "), [track(title="  ")], "pass")
    check(track(), [track(), track()], "review", better=False)
    check(track(), [track(album_id=7)], "review")
    check(track(album="Studio"), [track(album="Tour")], "review", better=False)
    check(track(mb_albumid="one"), [track(mb_albumid="two")], "review")
    check(track(mb_trackid="a"), [track(mb_trackid="b")], "pass")
    check(track(), [track(mb_trackid="b")], "pass", match=track(track_id="a"))
    short = track()
    short.length = 184
    check(track(), [short], "pass")
    short.length = 185
    check(track(), [short], "duplicate", better=False)
    check(track("水", "空"), [track("水", "空")], "upgrade")
    check(track("Café", "Quartz"), [track("CAFE\u0301", " quartz ")],
          "duplicate", better=False)
    check(track(), [track()], "duplicate", better=False, match=track())

print("6.10 singleton identity OK")
