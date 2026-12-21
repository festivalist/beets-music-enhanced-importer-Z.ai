"""15.4: verify Bandcamp release identity before looking for recordings."""

import html
import json
from pathlib import Path
import sys
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import tip_tracks as tracks


def resolve(tip, data):
    response = Mock(status_code=200, text='data-tralbum="' + html.escape(json.dumps(data)) + '"')
    with patch.object(tracks.requests, "get", return_value=response):
        return tracks.resolve(tip)


def held(tip, data):
    try:
        assert not resolve(tip, data)
    except ValueError:
        pass


tip = dict(artist="Artist", title="Record", kind="unknown", source="https://label.bandcamp.com/album/record")
rows = [dict(title="Song " + str(i), duration=120+i, track_num=i) for i in range(1, 12)]
data = dict(artist="Artist", current=dict(title="Record", type="album"), trackinfo=rows)
assert resolve(tip, data)[10] == tracks.Track("Artist", "Song 11", 131, "Record", 11, 11)
assert len(resolve(tip, dict(data, trackinfo=rows[:4]))) == 4
featured = dict(data, current=dict(data["current"], featured_track_id=123),
                trackinfo=[rows[0], dict(rows[1], track_id=123)])
assert [t.featured for t in resolve(tip, featured)] == [False, True]
assert not any(t.featured for t in resolve(tip, dict(featured, featured_track_id=321)))
held(dict(tip, kind="track"), data)
held(dict(tip, source="https://label.bandcamp.com/track/record"), data)
held(tip, dict(data, current=dict(title="Record", type="track")))
held(tip, dict(data, artist="Other"))
held(tip, dict(data, current=dict(title="Record Deluxe", type="album")))
held(dict(tip, artist="Various Artists"), dict(data, artist="Various Artists"))
for change in [dict(duration=0), dict(duration="nan"), dict(track_num=2), dict(artist="Other"),
               dict(title="Other - Song 1"), dict(title="Song 2"), dict(title="")]:
    held(tip, dict(data, trackinfo=[dict(rows[0], **change), *rows[1:]]))

ep = dict(tip, title="Focus EP", kind="ep", artist="Umah")
label = dict(artist="Umah", current=dict(title="dZb 1124 - Umah - Focus EP", type="album"),
             trackinfo=[dict(row, title="Umah - " + name + " (Original Mix)")
                        for row, name in zip(rows, ["Space", "Cruzado", "Focus"])])
track = resolve(ep, label)[2]
assert track == tracks.Track("Umah", "Focus (Original Mix)", 123, "Focus EP", 3, 3)
held(dict(ep, title="Focus"), label)
held(ep, dict(label, current=dict(title="AB12 - Other - Focus EP", type="album")))
pick = dict(artist="Label", title="dZb 1124 - Umah - Focus (Original Mix).", duration_secs=123)
assert tracks.matches(track, pick)
assert not tracks.matches(track, dict(pick, duration_secs=2083))
assert not tracks.matches(track, dict(pick, title="Other - Focus (Original Mix)"))
assert not tracks.matches(track, dict(pick, title="Umah - Focus (Club Mix)"))

lib = Mock()
item = Mock(artist="Umah", title="Focus (Original Mix) [DZ1124]", album="Focus EP",
            length=123, path=__file__)
lib.items.return_value = [item]
assert tracks.owned(lib, track)
item.length = 153
assert not tracks.owned(lib, track)
item.length, item.title = 123, "Focus (Club Mix) [DZ1124]"
assert not tracks.owned(lib, track)
item.title, item.album, item.track, item.tracktotal = "Focus", "Focus", 3, 3
assert tracks.owned(lib, track)
assert not tracks.matches(track, dict(pick, artist="Umah", title="Focus"))
for field, value in [("length", 125), ("track", 2), ("tracktotal", 5),
                     ("album", "Other"), ("artist", "Other"), ("title", "Focus Remix")]:
    old = getattr(item, field)
    setattr(item, field, value)
    assert not tracks.owned(lib, track)
    setattr(item, field, old)
assert not tracks.owned(lib, tracks.Track("Umah", "Focus (X Remix)", 123, "Focus EP", 3, 3))
item.album, item.title = "Various Hits", track.title
assert not tracks.owned(lib, track)
assert tracks.owned(lib, track, any_album=True)
item.length = 99
assert not tracks.owned(lib, track, any_album=True)

remix = dict(artist="Artist, X, Y, Z",
             current=dict(title="ABC01 / Artist - Record EP Incl / X & Y and Z Remixes", type="album"),
             trackinfo=[dict(rows[0], title="Artist - Record (Original Mix)"),
                        dict(rows[1], artist="Artist, X, Y,", title="Artist, X, Y, - Artist (X & Y Remix)"),
                        dict(rows[2], title="Z - Artist (Z Remix Remix)")])
songs = resolve(tip, remix)
assert [song.title for song in songs] == ["Record (Original Mix)", "Record (X & Y Remix)", "Record (Z Remix)"]
hit = dict(artist="Artist - Topic", title=songs[1].title, duration_secs=122)
assert tracks.matches(songs[1], hit)
assert not tracks.matches(songs[0], hit)
assert not tracks.matches(songs[2], hit)
assert not tracks.matches(songs[1], dict(hit, title="Record"))
held(tip, dict(remix, artist="Artist, X, Y, Other"))
held(tip, dict(remix, trackinfo=remix["trackinfo"][:2]))
for index, title in enumerate(["Artist - Different (Original Mix)", "X - Artist (X & Y Remix)",
                               "Z - Another Song (Z Remix)"]):
    changed = remix["trackinfo"].copy()
    changed[index] = dict(changed[index], title=title)
    held(tip, dict(remix, trackinfo=changed))
print("tip labels ok")
