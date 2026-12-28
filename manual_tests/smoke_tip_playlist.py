"""15.3: isolated inbox, beets snapshot, M3U and Plex response paths."""
from contextlib import closing, nullcontext
from dataclasses import asdict
from dataclasses import replace
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import quote
from uuid import uuid4
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import paths, plex, tip_jobs, tips, tip_playlist as pl
from musik.tip_tracks import Track


def seed(db, day, tracks, title, genre="Rock", **extra):
    tip = dict(artist="Band", title=title, kind="album", genre=genre, **extra,
               source="https://label.bandcamp.com/album/record")
    payload = dict(date=day, run_id=str(uuid4()), tips=[tip])
    for _ in range(2):
        tips.record(db, payload, "pi")
    with db:
        db.execute("INSERT INTO tip_days VALUES(?, 'test', 44)", (day,))
        db.execute("INSERT INTO tip_tracklists VALUES(?,0,?)",
                   (day, json.dumps([asdict(t) for t in tracks])))


def run(root):
    inbox = root / "tips.db"
    tips.open_db(inbox).close()
    (root / "tips-enabled").touch()
    playlist_dir = root / "_playlists"
    playlist_dir.mkdir()
    m3u = playlist_dir / (pl.LEGACY + ".m3u")
    cfg = dict(url="http://test", token="T", section="Music", playlists=True,
               playlist_attempts=1, playlist_wait=0)
    items = {}
    lib = Mock()
    lib.get_item.side_effect = items.get
    lib._connection.return_value.execute.side_effect = lambda _: [(i.id, i.artist) for i in items.values()]

    def add(number, title, filename, length=100, artist="Band"):
        path = root / filename
        path.parent.mkdir(exist_ok=True)
        path.touch()
        items[number] = SimpleNamespace(id=number, artist=artist, title=title, length=length,
                                        path=os.fsencode(path), album="Record", track=1, tracktotal=2)
        return str(path)

    first = add(1, "First", "first.mp3")
    add(2, "Second", "_incoming/second.flac")
    add(3, "Second", "_trash/second.mp3")
    add(4, "Second", "long.mp3", 130)
    add(5, "Second (Club Mix)", "remix.mp3")
    add(6, "Second", "other.mp3", artist="Other")
    add(7, "First", "lower.mp3")
    best = add(8, "First", "first.flac")
    third = add(9, "Third", "third.mp3")
    add(10, "Missing", "missing.mp3")
    items[10].path = os.fsencode(root / "absent.mp3")
    indexed = {first, best, third}
    uploads, remote = [], []
    conflict = False
    fail = False

    def score(path):
        # Empty fixture files have no playable audio or measured bitrate.
        return pl.quality.FORMAT_TIER[Path(path).suffix], 0, 0, 0

    def get(url, **kw):
        xml = ET.Element("MediaContainer")
        if url.endswith("/playlists"):
            if remote:
                ET.SubElement(xml, "Playlist", ratingKey="17", title=pl.ROCK, leafCount=str(len(remote)),
                              guid="file://" + quote(m3u.as_posix()))
            if conflict:
                ET.SubElement(xml, "Playlist", ratingKey="18", title=pl.ROCK, guid="other")
        elif url.endswith("/playlists/17/items"):
            for name in remote:
                ET.SubElement(ET.SubElement(xml, "Track"), "Part", file=name)
        elif url.endswith("/library/sections"):
            ET.SubElement(xml, "Directory", key="4", type="artist", refreshing="0")
        else:
            assert url.endswith("/library/sections/4/all")
            name = kw["params"]["file="]
            if name in indexed:
                ET.SubElement(ET.SubElement(xml, "Track"), "Part", file=name)
        return Mock(text=ET.tostring(xml, encoding="unicode"))

    def post(url, **kw):
        assert url.endswith("/playlists/upload")
        assert kw["params"]["path"] == str(m3u)
        uploads.append(str(m3u))
        if fail:
            return Mock(status_code=500, text="scan pending")
        remote[:] = [p for p in m3u.read_text(encoding="utf-8").splitlines() if not p.startswith("#")]
        return Mock(status_code=200)

    with patch.object(tips, "REMOTE", inbox), closing(tip_jobs.connect()) as db, \
            patch.object(paths, "library_root", return_value=str(root)), \
            patch.object(pl.playlists, "m3u_dir", return_value=str(playlist_dir)), \
            patch.object(pl.playlists, "library_token", return_value="v1") as token, \
            patch.object(pl.engine, "library_snapshot", side_effect=lambda **k: nullcontext(lib)) as snapshot, \
            patch.object(pl.scan, "readable_file", return_value=True), \
            patch.object(pl.quality, "score", side_effect=score), \
            patch.object(plex, "plexignore_patterns", return_value=[]), \
            patch.object(plex, "plex_config", return_value=cfg), \
            patch.object(plex, "_resolve_section", return_value=("4", "Music")), \
            patch.object(plex.requests, "get", side_effect=get), \
            patch.object(plex.requests, "post", side_effect=post):
        one, two = [Track("Band", name, 100, "Record", n, 2)
                    for n, name in enumerate(("First", "Second"), 1)]
        seed(db, "2025-01-01", [one, two], "Record", pick="Second")
        seed(db, "2025-01-02", [one], "First")
        seed(db, "2025-01-03", [Track("Band", "Third", 100)], "Third")
        seed(db, "2025-01-04", [Track("Band", "Missing", 100)], "Missing")
        seed(db, "2024-12-30", [one], "First", "Techno")
        assert pl._pick({}, [one, two], []) is None
        single = SimpleNamespace(artist="Band", title="Second", length=100, albumtype="single")
        assert pl._pick({}, [one, two], [single]) == two
        assert pl._pick({"pick":"First"}, [one, two], [single]) == one
        assert pl._pick({"pick":"Other"}, [one, two], [single]) is None
        featured = replace(two, featured=True)
        assert pl._pick({}, [one, featured], []) == featured
        assert pl._pick({}, [one, replace(featured, seconds=31)], []) is None
        assert pl._pick({}, [one, replace(featured, title="Intro")], []) is None
        original = replace(two, title="Song (Original Mix)")
        assert pl._pick({"pick":"Song"}, [one, original], []) == original
        assert pl._pick({"pick":"Song"}, [one, replace(two, title="Song (Club Mix)")], []) is None
        assert pl._lane("Heavy Metal") == pl.ROCK
        assert pl._lane("Rock / Techno") is None
        assert pl._lane("Pop") is None
        assert pl._lane("Deep House") == pl.ELECTRONIC
        assert pl.sync() and remote == [third, best]
        assert not pl.sync() and len(uploads) == snapshot.call_count == 1
        second = add(11, "Second", "second.mp3")
        token.return_value = "v2"
        assert not pl.sync() and remote == [third, best]
        indexed.add(second)
        fail = True
        assert pl.sync() and len(uploads) == 2 and remote == [third, best]
        fail = False
        assert pl.sync() and remote == [third, best, second]
        remote.reverse()
        assert pl.sync() and remote == [third, best, second]
        assert len(set(uploads)) == 1
        # A re-import can change the path and item id while the old file still exists.
        items.pop(8)
        token.return_value = "v3"
        assert pl.sync() and remote == [third, first, second]
        changes = len(uploads)
        conflict = True
        pl.sync_after_ingest()
        assert len(uploads) == changes

        # Migrate the managed mixed M3U in place before publishing electronic tracks.
        conflict = False
        cfg["playlists"] = True
        dance = add(12, "Dance", "dance.mp3")
        indexed.add(dance)
        seed(db, "2025-01-05", [Track("Band", "Dance", 100)], "Dance", "House")
        mixed = {pl.ROCK: [dance, third, first, second], pl.ELECTRONIC: []}
        names = {pl.ROCK: pl.LEGACY, pl.ELECTRONIC: pl.ELECTRONIC}
        writes = []

        def lists(cfg, path, title):
            seq = mixed[title]
            return (dict(title=names[title], leaf_count=len(seq)), [{p} for p in seq])

        def upload(path, title):
            if title == pl.ROCK:
                assert path == str(m3u)
            mixed[title] = [p for p in Path(path).read_text(encoding="utf-8").splitlines()
                            if not p.startswith("#")]
            names[title] = title
            writes.append(title)
            assert set(mixed[pl.ROCK]).isdisjoint(mixed[pl.ELECTRONIC])
            return True, "ok"

        with patch.object(pl, "_remote", side_effect=lists), patch.object(plex, "upload_playlist", side_effect=upload):
            assert pl.sync()
            assert not pl.sync()
            assert writes == [pl.ROCK, pl.ELECTRONIC]
            assert mixed == {pl.ROCK: [third, first, second], pl.ELECTRONIC: [dance]}
        cfg["playlists"] = False
        assert not pl.sync()
        assert len(uploads) == changes


with tempfile.TemporaryDirectory() as folder:
    run(Path(folder))
print("tip playlist ok")
