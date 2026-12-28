# -*- coding: utf-8 -*-
"""Track → album offer (2.5/2.10/2.11). Real temporary beets DB, files,
staging, gap insert and job store. No network, live ingest, Plex or Telegram.
"""

import asyncio
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch
import wave

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from musik import paths  # noqa: E402

# Even a standalone run must never load the checkout's beets config.
home = tempfile.TemporaryDirectory()
unittest.addModuleCleanup(home.cleanup)
os.environ["BEETSDIR"] = home.name
paths.CONFIG_FILE = os.path.join(home.name, "config.yaml")

from musik import (album_gaps, album_import, bot, engine, ingest, jobs,
                   musicgrabber as mg, plex, releases)  # noqa: E402
from beets import config  # noqa: E402
from beets.library import Album, Item  # noqa: E402

ARTIST_ID = "2e5b3c58-6098-4df8-9350-d217f5af3294"
OTHER_ID = "daa123f5-77f0-4d64-9fb5-05719e25c785"
RELEASE = "6d566ef6-199d-47f0-9df3-64c1f6f51a38"
GROUP = "d8008a53-9c22-3468-b1f4-6dcbe1c87418"
CANDS = [
    {"rg_mbid": "rg-album", "artist": "Example Band", "title": "Great Album",
     "type": "album", "year": "2001", "in_library": False},
    {"rg_mbid": "rg-new", "artist": "Example Band", "title": "Reissue Era",
     "type": "ep", "year": "2024", "in_library": True},
]


