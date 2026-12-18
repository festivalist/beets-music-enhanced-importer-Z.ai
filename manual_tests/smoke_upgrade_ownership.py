"""Story 3.5: concurrent deliveries, stale ownership and quarantine faults."""
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import paths

home = tempfile.TemporaryDirectory()
os.environ["BEETSDIR"] = home.name
paths.CONFIG_FILE = os.path.join(home.name, "config.yaml")
from musik import scan, state, trash, upgrades as U


def audio(path, value=1):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, 8000, 0, "NONE", ""))
        stream.writeframes(bytes([value, 0]) * 8000)
    return path


def candidate():
    return dict(id=19, batch="batch1", artist="Alpha", title="Quartz",
                album="Example", length=1, path="old.wav")


class MG:
    def mg_config(self):
        return {}

    def available(self):
        return True

    def ensure_staging_layout(self):
        singles.mkdir(parents=True, exist_ok=True)

    def search(self, query, limit):
        return "token", [dict(artist="Alpha", title="Quartz", source="test", video_id="v")]

    def ranked_results(self, query, rows):
        return rows

    def download(self, pick, token):
        audio(singles / "Alpha - Quartz.wav")
        audio(singles / "Alpha different.wav", 2)
        return "job1"

    def wait_for_job(self, job_id):
        return dict(id=job_id, status="completed", source="test", video_id="v",
                    file_path="/music/Singles/Alpha - Quartz.wav")


def run(c, mg, accept):
    st = {"batches": [{"id": "batch1", "items": [c], "status": "queued"}]}
    U.save(st)
    def locked(fn, patience):
        fn()
        return True
    return U.cmd_batch("batch1", lock_runner=locked, mg_mod=mg,
                       apply_fn=accept, lib=type("Lib", (), {"items": lambda self: []})())


with tempfile.TemporaryDirectory() as tmp:
    incoming = Path(tmp) / "_incoming"
    singles = incoming / "musicgrabber" / "Singles"
    paths._config_data = lambda: {"musik": {"incoming_dir": str(incoming),
        "state_dir": str(Path(tmp) / "state"), "trash_dir": str(Path(tmp) / "_trash")}}
    foreign = audio(singles / "Alpha different.wav", 2)
    hidden = audio(singles / ".mg_staging" / "Alpha - Quartz.wav", 9)
    accepted = []
    with patch.object(U, "_gate_file", return_value=("ready", "")) as gate:
        lines, failed = run(candidate(), MG(), accepted.extend)
        assert failed == U.BatchCode.PARTIAL, lines
        assert len(accepted) == 1 and Path(accepted[0]).name == "Alpha - Quartz.wav"
        assert foreign.exists() and gate.call_count == 1
        assert Path(accepted[0]).parent.name.startswith(".upgrade-")
        assert hidden.exists()
        held = Path(accepted[0])
        item = U.load()["batches"][0]["items"][0]
        claimed = set()
        assert U._owned_file(item, incoming, claimed) == str(held)
        try:
            U._owned_file(item, incoming, claimed)
        except ValueError:
            pass
        else:
            raise AssertionError("same delivery claimed twice")
        assert item["delivery"]["job_id"] == "job1"
        assert scan.collect_audio_tree(str(incoming)) == [str(foreign)]
        playlist = incoming / "foreign.m3u"
        playlist.write_text(str(held), encoding="utf-8")
        assert scan.parse_playlist(str(playlist), str(incoming))[0] == []
        from musik import engine
        assert not engine._select(state.load(), ["pending"], None, str(incoming))
        # Another completed job pointing to the now-vacant original path
        # cannot rediscover the reserved file under its new name.
        from musik import musicgrabber
        assert musicgrabber.reserve_file(
            MG().wait_for_job("job2"), "job2", set(), MG().search("", 1)[1][0],
            "Singles", ".upgrade-", incoming) is None
        assert held.is_file() and foreign.is_file()
        # A second item may neither borrow the receipt nor re-use the old path.
        for bad in (dict(item, id=22), dict(item, delivery=None), dict(item, batch="other"),
                    dict(item, staged_path=str(foreign))):
            assert run(bad, MG(), accepted.extend)[1] == 1
        audio(held, 7)
        assert run(item, MG(), accepted.extend)[1] == 1
        assert gate.call_count == len(accepted) == 1


