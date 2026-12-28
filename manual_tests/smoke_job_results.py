"""5.16: verify what the bot actually delivered, including spool handoff."""
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import paths, jobs, bot, fetch, spool, ingest, asis, engine, state, playlists
from musik.session import MusikSession
from beets import config


def execute(expected, hint, *, queued=False, **fields):
    sent = []
    job = jobs.add_job("https://youtu.be/example", 0, **fields)
    if queued:
        with patch.object(bot, "_run_exclusive", return_value=False):
            bot._execute_job(job, sent.append)
        assert jobs.get_job(job["id"])["status"] == "queued"
        assert spool.drain_and_execute() == 1
    else:
        bot._execute_job(job, sent.append)
    stored = jobs.get_job(job["id"])
    assert stored["status"] == expected and hint in stored["summary"], stored
    assert queued or sent[-1] == stored["summary"]
    assert stored == jobs.queue_stats()["recent"][0]


with tempfile.TemporaryDirectory() as tmp:
    paths.state_dir = jobs.state_dir = lambda: tmp
    paths.CONFIG_FILE = os.path.join(tmp, "config.yaml")
    config["library"] = os.path.join(tmp, "test.db")
    config["directory"] = os.path.join(tmp, "library")
    config["plugins"] = []

    fj = fetch.FetchJob("test", "youtube", "somedl", "url", tmp, "log",
                        timed_out=True, returncode=1)
    with patch.object(fetch, "run_fetch", return_value=[fj]), patch.object(fetch, "_import_job") as imp:
        execute("error", "Zeitlimit")
        imp.assert_not_called()
        fj.files = ["song"]
        fj.added = 1
        with patch.object(bot.plex_mod, "refresh_library", return_value=(True, "")):
            execute("partial", "1 angewandt")
        fj.timed_out, fj.returncode, fj.added = False, 0, 0
        fj.outcomes = [("duplicate", "song")]
        execute("unverified", "1 unverändert")
        fj.outcomes = [("asis", "song")]
        execute("unverified", "kein beets-Zugang bestätigt")
        imp.side_effect = RuntimeError("RC 2")
        execute("error", "RC 2")
    # The real import chain must stop before fallback/cleanup after a bad RC.
    with patch.object(fetch, "run_fetch", return_value=[fj]), \
            patch.object(playlists, "prepare", return_value=[]), \
            patch.object(playlists, "snapshot_ids", return_value=set()), \
            patch("musik.scan.cmd_scan", return_value=0), \
            patch.object(fetch, "prepare_units", return_value=[]), \
            patch.object(engine, "cmd_import", return_value=130), \
            patch.object(asis, "cmd_asis") as fallback, patch("musik.cleanup.cmd_cleanup") as cleanup:
        execute("error", "RC 130")
        fallback.assert_not_called()
        cleanup.assert_not_called()
    with patch.object(bot, "_run_exclusive", return_value=False):
        execute("partial", "1 zurückgestellt", kind="ingest")
        execute("partial", "erneut senden")
    with patch.object(playlists, "snapshot_ids", return_value=set()), patch.object(ingest, "cmd_ingest") as run:
        run.return_value = 1
        execute("error", "RC 1", kind="ingest")
        run.return_value = 0
        execute("unverified", "1 unverändert", kind="ingest")

    pick = dict(artist="Artist", title="Track")
    with patch.object(playlists, "snapshot_ids", side_effect=[{1}, {1, 2}] * 2), \
            patch.object(ingest, "cmd_ingest", return_value=0), \
            patch.object(engine, "open_library") as library:
        item = library.return_value.get_item.return_value
        item.artist, item.title, item.path = "Artist", "Other", __file__
        assert bot._ingest_result(pick).unchanged == 1
        item.title = "Track"
        assert bot._ingest_result(pick).applied == 1

    lib = engine.open_library()
    try:
        for queued in (False, True):
            path = os.path.join(tmp, str(queued))
            st = state.load()
            state.put_unit(st, dict(path=path, import_path=path, status="review", singleton=True, files=[]))
            state.save(st)

            with patch.object(asis, "cmd_asis", return_value=130):
                execute("error", "RC 130", kind="asis", queued=queued, unit_paths=[path])
                assert not spool.take()

            def duplicates(session):
                session.duplicate_losers = ["duplicate.mp3"]

            with patch.object(engine, "setup_beets"), patch.object(engine, "restrict_sources"), \
                    patch.object(engine, "open_library", return_value=lib), \
                    patch.object(asis, "tags_complete", return_value=(True, "")), \
                    patch.object(MusikSession, "run", duplicates), \
                    patch.object(MusikSession, "archive_duplicates"), patch.object(engine, "trash_unreadable"):
                execute("unverified", "1 unverändert", kind="asis", queued=queued, unit_paths=[path])
            assert state.get_unit(state.load(), path)["status"] == "duplicate"
    finally:
        lib._close()