class AlbumOffer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=home.name)
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.music = root / "music"
        self.music.mkdir()
        self.incoming = self.music / "_incoming"
        self.staging = self.incoming / "musicgrabber" / "Albums"
        self.staging.mkdir(parents=True)
        self.patch(paths, "incoming_path", lambda: str(self.incoming))
        self.patch(paths, "trash_path", lambda: str(self.music / "_trash"))
        self.command = self.patch(album_gaps.subprocess, "run", Mock())
        config["directory"] = str(self.music)
        config["library"] = str(root / "test.db")
        self.lib = engine.open_library()
        self.addCleanup(self.lib._close)
        self.patch(engine, "open_library", lambda: self.lib)
        self.patch(jobs, "state_dir", lambda: str(root / "state"))
        self.patch(mg, "ensure_staging_layout", Mock())
        self.patch(mg, "resolve_release_group", Mock(return_value={
            "artist": "Example Band", "album_title": "Great Album",
            "release_mbid": "rel-1", "track_count": 12}))
        self.patch(mg, "download_album", Mock(return_value={
            "import_id": "imp-1", "track_count": 12}))
        # Exercise the real polling contract, including complete with zero
        # downloads. Only the HTTP response and the poll delay are fake.
        self.api = self.patch(mg, "_api", Mock(return_value={
            "status": "completed", "complete": True,
            "completed": 12, "total_tracks": 12}))
        self.patch(mg, "time", SimpleNamespace(
            sleep=Mock(), monotonic=Mock(return_value=0)))
        self.refresh = self.patch(plex, "refresh_library",
                                  Mock(return_value=(True, "Plex")))
        self.ingest = self.patch(ingest, "cmd_ingest", Mock(return_value=0))
        self.search = self.patch(releases, "track_album_candidates",
                                 Mock(return_value=CANDS))
        self.lookup = self.patch(releases.requests, "get", Mock(
            side_effect=releases.requests.ConnectionError("offline")))
        self.sources = self.patch(mg, "search", Mock(return_value=("", [])))
        self.send = Mock()
        self.patch(bot, "_ALBUM_OFFERS", {})
        self.patch(bot, "_authorized", lambda update: True)
        self.patch(bot, "_try_musicgrabber", Mock(return_value=True))
        self.patch(bot.fetch, "run_fetch", Mock(return_value=[]))
        self.busy = False
        self.locked = False
        self.locked_calls = 0

        def exclusive(fn, patience):
            if self.busy:
                return False
            before = self.ingest.call_count
            self.locked = True
            try:
                fn()
            finally:
                self.locked = False
                self.locked_calls += self.ingest.call_count - before
            return True

        self.lock = self.patch(bot, "_run_exclusive", Mock(side_effect=exclusive))
        self.single = self.seed("Single", ARTIST_ID, "recording-A")
        album = Album(album="Other album", albumartist="Example Band")
        self.lib.add(album)
        self.album_item = self.seed("Album", OTHER_ID, "recording-B", album.id)

    def patch(self, obj, name, value):
        p = patch.object(obj, name, value)
        self.addCleanup(p.stop)
        return p.start()

    def seed(self, name, artist_id, recording, album_id=None):
        path = self.music / (name + ".wav")
        with wave.open(str(path), "wb") as audio:
            audio.setparams((1, 2, 8000, 0, "NONE", ""))
            audio.writeframes(bytes([len(name), 0]) * 800)
        item = Item(path=os.fsencode(path), artist="Example Band", title="Song",
                    mb_artistid=artist_id, mb_trackid=recording, album_id=album_id)
        self.lib.add(item)
        item.added = 2 if album_id else 1
        item.store()
        return item

    def snapshot(self):
        files = {f.name: f.read_bytes() for f in self.music.glob("*.wav")}
        rows = list(self.lib._connection().iterdump())
        return files, rows

    def offer(self):
        bot._maybe_album_offer({"chat_id": 42}, "Example Band - Song", {}, self.send)
        buttons = [b for row in self.send.call_args.kwargs["markup"].inline_keyboard
                   for b in row]
        self.assertEqual([b.text for b in buttons[:2]],
                         ["💿 Great Album (2001)", "💽 Reissue Era (2024) ✓"])
        self.assertEqual(len(buttons), 3)
        self.assertTrue(buttons[2].callback_data.endswith(":no"))
        self.assertEqual(set(bot._ALBUM_OFFERS),
                         {b.callback_data.split(":", 1)[1] for b in buttons})
        return buttons[0].callback_data

    def job(self, payload, kind="album"):
        fields = {"kind": kind} if kind else {}
        return jobs.add_job("Album: Example Band - Great Album", 42,
                            album=payload, **fields)

    def edition(self, total, have=0):
        mg.resolve_release_group.return_value.update(release_mbid=RELEASE,
                                                     track_count=total)
        mg.download_album.return_value.update(track_count=total)
        self.api.return_value.update(total_tracks=total, completed=total)
        self.tracks = [
            {"position": n, "title": f"Title {n}", "length": 12000,
             "recording": {"id": f"12345678-0000-0000-0000-{n:012d}"}}
            for n in range(1, total + 1)]
        self.release = {"id": RELEASE, "title": "Great Album",
                        "artist-credit": [{"name": "Example Band"}],
                        "release-group": {"id": GROUP},
                        "media": [{"position": 1, "track-count": total,
                                   "tracks": self.tracks}]}
        self.lookup.side_effect = None
        self.lookup.return_value.status_code = 200
        self.lookup.return_value.json.return_value = self.release
        self.target = Album(album="Great Album", albumartist="Example Band",
                            mb_albumid=RELEASE, mb_releasegroupid=GROUP)
        if have:
            self.lib.add(self.target)
            for n in range(1, have + 1):
                self.add_position(n)

    def add_position(self, n, disc=1):
        track = self.tracks[n - 1]
        item = self.seed(f"Track {n}", ARTIST_ID, track["recording"]["id"],
                         self.target.id)
        item.update(dict(album=self.target.album, albumartist=self.target.albumartist,
                         mb_albumid=RELEASE, mb_releasegroupid=GROUP,
                         title=track["title"], disc=disc, track=track["position"]))
        item.store()
        return item

    def request_album(self, status, count):
        job = self.job({"rg_mbid": GROUP, "artist": "Example Band",
                        "album_title": "Great Album"})
        bot._execute_job(job, self.send)
        stored = jobs.get_job(job["id"])
        self.assertEqual(stored["status"], status, (stored["summary"], stored.get("album_check")))
        self.assertIn(count, stored["summary"])
        self.assertEqual(jobs.queue_stats()["recent"][0], stored)
        return stored

    def test_completed_download_empty_library(self):
        self.edition(10)
        self.request_album("error", "0/10")

    def test_partial_library(self):
        self.edition(14, have=7)
        self.request_album("partial", "7/14")
        self.assertEqual([c.args[0] for c in self.sources.call_args_list],
                         [f"Example Band - Title {n}" for n in range(8, 15)])
        mg.download_album.assert_not_called()

    def test_already_complete(self):
        self.edition(10, have=10)
        self.api.return_value.update(completed=0, failed=10)
        before = self.snapshot()
        self.request_album("done", "10/10")
        mg.download_album.assert_not_called()
        self.ingest.assert_not_called()
        self.sources.assert_not_called()
        self.assertEqual(before, self.snapshot())

    def test_settled_zero_of_ten(self):
        self.edition(10)
        self.api.return_value.update(completed=0, failed=10)
        stored = self.request_album("error", "0/10 im Bestand")
        self.assertEqual(len(stored["album_check"]["missing"]), 10)
        self.ingest.assert_not_called()
        self.sources.assert_not_called()

    def test_ingest_count_is_not_the_album_count(self):
        self.edition(14)

        def partial():
            self.assertTrue(self.locked)
            self.lib.add(self.target)
            for n in range(1, 8):
                self.add_position(n)
            return 0

        self.ingest.side_effect = partial
        stored = self.request_album("partial", "7/14 im Bestand")
        self.assertIn("14/14 geladen", stored["summary"])
        self.assertEqual(stored["album_check"]["missing"][0], "1.8 Title 8")
        self.assertEqual(self.sources.call_count, 7)
        self.assertEqual(jobs.recover_interrupted(), ([], []))
        self.patch(bot, "_ingest_state_lines", lambda: "")
        reply = AsyncMock()
        update = SimpleNamespace(effective_message=SimpleNamespace(reply_text=reply))
        asyncio.run(bot._cmd_status(update, None))
        self.assertIn("⚠️ Album teilweise vorhanden · 7/14", reply.call_args.args[0])

    def test_missing_incomplete_or_wrong_reference(self):
        self.edition(2)
        self.api.return_value["tracks"] = self.tracks
        for invalid in (None, dict(self.release, id=OTHER_ID),
                        dict(self.release, **{"release-group": {"id": OTHER_ID}}),
                        dict(self.release, media=[]),
                        dict(self.release, media=[dict(self.release["media"][0],
                                                       **{"track-count": 3})])):
            self.lookup.return_value.json.return_value = invalid
            self.request_album("unverified", "ungeprüft")
        self.sources.assert_not_called()

    def test_deezer_edition_or_mb_fallback(self):
        self.edition(2)
        self.release["barcode"] = "1234567890123"
        deezer = {"upc": self.release["barcode"], "title": "Great Album",
                  "artist": {"name": "Example Band"}, "nb_tracks": 2,
                  "tracks": {"data": [
                      {"track_position": n, "disk_number": 1, "duration": 12,
                       "title": f"Title {n}", "artist": {"name": "Example Band"}}
                      for n in (1, 2)]}}
        self.lookup.side_effect = lambda url, **kw: SimpleNamespace(
            status_code=200, json=lambda: deezer if "deezer.com" in url else self.release)
        self.assertIn("Deezer", album_import.reference(RELEASE, GROUP).source)
        deezer["tracks"]["data"][1]["disk_number"] = 2
        self.assertEqual(album_import.reference(RELEASE, GROUP).source, "MusicBrainz")
        deezer["tracks"]["data"][1]["disk_number"] = 1
        deezer["upc"] = "1234567890999"
        self.assertEqual(album_import.reference(RELEASE, GROUP).source, "MusicBrainz")

    def test_same_title_position_and_artist_are_not_a_recording(self):
        self.edition(7, have=7)
        items = list(self.target.items())
        items.sort(key=lambda i: i.track)
        items[1].mb_trackid = items[0].mb_trackid
        items[2].mb_albumid = OTHER_ID
        items[3].path = items[0].path
        items[4].path = os.fsencode(self.music / "absent.wav")
        Path(os.fsdecode(items[5].path)).write_bytes(b"not audio")
        items[6].mb_trackid = ""
        for item in items:
            item.store()
        before = self.snapshot()
        self.request_album("partial", "1/7 im Bestand")
        self.assertEqual(before, self.snapshot())
        self.sources.assert_not_called()  # no safe free position

    def test_release_group_cannot_merge_editions(self):
        self.edition(2, have=1)
        other = Album(album="Great Album", albumartist="Example Band",
                      mb_releasegroupid=GROUP, mb_albumid=OTHER_ID)
        self.lib.add(other)
        item = self.add_position(2)
        item.album_id = other.id
        item.mb_albumid = OTHER_ID
        item.store()
        self.request_album("partial", "1/2 im Bestand")
        self.assertEqual(self.sources.call_count, 1)
        other.mb_albumid = RELEASE
        other.store()
        self.request_album("unverified", "ungeprüft")
        self.assertEqual(self.sources.call_count, 1)
        mg.download_album.assert_not_called()

    def two_discs(self):
        self.edition(2, have=1)
        self.tracks[1]["position"] = 1
        self.release["media"] = [
            {"position": n, "track-count": 1, "tracks": [row]}
            for n, row in enumerate(self.tracks, 1)]

    def test_both_disc_numbering_schemes(self):
        self.two_discs()
        item = self.add_position(2, disc=2)
        self.request_album("done", "2/2 im Bestand")
        item.track = item.tracktotal = 2
        item.store()
        self.request_album("done", "2/2 im Bestand")
        item.disc = 1
        item.store()
        self.request_album("partial", "1/2 im Bestand")
        self.sources.assert_not_called()  # misplaced, do not duplicate

    @staticmethod
    def candidate(**changes):
        row = dict(video_id="12345678901", artist="Example Band", title="Title 2",
                   source="youtube", duration_secs=12, is_playlist=False,
                   relevance=100, quality_tier=1, quality="320 kbps")
        return dict(row, **changes)

    def test_source_gate(self):
        self.edition(2)
        track = album_import.reference(RELEASE, GROUP).tracks[1]
        for kw in (dict(artist="Example Band Tribute"), dict(title="Title 22"),
                   dict(title="Title 2 (Remix)"), dict(title="Title 2 - Edit"),
                   dict(title="Title 2 [Free DL]"), dict(duration_secs=21),
                   dict(duration_secs=3), dict(duration_secs=None),
                   dict(duration_secs=58, source="soundcloud"),
                   dict(duration_secs=3, source="soundcloud")):
            self.assertFalse(list(album_gaps.candidates(track, [self.candidate(**kw)])))
        for kw in (dict(duration_secs=20), dict(duration_secs=4),
                   dict(source="soundcloud", duration_secs=57)):
            self.assertTrue(list(album_gaps.candidates(track, [self.candidate(**kw)])))

    @staticmethod
    def audio(path, kbps, seconds=12):
        rate = 125 * kbps
        with wave.open(str(path), "wb") as stream:
            stream.setparams((1, 1, rate, 0, "NONE", ""))
            stream.writeframes(b"\x80" * (rate * seconds))

    def deliveries(self, *rates, seconds=12):
        self.sources.return_value = ("token", [self.candidate(video_id=str(i))
                                               for i in range(len(rates))])
        self.patch(mg, "download", Mock(side_effect=lambda row, *a, **k: row["video_id"]))

        def deliver(job_id, **kwargs):
            self.assertTrue(self.locked)
            self.audio(self.staging / f"{job_id}.wav", rates[int(job_id)], seconds)
            return dict(id=job_id, file_path=f"/music/Albums/{job_id}.wav")

        self.patch(mg, "wait_for_job", Mock(side_effect=deliver))

    def test_real_gap_insert_then_repeat(self):
        self.two_discs()
        cover = self.music / "cover.jpg"
        cover.write_bytes(b"cover fixture")
        self.target.artpath = os.fsencode(cover)
        self.target.store()
        self.deliveries(128, 192)
        stored = self.request_album("done", "2/2 im Bestand")
        self.assertEqual(stored["album_check"]["retries"][0]["kbps"], 192)
        self.assertEqual(mg.download.call_count, 2)
        tracks = sorted(self.target.items(), key=lambda it: it.disc)
        self.assertEqual([it.disc for it in tracks], [1, 2])
        self.assertEqual(tracks[1].mb_trackid, self.tracks[1]["recording"]["id"])
        self.assertEqual(tracks[1].mb_albumid, RELEASE)
        self.assertTrue(Path(os.fsdecode(tracks[1].path)).is_file())
        self.assertEqual(self.command.call_count, 2)
        self.assertEqual(self.command.call_args.args[0][-5:],
                         ["embedart", "-y", "-f", str(cover), f"id:{tracks[1].id}"])
        before = self.snapshot()
        self.request_album("done", "2/2 im Bestand")
        self.assertEqual(before, self.snapshot())
        self.assertEqual(len(list(self.target.items())), 2)
        self.sources.assert_called_once()
        mg.download_album.assert_not_called()

    def test_actual_quality_floor_and_duration(self):
        self.edition(2, have=1)
        self.deliveries(63)
        self.request_album("partial", "1/2 im Bestand")
        self.deliveries(320, seconds=21)
        self.request_album("partial", "1/2 im Bestand")
        self.deliveries(64)
        stored = self.request_album("done", "2/2 im Bestand")
        self.assertIn("64 kbit/s", stored["summary"])

    def test_no_downgrade_on_outage(self):
        self.edition(2, have=1)
        self.deliveries(128, 320)
        mg.download.side_effect = ["0", mg.MGUnavailable("offline")]
        self.request_album("partial", "1/2 im Bestand")
        self.assertFalse(list(self.staging.glob("*.wav")))
        self.assertFalse(list(self.incoming.glob(".album-gap-*")))

    def test_partial_busy_never_downloads(self):
        self.edition(2, have=1)
        self.busy = True
        self.request_album("unverified", "belegt")
        self.sources.assert_not_called()
        mg.download_album.assert_not_called()

    def test_conflicting_delivered_recording(self):
        self.edition(2, have=1)
        self.deliveries(320)
        deliver = mg.wait_for_job.side_effect

        def wrong_recording(job_id, **kwargs):
            job = deliver(job_id, **kwargs)
            item = Item.from_path(os.fsencode(self.staging / "0.wav"))
            item.mb_trackid = OTHER_ID
            item.write()
            return job

        mg.wait_for_job.side_effect = wrong_recording
        self.request_album("partial", "1/2 im Bestand")
        self.assertEqual(len(list(self.target.items())), 1)
        self.assertTrue((self.music / "_trash" / "manifest.csv").is_file())
        self.command.assert_not_called()

    def test_existing_or_unrelated_file_never_claimed(self):
        self.edition(2, have=1)
        self.deliveries(192)
        existing = self.staging / "0.wav"
        self.audio(existing, 192)
        original = existing.read_bytes()
        for path in ("/music/Albums/0.wav", "/music/Albums/../../Single.wav",
                     "/music/Singles/0.wav", "/music/Albums/.hidden/0.wav"):
            mg.wait_for_job.side_effect = None
            mg.wait_for_job.return_value = {"id": "0", "file_path": path}
            self.request_album("partial", "1/2 im Bestand")
            self.assertEqual(existing.read_bytes(), original)
        self.command.assert_not_called()

    def test_store_failure_after_move(self):
        self.edition(2, have=1)
        self.deliveries(192)
        original = Item.store
        failed = []

        def store(item, *args, **kwargs):
            path = Path(os.fsdecode(item.path))
            if item.title == "Title 2" and not path.is_relative_to(self.incoming):
                failed.append(path)
                raise OSError("store failed")
            return original(item, *args, **kwargs)

        self.patch(Item, "store", store)
        self.request_album("partial", "1/2 im Bestand")
        self.assertTrue(failed)
        self.assertFalse(failed[0].exists())
        self.assertEqual(len(list(self.target.items())), 1)
        manifest = self.music / "_trash" / "manifest.csv"
        self.assertIn("failed insert from", manifest.read_text(encoding="utf-8-sig"))
        self.assertEqual(len(list((self.music / "_trash").rglob("*.wav"))), 1)

    def test_scoped_soundcloud_fallback(self):
        self.edition(2, have=1)
        self.deliveries(160)
        url = "https://soundcloud.com/example/title2"
        self.sources.return_value = ("tok", [self.candidate(
            source="soundcloud", source_url=url, duration_secs=26)])
        mg.wait_for_job.side_effect = mg.MGJobFailed("below minimum bitrate")

        def command(argv, **kwargs):
            if "yt_dlp" in argv:
                self.assertEqual(argv[-1], url)
                self.assertTrue(Path(kwargs["cwd"]).is_relative_to(self.incoming))
                self.audio(Path(kwargs["cwd"]) / "audio.wav", 160, seconds=26)
            return SimpleNamespace(returncode=0)

        self.command.side_effect = command
        stored = self.request_album("done", "2/2 im Bestand")
        self.assertIn("160 kbit/s", stored["summary"])
        self.api.assert_not_called()

    def test_regular_source_before_local_fallback(self):
        self.edition(2, have=1)
        self.deliveries(128, 256)
        self.sources.return_value[1][0]["video_id"] = "12345678901"
        deliver = mg.wait_for_job.side_effect

        def below_minimum(job_id, **kwargs):
            if job_id == "12345678901":
                raise mg.MGJobFailed("below minimum bitrate")
            return deliver(job_id, **kwargs)

        mg.wait_for_job.side_effect = below_minimum
        local = self.patch(album_gaps, "_direct_audio", Mock())
        stored = self.request_album("done", "2/2 im Bestand")
        self.assertEqual(stored["album_check"]["retries"][0]["kbps"], 256)
        local.assert_not_called()

    def execute(self, job):
        files_before, rows_before = self.snapshot()
        bot._execute_job(job, self.send)
        stored = jobs.get_job(job["id"])
        files, rows = self.snapshot()
        self.assertEqual(files.keys(), files_before.keys(), stored["summary"])
        self.assertEqual(files, files_before)
        self.assertEqual(rows, rows_before)
        self.assertEqual(self.ingest.call_count, self.locked_calls)
        self.assertNotEqual(stored["status"], "done")
        self.assertTrue(stored["finished"])
        self.assertEqual(stored["summary"], self.send.call_args.args[0])
        self.assertNotIn("importiert", stored["summary"])
        self.assertNotIn("entfernt", stored["summary"])
        self.assertEqual(jobs.queue_stats()["recent"][0], stored)
        self.refresh.assert_not_called()  # the real ingest owns Plex sync
        return stored

    def test_offer_callback_restart_and_full_download(self):
        data = self.offer()
        # A newer album row with identical names is not the requested single.
        self.assertEqual(self.search.call_args.kwargs["artist_mbid"], ARTIST_ID)
        queue = asyncio.Queue()
        query = SimpleNamespace(data=data, answer=AsyncMock(),
                                edit_message_text=AsyncMock())
        update = SimpleNamespace(callback_query=query,
                                 effective_chat=SimpleNamespace(id=42))
        context = SimpleNamespace(bot_data={"queue": queue})
        asyncio.run(bot._on_album_callback(update, context))
        queued = queue.get_nowait()
        self.assertNotIn(data.split(":", 1)[1], bot._ALBUM_OFFERS)
        killed, recovered = jobs.recover_interrupted()
        self.assertEqual((killed, recovered), ([], [queued]))
        offer = recovered[0]["album"]
        self.assertEqual(offer["rg_mbid"], "rg-album")
        self.assertEqual((offer["track_artist"], offer["track_title"]),
                         ("Example Band", "Song"))
        self.assertNotIn("singleton_id", offer)
        stored = self.execute(recovered[0])
        self.assertEqual(stored["status"], "unverified")
        self.assertIn("12/12", stored["summary"])
        self.assertIn("ungeprüft", stored["summary"])
        self.lock.assert_called_once()
        self.ingest.assert_called_once_with()
        self.assertEqual(jobs.recover_interrupted(), ([], []))
        self.patch(bot, "_ingest_state_lines", lambda: "")
        update.effective_message = SimpleNamespace(reply_text=AsyncMock())
        asyncio.run(bot._cmd_status(update, context))
        reply = update.effective_message.reply_text.call_args.args[0]
        self.assertIn("⚠️ Album ungeprüft", reply)

    def test_same_names_other_recording(self):
        other = self.seed("Namesake", OTHER_ID, "recording-C")
        self.offer()
        self.assertIsNone(self.search.call_args.kwargs["artist_mbid"])
        self.api.return_value["tracks"] = [
            {"status": "completed", "artist": "Example Band", "song": "Song",
             "mb_trackid": self.single.mb_trackid}]
        stored = self.execute(self.job({"rg_mbid": "rg-album",
                                        "singleton_id": other.id}))
        self.assertEqual(stored["status"], "unverified")

    def test_completed_ep_cannot_retire_album_item(self):
        self.api.return_value.update(completed=4, total_tracks=4)
        stored = self.execute(self.job({"rg_mbid": "rg-new", "type": "ep",
                                        "singleton_id": self.album_item.id}))
        self.assertEqual(stored["status"], "unverified")
        self.assertIn("4/4", stored["summary"])
        self.ingest.assert_called_once_with()

    def test_empty_busy_album_row(self):
        self.api.return_value.update(completed=0, total_tracks=10, failed=10)
        self.busy = True
        key = self.offer().split(":", 1)[1]
        stored = self.execute(self.job(bot._ALBUM_OFFERS[key]))
        # A settled 0/10 without an independent track list cannot tell
        # whether a release is missing. Import-level errors still fail.
        self.assertEqual(stored["status"], "unverified")
        self.assertIn("0/10", stored["summary"])
        self.assertIn("10 nicht lieferbar", stored["summary"])
        self.ingest.assert_not_called()
        self.lock.assert_not_called()

    def test_busy_with_download_legacy_album_row(self):
        self.busy = True
        # Old on-disk jobs lacked kind and could refer to an album item.
        job = self.job({"rg_mbid": "rg-album", "singleton_id": self.album_item.id},
                       kind=None)
        stored = self.execute(job)
        self.lock.assert_called_once()
        self.ingest.assert_not_called()
        self.assertEqual(stored["status"], "unverified")
        self.assertIn("belegt", stored["summary"])
        self.assertIn("Timer", stored["summary"])

    def test_missing_target_legacy_job(self):
        self.api.side_effect = [
            {"completed": 6, "total_tracks": 12, "failed": 1},
            {"complete": True, "completed": 11, "total_tracks": 12,
             "tracks": [{"status": "failed", "song": "Song"}]},
        ]
        stored = self.execute(self.job({
            "rg_mbid": "rg-album", "singleton_id": self.single.id,
            "track_artist": "Example Band", "track_title": "Song"}))
        self.assertEqual(stored["status"], "unverified")
        self.assertIn("11/12", stored["summary"])
        self.assertIn("Song", stored["summary"])
        self.assertTrue(any("6/12" in c.args[0] for c in self.send.call_args_list))
        self.assertEqual(stored["mg_import"]["import_id"], "imp-1")
        self.ingest.assert_called_once_with()

    def test_skipped_is_not_proof_of_import(self):
        self.api.return_value.update(completed=0, dupe_skipped=12)
        stored = self.execute(self.job({"rg_mbid": "rg-album"}))
        self.assertEqual(stored["status"], "unverified")
        self.assertIn("übersprungen", stored["summary"])
        self.ingest.assert_not_called()

    def test_download_failure(self):
        self.api.return_value = {"status": "error", "error": "timeout"}
        stored = self.execute(self.job({"rg_mbid": "rg-album"}))
        self.assertEqual(stored["status"], "error")
        self.assertIn("Spotify-Album-Link", stored["summary"])
        self.ingest.assert_not_called()
        bot.fetch.run_fetch.assert_not_called()

    def test_ingest_failure(self):
        self.ingest.return_value = 1
        stored = self.execute(self.job({"rg_mbid": "rg-album",
                                        "singleton_id": self.single.id}))
        self.assertEqual(stored["status"], "error")
        self.assertIn("Ingest fehlgeschlagen", stored["summary"])
        self.assertNotIn("Spotify", stored["summary"])

    def test_ingest_exception(self):
        self.ingest.side_effect = OSError("read-only")
        stored = self.execute(self.job({"rg_mbid": "rg-album"}))
        self.assertEqual(stored["status"], "error")
        self.assertIn("read-only", stored["summary"])
        self.assertNotIn("Spotify", stored["summary"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