with tempfile.TemporaryDirectory() as tmp:
    from beets import config
    import subprocess

    incoming = Path(tmp) / "_incoming"
    singles = incoming / "musicgrabber" / "Singles"
    config["directory"] = str(Path(tmp) / "library")
    config["library"] = str(Path(tmp) / "test.db")
    config["import"]["move"] = True
    config["import"]["copy"] = False
    config["import"]["resume"] = False
    config["import"]["timid"] = False

    class FlacMG(MG):
        def download(self, pick, token):
            audio(singles / "Alpha different.wav", 2)
            wav = audio(Path(tmp) / "fixture.wav")
            exe = Path(paths.BIN_DIR) / "flac.exe"
            subprocess.run([str(exe) if exe.exists() else "flac", "--silent",
                            "-o", str(singles / "Alpha - Quartz.flac"), str(wav)], check=True)
            return "job1"

        def wait_for_job(self, job_id):
            return dict(super().wait_for_job(job_id), file_path="/music/Singles/Alpha - Quartz.flac")

    def stamp(path, cand):
        U._stamp_tags(path, cand)
        return "ready", ""

    from beets.library import Item
    from musik import plex, playlists, track_upgrade

    lib = engine.open_library()
    try:
        old = audio(Path(tmp) / "library" / "old.wav")
        song = Item.from_path(os.fsencode(old))
        song.artist = song.albumartist = "Alpha"
        song.album, song.title, song.track, song.disc = "Example", "Quartz", 1, 1
        songs = [song]
        for n in (2, 3):
            other = Item.from_path(os.fsencode(audio(old.with_name(f"{n}.wav"), n)))
            other.artist = other.albumartist = "Alpha"
            other.album, other.title, other.track, other.disc = "Example", f"Other {n}", n, 1
            songs.append(other)
        album = lib.add_album(songs)
        before = {i.id: i.path for i in album.items()}
        song = lib.get_item(song.id)
        c = dict(candidate(), id=song.id, path=str(old), albumartist="Alpha",
                 target=track_upgrade.binding(song))
        for stale in (dict(c, id=songs[1].id), dict(c, target=None),
                      dict(c, target=dict(c["target"], mb_trackid="other"))):
            try:
                track_upgrade.target(lib, stale)
            except ValueError:
                pass
            else:
                raise AssertionError("unverified album member accepted")
        pl = dict(job_id="list", name="List", m3u=str(Path(tmp) / "list.m3u"),
                  tracks=[dict(item_id=i.id, dest=os.fsdecode(i.path)) for i in
                          (song, songs[1], song, songs[2])])
        playlists.write_m3u(pl)
        playlists._save_state(pl)
        U.save({"batches": [{"id": "batch1", "items": [c], "status": "queued"},
                            {"id": "another", "items": [], "status": "done"}]})
        with patch.object(plex, "refresh_library", return_value=(True, "")), \
                patch.object(playlists, "upload", return_value=[]), \
                patch.object(U, "_gate_file", side_effect=stamp):
            with patch.object(Item, "store", side_effect=OSError("before DB commit")):
                lines, failed = U.cmd_batch("batch1", lock_runner=lambda fn, patience: (fn(), True)[1],
                                            mg_mod=FlacMG(), lib=lib)
            assert failed and "before DB commit" in str(lines), lines
            assert old.is_file() and {i.id: i.path for i in album.items()} == before
            assert not list(old.parent.rglob("*.flac"))
            assert playlists._load_state("list")["tracks"] == pl["tracks"]
            from musik import trash_journal as journal
            import errno

            def retry():
                return U.cmd_batch("batch1", lock_runner=lambda fn, patience: (fn(), True)[1],
                                   mg_mod=FlacMG(), lib=lib)

            with patch.object(Item, "move", side_effect=OSError(errno.ENOSPC, "disk full")):
                lines, failed = retry()
                assert failed and "disk full" in str(lines), lines
                assert old.is_file() and lib.get_item(song.id).path == before[song.id]
            with patch.object(playlists, "redirect_item", side_effect=OSError("interrupted")):
                lines, failed = retry()
                assert failed and "interrupted" in str(lines), lines
            op = journal.pending(journal.switch_path())
            assert op and op["old"] == str(old) and old.is_file()
            assert Path(op["new"]).is_file() and os.fsdecode(lib.get_item(song.id).path) == op["new"]
            assert playlists._load_state("list")["tracks"] == pl["tracks"]
            with patch.object(trash, "trash_files", return_value=[]):
                lines, failed = retry()
                assert failed and "not confirmed" in str(lines), lines
                assert old.is_file() and journal.pending(journal.switch_path()) == op
                assert playlists._load_state("list")["tracks"][0]["dest"] == op["new"]
            original_move = trash.trash_files

            def stop_after_old(files, *args):
                if files == [op["source"]]:
                    raise OSError("second move interrupted")
                return original_move(files, *args)

            with patch.object(trash, "trash_files", side_effect=stop_after_old):
                lines, failed = retry()
                assert failed and "second move interrupted" in str(lines), lines
                assert not old.exists() and Path(op["source"]).exists()
                assert journal.pending(journal.switch_path()) == op
            # Resume the real committed switch through the bot's job executor.
            from functools import partial
            from musik import bot, jobs

            sent = []
            with patch.object(jobs, "state_dir", return_value=tmp), \
                    patch.object(bot, "_run_exclusive", lambda fn, patience: (fn(), True)[1]), \
                    patch.object(U, "cmd_batch", partial(U.cmd_batch, mg_mod=FlacMG(), lib=lib)):
                job = jobs.add_job("Upgrade", 0)
                job.update(kind="upgrade_batch", batch_id="batch1")
                bot._execute_job(job, sent.append)
                finished = jobs.get_job(job["id"])
                assert finished["status"] == "done", finished
                assert sent[-1] == finished["summary"] and "1 ersetzt" in sent[-1]
            assert journal.pending(journal.switch_path()) is None
            assert journal.manifest().read_text(encoding="utf-8-sig").count(op["id"]) == 2
            assert U.load()["batches"][0]["results"]["replaced"] == 1, finished
            now = {i.id: i.path for i in album.items()}
            assert set(before) == set(now)
            assert [i for i in now if before[i] != now[i]] == [song.id]
            assert lib.get_item(song.id).format == "FLAC"
            assert all(os.path.isfile(os.fsdecode(f)) for f in now.values())
            assert not old.exists()
            updated = playlists._load_state("list")
            assert [t["dest"] for t in updated["tracks"]] == [
                os.fsdecode(now[t["item_id"]]) for t in pl["tracks"]]
            assert Path(pl["m3u"]).read_text(encoding="utf-8").count(os.fsdecode(now[song.id])) == 2
            assert (singles / "Alpha different.wav").is_file()

            # 5.17: verify the persisted post-tag file, not just its pathname.
            changed, = U.load()["batches"][0]["items"]
            assert U._reconcile(lib, [changed], "batch1")["replaced"] == 1
            assert U._reconcile(lib, [changed], "other")["unverified"] == 1
            for bad in (dict(changed, switch=None),
                        dict(changed, recording={}),
                        dict(changed, target=dict(changed["target"], mb_trackid="other")),
                        dict(changed, delivery=dict(changed["delivery"], job_id="foreign")),
                        dict(changed, switch=dict(op, old_score=op["new_score"])),
                        dict(changed, switch=dict(op, row_quality=["MP3", 128000]))):
                counts = U._reconcile(lib, [bad], "batch1")
                assert not counts["replaced"] and counts["unverified"] == 1, counts
            with patch.object(lib, "get_item", return_value=None):
                assert U._reconcile(lib, [changed], "batch1")["gone"] == 1
            with Path(changed["replacement_path"]).open("ab") as stream:
                stream.write(b"changed")
            assert U._reconcile(lib, [changed], "batch1")["unverified"] == 1
    finally:
        lib._close()


