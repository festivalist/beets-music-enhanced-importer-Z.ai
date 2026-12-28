# -*- coding: utf-8 -*-
"""Stories 6.7/2.12: exercise the pre-pass with real tags, moves and beets
rows in a private library. No service, external command or user config.
"""

import csv
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from musik import paths  # noqa: E402

home = tempfile.TemporaryDirectory()
unittest.addModuleCleanup(home.cleanup)
os.environ["BEETSDIR"] = home.name
paths.CONFIG_FILE = os.path.join(home.name, "config.yaml")

from musik import (asis, cleanup, engine, fetch, ingest, playlists, report,
                   scan, state, trash)  # noqa: E402
from beets import config  # noqa: E402
from beets.library import Album, Item  # noqa: E402

FRAME = b"\xff\xfb\x90\x00" + bytes(413)  # as in smoke_repair_folder
RELEASE = "6d566ef6-199d-47f0-9df3-64c1f6f51a38"
OTHER = "2e5b3c58-6098-4df8-9350-d217f5af3294"


class GapFill(unittest.TestCase):
    def stub(self, obj, name, **kwargs):
        p = patch.object(obj, name, **kwargs)
        self.addCleanup(p.stop)
        return p.start()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=home.name)
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.music = root / "music"
        self.incoming = self.music / "_incoming"
        self.folder = self.incoming / "album"
        self.folder.mkdir(parents=True)
        self.stub(paths, "state_dir", return_value=str(root / "state"))
        self.stub(paths, "reports_dir", return_value=str(root / "reports"))
        self.stub(paths, "incoming_path", return_value=str(self.incoming))
        self.stub(paths, "trash_path", return_value=str(self.music / "_trash"))
        self.commands = self.stub(fetch.subprocess, "run")
        config["directory"] = str(self.music)
        config["library"] = str(root / "test.db")
        self.lib = engine.open_library()
        self.addCleanup(self.lib._close)
        self.stub(engine, "open_library", return_value=self.lib)

    def album(self, artist="Alpha", **fields):
        target = Album(album="Home", albumartist=artist, **fields)
        self.lib.add(target)
        return target

    def held(self, target, n=1, title="One", disc=1, artist=None, **fields):
        path = self.music / f"held-{len(self.lib.items())}.mp3"
        path.write_bytes(FRAME * 3)
        item = Item(path=os.fsencode(path), album_id=target.id, album=target.album,
                    albumartist=target.albumartist, artist=artist or target.albumartist,
                    disc=disc, track=n, title=title, mb_albumid=target.mb_albumid, **fields)
        self.lib.add(item)
        return path

    def stage(self, n=1, title="One", disc=1, artist="Alpha", **fields):
        path = self.folder / f"in-{len(list(self.folder.glob('*.mp3')))}.mp3"
        path.write_bytes(FRAME * 3)
        item = Item.from_path(os.fsencode(path))
        item.update(dict(album="Home", albumartist=artist, artist=artist, disc=disc,
                         track=n, title=title) | fields)
        item.write()
        return path

    def prepare(self, **fields):
        files = scan.audio_files_in(str(self.folder))
        st = state.load()
        unit = scan.make_unit(str(self.folder), str(self.folder), files, "album")
        self.assertEqual(len(files), unit["n_files"])
        unit.update(fields)
        state.put_unit(st, unit)
        state.save(st)
        self.notes = fetch.prepare_units(str(self.incoming))
        return state.get_unit(state.load(), str(self.folder))

    def untouched(self, **fields):
        files = {f: f.read_bytes() for f in self.folder.glob("*.mp3")}
        before = list(self.lib._connection().iterdump())
        with patch.object(fetch, "_insert_gap_tracks", wraps=fetch._insert_gap_tracks) as insert:
            unit = self.prepare(**fields)
            insert.assert_not_called()
        self.assertEqual(unit["status"], "pending", unit)
        self.assertCountEqual(unit["files"], list(map(str, files)))
        self.assertEqual(unit["n_files"], len(files))
        self.assertEqual(list(self.lib._connection().iterdump()), before)
        self.assertEqual({f: f.read_bytes() for f in files}, files)
        self.assertFalse((Path(paths.trash_path()) / "manifest.csv").exists())
        self.commands.assert_not_called()
        self.assertFalse(self.notes)
        return unit

    def test_homonym_wrong_artist_gap(self):
        self.held(self.album())
        self.stage(2, "Two", artist="Beta")
        self.assertTrue(self.untouched()["singleton"])

    def test_homonym_wrong_artist_known(self):
        self.held(self.album())
        self.stage(artist="Beta")
        self.untouched()

    def test_mixed_unit_no_partial_discard(self):
        self.held(self.album())
        self.stage()
        self.stage(2, "Two", artist="Beta")
        self.untouched()

    def test_ambiguous_editions(self):
        self.held(self.album(mb_albumid=RELEASE))
        self.held(self.album(mb_albumid=OTHER))
        self.stage()
        self.stage(2, "Two")
        self.untouched()

    def test_missing_file(self):
        self.held(self.album()).unlink()
        self.stage()
        self.untouched()

    def test_bad_file_blocks_whole_album(self):
        target = self.album()
        self.held(target)
        self.held(target, 2, "Two").write_bytes(b"not audio")
        self.stage()
        self.stage(3, "Three")
        self.untouched()

    def test_staging_or_trash_is_not_inventory(self):
        target = self.album()
        self.held(target)
        self.stage()
        row = next(iter(target.items()))
        for folder in (self.incoming, self.music / "_trash"):
            with self.subTest(folder=folder):
                folder.mkdir(exist_ok=True)
                path = folder / "uncommitted.mp3"
                path.write_bytes(FRAME * 3)
                row.path = os.fsencode(path)
                row.store()
                self.untouched()

    def test_no_title_only_discard(self):
        self.held(self.album())
        self.stage(0)
        self.untouched()

    def test_conflicts_keep_the_entire_download(self):
        self.held(self.album(year=2019), tracktotal=3, mb_trackid=RELEASE)
        for i, tags in enumerate([
            dict(album="Other"), dict(album="Home (Deluxe)"), dict(artist=""),
            dict(artist="Beta", albumartist="Alpha"), dict(albumartist="Beta"),
            dict(year=2025), dict(tracktotal=5), dict(title="One (Live)", n=1),
            dict(mb_albumid=OTHER), dict(n=1), dict(n=0), dict(title=""),
        ]):
            with self.subTest(tags=tags):
                self.folder = self.incoming / str(i)
                self.folder.mkdir()
                self.stage()
                self.stage(**(dict(n=2, title="Two") | tags))
                self.untouched()

    def test_conflicting_recording_in_occupied_slot(self):
        self.held(self.album(), mb_trackid=RELEASE)
        self.stage(mb_trackid=OTHER)
        self.untouched()

    def test_conflicting_artist_id(self):
        self.held(self.album(mb_albumartistid=RELEASE))
        path = self.stage(mb_artistid=OTHER, mb_artistids=[OTHER])
        self.assertEqual(Item.from_path(os.fsencode(path)).mb_artistid, OTHER)
        self.untouched()

    def test_unknown_disc_cannot_override_album(self):
        self.held(self.album(disctotal=2))
        self.stage(disc=0)
        self.untouched()

    def test_different_non_latin_artists(self):
        self.held(self.album("水"))
        self.stage(artist="甲")
        self.untouched()

    def test_renumbering_is_not_a_gap(self):
        self.held(self.album(mb_albumid=RELEASE), n=6, disc=2)
        self.stage(n=1, disc=2, mb_albumid=RELEASE)
        self.untouched()

    def test_ghost_album_is_not_a_reference(self):
        self.album(mb_albumid=RELEASE)
        self.stage(mb_albumid=RELEASE)
        self.untouched()

    def test_wrong_version_in_occupied_slot(self):
        self.held(self.album())
        self.stage(title="One (Live)")
        self.untouched()

    def test_multiple_rows_one_position(self):
        target = self.album()
        self.held(target)
        self.held(target)
        self.stage()
        self.untouched()

    def test_va_stays_with_importer(self):
        target = self.album("Various Artists", mb_albumid=RELEASE)
        self.held(target, artist="Alpha")
        self.stage(albumartist="Various Artists", mb_albumid=RELEASE)
        self.stage(2, "Two", artist="Beta", albumartist="Various Artists", mb_albumid=RELEASE)
        self.untouched()

    def test_duplicate_release_id(self):
        self.held(self.album(mb_albumid=RELEASE))
        self.held(self.album(mb_albumid=RELEASE))
        self.stage(mb_albumid=RELEASE)
        self.untouched()

    def test_release_id_does_not_override_artist(self):
        self.held(self.album(mb_albumid=RELEASE))
        self.stage(artist="Beta", mb_albumid=RELEASE)
        self.untouched()

    def test_foreign_release_same_artist_and_name(self):
        self.held(self.album(mb_albumid=RELEASE))
        self.stage(mb_albumid=OTHER)
        self.untouched()

    def test_conflicting_mg_sidecar(self):
        self.held(self.album(mb_albumid=RELEASE))
        self.stage(mb_albumid=RELEASE)
        sidecar = self.folder / ".albuminfo"
        sidecar.write_text(json.dumps({"release_mbid": OTHER}), encoding="utf-8")
        self.untouched()

    def test_disjoint_without_release_id(self):
        self.held(self.album())
        self.stage(2, "Two")
        self.untouched()

    def test_disc_required_on_multidisc(self):
        self.held(self.album(), disctotal=2)
        self.stage(disc=0)
        self.untouched()

    def test_both_discs_track_one_known(self):
        target = self.album()
        self.held(target, disc=1)
        self.held(target, disc=2, title="Other")
        self.stage(disc=2, title="Other")
        self.stage(disc=1)
        unit = self.prepare()
        self.assertEqual(unit["status"], "duplicate")
        self.assertEqual(unit["files"], [])
        self.assertEqual(len(list(Path(paths.trash_path()).rglob("*.mp3"))), 2)
        self.assertEqual(len(target.items()), 2)
        self.commands.assert_not_called()

    def test_release_id_picks_only_correct_edition(self):
        other = self.album(mb_albumid=OTHER)
        target = self.album(mb_albumid=RELEASE)
        self.held(other)
        self.held(target)
        self.stage(2, "Two", mb_albumid=RELEASE)
        self.assertEqual(self.prepare()["status"], "auto")
        self.assertEqual(len(other.items()), 1)
        self.assertCountEqual([i.track for i in target.items()], [1, 2])

    def test_partial_redownload_and_repeat_without_mb(self):
        other = self.album("Beta")
        target = self.album(albumtype="ep")
        self.held(other)
        self.held(target)
        for status in ("auto", "duplicate"):
            self.folder.mkdir(parents=True, exist_ok=True)
            self.stage(disc=0)
            self.stage(2, "Two", disc=0)
            unit = self.prepare()
            self.assertEqual(unit["status"], status, unit)
            self.assertEqual(unit["files"], [])
            self.assertEqual(len(other.items()), 1)
            self.assertCountEqual([i.track for i in target.items()], [1, 2])
            self.assertTrue(all(i.disc == 1 for i in target.items()))
            self.assertTrue(all(scan.readable_file(os.fsdecode(i.path)) for i in target.items()))
        self.assertNotIn("vollständig", self.notes[0])
        self.assertEqual(len(list(Path(paths.trash_path()).rglob("*.mp3"))), 3)
        self.commands.assert_called_once()

    def test_failure_before_move_keeps_only_pending_file(self):
        target = self.album()
        self.held(target)
        self.stage()
        self.stage(2, "Two")
        pending = self.stage(3, "Three")
        move = Item.move

        def partial(item, **kwargs):
            if item.track != 3:
                move(item, **kwargs)
            # beets can also silently skip a move

        with patch.object(Item, "move", partial):
            unit = self.prepare()
        self.assertEqual(unit["status"], "pending")
        self.assertEqual(unit["files"], [str(pending)])
        self.assertEqual(unit["n_files"], 1)
        self.assertTrue(pending.is_file())
        self.assertCountEqual([i.track for i in target.items()], [1, 2])
        self.assertIn("über normalen Import", self.notes[0])

    def test_unrelated_units_do_not_save(self):
        self.held(self.album())
        path = self.stage()
        st = state.load()
        for name, fields in [
                ("done", dict(status="auto")), ("playlist", dict(kind="playlist")),
                ("split", dict(split_into_singletons=True)), ("single", dict(singleton=True)),
                ("../elsewhere", {})]:
            unit = dict(path=str(self.incoming / name), files=[str(path)], status="pending")
            state.put_unit(st, unit | fields)
        state.save(st)
        with patch.object(state, "save") as save:
            self.assertFalse(fetch.prepare_units(str(self.incoming)))
            save.assert_not_called()
        self.assertTrue(path.is_file())

    def staging_fixture(self, relative):
        self.folder = self.incoming / relative
        self.folder.mkdir(parents=True)
        self.held(self.album())
        self.stage()
        self.stage(2, "Two")
        self.stub(report, "write_scan_report")
        self.stub(engine, "cmd_import", return_value=0)
        self.stub(asis, "cmd_asis", return_value=0)
        self.stub(cleanup, "cmd_cleanup")
        self.stub(playlists, "snapshot_ids", return_value=set())
        self.stub(playlists, "build", return_value=[])

    def assert_playlist_intact(self):
        unit = state.get_unit(state.load(), str(self.folder))
        self.assertEqual(unit["status"], "pending")
        self.assertEqual(len(list(self.folder.glob("*.mp3"))), 2)
        self.assertEqual(len(self.lib.items()), 1)
        self.commands.assert_not_called()
        return unit

    def test_mg_split_before_gap_fill(self):
        self.staging_fixture("musicgrabber/Playlists/Mix")
        plans = ingest._ingest_one(str(self.incoming), set())
        self.assertEqual(len(plans), 1)
        self.assertEqual(len(plans[0]["specs"][0]["entries"]), 2)
        self.assertTrue(self.assert_playlist_intact()["split_into_singletons"])

    def test_direct_mg_playlist_staging(self):
        self.staging_fixture("musicgrabber/Playlists/Mix")
        self.untouched()

    def test_interrupted_spotify_playlist(self):
        self.staging_fixture("fetch-spotify-mix")
        fetch.write_context(str(self.folder), "spotify", "https://open.spotify.com/playlist/mix")
        self.stub(playlists, "_spotify_oembed_name", return_value="Mix")
        plans = ingest._ingest_one(str(self.incoming), set())
        self.assertEqual(len(plans), 1)
        self.assertEqual(len(plans[0]["specs"][0]["entries"]), 2)
        self.assert_playlist_intact()

    def test_youtube_fetch_playlist(self):
        self.staging_fixture("fetch-youtube-mix")
        fetch.write_context(str(self.folder), "youtube", "https://youtube.com/playlist?list=mix")
        self.stub(playlists, "_youtube_order", return_value=None)
        job = fetch.job_from_dir(str(self.folder))
        fetch._import_job(job)
        self.assert_playlist_intact()
        self.assertFalse(job.prep_notes)

    def test_fetch_album_backfills_only_added_item(self):
        self.staging_fixture("fetch-spotify-album")
        fetch.write_context(str(self.folder), "spotify", "https://open.spotify.com/album/example")
        job = fetch.job_from_dir(str(self.folder))
        enrich = self.stub(fetch, "enrich_albums")
        outcomes = fetch._import_job(job)
        self.assertEqual(outcomes, [("auto", "Alpha - Home")])
        added, = [it for it in self.lib.items() if it.track == 2]
        self.commands.assert_called_once()
        self.assertEqual(self.commands.call_args.args[0][-1], f"id:{added.id}")
        enrich.assert_not_called()

    def test_disc_two_is_a_gap(self):
        target = self.album(mb_albumid=RELEASE)
        self.held(target, disctotal=2)
        self.stage(disc=2, disctotal=2, mb_albumid=RELEASE)
        unit = self.prepare()
        self.assertEqual(unit["status"], "auto", unit)
        self.assertCountEqual([(i.disc, i.track) for i in target.items()], [(1, 1), (2, 1)])

    def test_store_failure_after_move(self):
        target = self.album(mb_albumid=RELEASE)
        self.held(target)
        source = self.stage(2, "Two", mb_albumid=RELEASE)
        original = source.read_bytes()
        store = Item.store
        moved = []

        def fail_after_move(item, *args, **kwargs):
            if item.track == 2 and not source.exists():
                moved.append(Path(os.fsdecode(item.path)))
                raise OSError("injected post-move store failure")
            return store(item, *args, **kwargs)

        with patch.object(Item, "store", fail_after_move):
            unit = self.prepare()
        self.assertEqual(len(moved), 1)
        self.assertEqual(len(target.items()), 1)
        self.assertEqual(unit["status"], "error")
        with open(trash.manifest_file(), encoding="utf-8-sig", newline="") as fh:
            row, = csv.DictReader(fh)
        self.assertEqual(row["reason"], "album-gap")
        self.assertIn(str(source), row["detail"])
        self.assertEqual(Path(row["original_path"]), moved[0])
        self.assertEqual(Path(row["trash_path"]).read_bytes(), original)
        self.assertFalse(moved[0].exists())
        self.assertEqual(unit["files"], [])
        self.commands.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
