"""2.16: PMS can report a full playlist while returning zero tracks."""
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch, Mock
from xml.sax.saxutils import quoteattr

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import plex

cfg = dict(url="http://plex", token="test", playlist_attempts=1, playlist_wait=0)
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "mix.m3u"
    files = [Path(tmp) / f"{n}.opus" for n in range(11)]
    for f in files:
        f.touch()
    path.write_text("#EXTM3U\n" + "\n".join(map(str, files)), encoding="utf-8-sig")
    listing = (f'<Playlist ratingKey="42" guid={quoteattr("file://" + path.as_posix())} '
               'title="mix" leafCount="11"/>')
    tracks = []

    def get(url, **kw):
        body = listing
        if url.endswith("/items"):
            assert url.endswith("/42/items")
            body = "".join(f'<Track><Media><Part file={quoteattr(str(f))}/></Media></Track>'
                           for f in tracks)
        return Mock(text=f"<MediaContainer>{body}</MediaContainer>", status_code=200)

    with (patch.object(plex, "plex_config", return_value=cfg),
          patch.object(plex, "_resolve_section", return_value=("1", "Musik")),
          patch.object(plex.requests, "get", side_effect=get),
          patch.object(plex.requests, "post", return_value=Mock(status_code=200)) as post,
          patch.object(plex.requests, "put") as put):
        ok, note = plex.check_playlist(str(path))
        assert not ok and "11" in note and "0 Track" in note
        post.assert_not_called()
        assert not plex.upload_playlist(str(path))[0]
        tracks = files[::-1]
        assert not plex.check_playlist(str(path))[0]
        tracks = files
        assert plex.upload_playlist(str(path))[0]
        for _ in range(2):
            ok, note = plex.check_playlist(str(path))
            assert ok and "42" in note and "11" in note
        listing *= 2
        assert not plex.check_playlist(str(path))[0]
        assert post.call_count == 2
        assert all(c.kwargs["params"]["path"] == str(path) for c in post.call_args_list)
        put.assert_not_called()

        # A partial upload gets one final attempt only when the target
        # music section transitions from scanning to idle.
        listing = listing[:len(listing)//2]
        def section(value, key="1"):
            return plex._parse_sections(
                f'<MediaContainer><Directory type="artist" key="{key}" '
                f'refreshing="{value}"/></MediaContainer>')

        for responses, expected_posts in (
                ([section("0")], 1), ([section("1", "2")], 1),
                ([section("1"), section("")], 1), ([section("1")] * 13, 1),
                ([section("1"), section("0")], 2)):
            post.reset_mock()
            tracks = files[:3]
            def deliver(*args, **kwargs):
                if post.call_count == 2:
                    tracks.extend(files[3:])
                return Mock(status_code=200)
            post.side_effect = deliver
            with patch.object(plex, "all_sections", side_effect=responses), \
                    patch.object(plex.time, "sleep") as sleep:
                ok, note = plex.upload_playlist(str(path))
                assert ok == (expected_posts == 2), note
                assert post.call_count == expected_posts and sleep.call_count <= 12
                if not ok:
                    assert isinstance(note, plex.UnconfirmedPlaylist)
        post.reset_mock()
        post.side_effect = None
        tracks = files[::-1]
        with patch.object(plex, "all_sections", side_effect=[section("1"), section("0")]), \
                patch.object(plex.time, "sleep"):
            ok, note = plex.upload_playlist(str(path))
            assert not ok and "Reihenfolge" in note and post.call_count == 2