for case in ("title", "job", "source", "video", "stale", "hidden", "outside",
             "no_path", "search", "quarantine", "timeout"):
    with tempfile.TemporaryDirectory() as tmp:
        incoming = Path(tmp) / "_incoming"
        singles = incoming / "musicgrabber" / "Singles"
        foreign = audio(singles / "foreign.wav", 3)
        if case == "stale":
            audio(singles / "Alpha - Quartz.wav")
        if case == "hidden":
            audio(singles / ".hidden" / "Alpha - Quartz.wav")

        class BadMG(MG):
            def search(self, query, limit):
                token, rows = super().search(query, limit)
                if case == "search":
                    rows[0]["title"] = "Quartz Two"
                return token, rows

            def wait_for_job(self, job_id):
                from musik.musicgrabber import MGJobTimeout
                if case == "timeout":
                    raise MGJobTimeout("still writing")
                result = super().wait_for_job(job_id)
                result.update({
                    "title": {"title": "Something Else"},
                    "job": {"id": "job2"},
                    "source": {"source": "other"},
                    "video": {"video_id": "other"},
                    "hidden": {"file_path": "/music/Singles/.hidden/Alpha - Quartz.wav"},
                    "outside": {"file_path": "/music/Singles/../foreign.wav"},
                    "no_path": {"file_path": ""},
                }.get(case, {}))
                return result

        with patch.object(U, "_gate_file", return_value=("namesake", "different")) as gate, \
                patch.object(trash, "trash_files", side_effect=OSError("disk full")):
            lines, failed = run(candidate(), BadMG(), lambda _: sys.exit("foreign import"))
        assert failed == int(case != "search"), (case, lines)
        assert gate.call_count == int(case == "quarantine"), case
        assert foreign.exists()
        if case in ("quarantine", "title"):
            assert not U.delivery_marker().exists()
            assert not (singles / "Alpha - Quartz.wav").exists()
            assert len(list(incoming.glob(".upgrade-*/*.wav"))) == 1
            assert not any("Quartz" in f for f in scan.collect_audio_tree(str(incoming)))
            assert not state.units(state.load())
        elif case != "search":
            from musik import ingest, cleanup
            assert U.delivery_marker().exists()
            with patch.object(cleanup, "source_boundaries", create=True):
                try:
                    ingest._ingest_one(str(singles.parent))
                except RuntimeError as exc:
                    assert "MG-Upgrade" in str(exc)
                else:
                    raise AssertionError("ambiguous MG delivery entered normal ingest")

home.cleanup()
print("upgrade ownership checks passed")
