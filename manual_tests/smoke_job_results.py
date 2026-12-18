"""5.16: terminal job states, using a private beets DB and no network."""
import asyncio
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import paths, asis, bot, engine, fetch, ingest, jobs, playlists, session, spool, state, trash
from beets import config
from beets.library import Item
from musik.results import latest_id


def check(job, expected):
    sent = []
    bot._execute_job(job, sent.append)
    record = jobs.get_job(job["id"])
    assert record["status"] == expected, record
    assert sent[-1] == record["summary"], record
    if expected != "queued":
        assert jobs.queue_stats()["recent"][0] == record
    return record


def exclusive(fn, **kwargs):
    fn()
    return True


with tempfile.TemporaryDirectory() as tmp:
    paths.state_dir = jobs.state_dir = spool.state_dir = lambda: tmp
    config["library"] = os.path.join(tmp, "test.db")
    config["directory"] = tmp
    engine.setup_beets = lambda: None
    engine.restrict_sources = lambda sources: None
    lib = engine.open_library()
    engine.open_library = lambda: lib
    assert latest_id(lib) == 0
    lib.add(Item(path=os.fsencode(os.path.join(tmp, "held.mp3")), title="Held"))
    assert latest_id(lib) > 0
    bot._run_exclusive = exclusive
    bot._is_free_text = lambda q: False
    playlists.snapshot_ids = lambda: {1}
    bot.plex_mod.refresh_library = lambda: (False, "")
    playlists.upload = lambda states: []

    for kind in ("spotify", "youtube"):
        fj = fetch.FetchJob("id", kind, "tool", kind, tmp, "log", timed_out=True, returncode=1)
        fetch.run_fetch = lambda *a, **kw: [fj]
        record = check(jobs.add_job(kind, 0), "error")
        assert "Zeitlimit" in record["summary"] and record["steps"]["Download"]["failed"] == 1
        fj.files = ["file.mp3"]
        fj.returncode, fj.timed_out = 0, False
        with patch.object(bot, "_run_exclusive", return_value=False):
            check(jobs.add_job(kind, 0), "deferred")
        with patch("musik.scan.cmd_scan", return_value=0), \
                patch.object(playlists, "prepare", return_value=[]), \
                patch.object(fetch, "prepare_units", return_value=[]), \
                patch.object(engine, "cmd_import", return_value=130), \
                patch.object(asis, "cmd_asis") as fallback:
            record = check(jobs.add_job(kind, 0), "error")
            assert "RC 130" in record["summary"]
            fallback.assert_not_called()
        with patch.object(fetch, "_import_job"):
            fj.outcomes, fj.gained = [("duplicate", "Held")], 0
            check(jobs.add_job(kind, 0), "unchanged")
            fj.outcomes = [("asis", "Unverified")]
            assert "nicht eindeutig bestätigt" in check(jobs.add_job(kind, 0), "error")["summary"]
            fj.outcomes, fj.gained = [("auto", "New"), ("review", "Open")], 1
            check(jobs.add_job(kind, 0), "partial")

    with patch.object(ingest, "cmd_ingest", return_value=1) as run:
        with patch.object(bot, "_run_exclusive", return_value=False):
            check(dict(jobs.add_job("busy", 0), kind="ingest"), "deferred")
            run.assert_not_called()
        check(dict(jobs.add_job("rc", 0), kind="ingest"), "error")
        run.return_value = 0
        check(dict(jobs.add_job("empty", 0), kind="ingest"), "unchanged")
        pick = {"artist": "Artist", "title": "Requested"}
        with patch.object(playlists, "_items_since", return_value=[dict(pick, title="Other")]) as added:
            assert bot._ingest_result(pick).deferred == 1
            added.return_value = [pick]
            assert bot._ingest_result(pick).applied == 1

    def only_duplicates(self):
        self.duplicate_losers = [os.path.join(tmp, "dupe.mp3")]

    for spooled in (False, True):
        for rc in (0, 130):
            st = {"units": {}, "meta": {}}
            state.put_unit(st, {"path": tmp, "import_path": tmp, "status": "review",
                                "files": [], "singleton": True})
            state.save(st)
            job = dict(jobs.add_job("asis", 0), kind="asis", unit_paths=[tmp])
            with patch.object(session.MusikSession, "run", only_duplicates), \
                    patch.object(asis, "tags_complete", return_value=(True, "")), \
                    patch.object(trash, "trash_files"), patch.object(trash, "prune_empty_dirs"), \
                    patch.object(asis, "cmd_asis", side_effect=(lambda **kw: rc) if rc else asis.cmd_asis):
                expected = "error" if rc else "unchanged"
                if spooled:
                    with patch.object(bot, "_run_exclusive", return_value=False):
                        check(job, "queued")
                    assert not jobs.recover_interrupted()[1]
                    assert spool.drain_and_execute() == 1
                    saved = jobs.get_job(job["id"])
                    assert saved["status"] == expected, saved
                else:
                    saved = check(job, expected)
                assert saved["steps"]["As-is"]["applied"] == 0
                if not rc:
                    assert state.get_unit(state.load(), tmp)["status"] == "duplicate"
    reply = AsyncMock()
    update = SimpleNamespace(effective_message=SimpleNamespace(reply_text=reply))
    with patch.object(bot, "_authorized", return_value=True), \
            patch.object(bot, "_ingest_state_lines", return_value=""):
        asyncio.run(bot._cmd_status(update, None))
    assert saved["summary"].splitlines()[0] in reply.await_args.args[0]
    lib._close()
print("smoke_job_results OK")
