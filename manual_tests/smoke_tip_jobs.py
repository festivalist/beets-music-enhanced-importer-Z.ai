"""15.2: isolate the Pi inbox, MG responses, library and Telegram."""

import asyncio
from contextlib import closing, nullcontext
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import tip_jobs as worker, tip_tracks as tracks, tips

day = "2026-01-01"
issue = dict(date=day, run_id="be9452a1-0ef0-46a9-8c64-94da6caf05db",
             tips=[dict(artist="Test", title="Record", kind="album", genre="Rock",
                        source="https://test.bandcamp.com/album/record")])


def smoke(root):
    path = root / "tips.db"
    with closing(tips.open_db(path)) as db:
        tips.record(db, issue, "pi")
    with patch.object(tips, "REMOTE", path), closing(worker.connect()) as db, \
            patch.object(worker.jobs, "load_jobs", return_value=[]), \
            patch.object(worker.jobs, "add_job", return_value={"kind": "tips"}) as enqueue:
        assert not worker.next_job(db, day)
        tips.record(db, issue, "pi")
        assert worker.next_job(db, day)["kind"] == "tips"
        enqueue.assert_called_once_with("Musiktipps " + day, 0, kind="tips", tip_day=day)
        artist = "Test"
        track = tracks.Track(artist, "First", 119, "Record", 1, 2)
        pick = dict(artist="Test - Topic", title="First", duration_secs=120,
                    video_id="aaa", source="youtube", is_playlist=False, quality_tier=1, relevance=1)
        assert tracks.matches(track, pick)
        assert not tracks.matches(track, dict(pick, artist="Other"))
        assert not tracks.matches(track, dict(pick, title="First Remix"))
        assert not tracks.matches(track, dict(pick, duration_secs=142))
        with patch.object(tracks.mg, "search", side_effect=[("", []), ("", []), ("good", [pick])]):
            assert tracks.candidate(track, genre="Techno") == ("good", pick)
        assert tracks.matches(track, dict(pick, artist="Records", title="Test - First [AB12]"))
        assert not tracks.matches(tracks.Track("Test", "First"),
                                  dict(pick, artist="Records", title="Test - First [AB12]"))
        response = Mock(status_code=200, text='data-tralbum="{&quot;artist&quot;:&quot;Test&quot;,'
                        '&quot;current&quot;:{&quot;title&quot;:&quot;Record&quot;},'
                        '&quot;trackinfo&quot;:[{&quot;title&quot;:&quot;Record&quot;,'
                        '&quot;duration&quot;:125}]}"')
        with patch.object(tracks.requests, "get", return_value=response) as get:
            assert tracks.resolve(dict(issue["tips"][0], kind="unknown"))[0].seconds == 125
            assert not tracks.resolve(dict(issue["tips"][0], kind="unknown",
                                            source="https://localhost/"))
            assert get.call_count == 1
        stage = root / "musicgrabber" / "Albums"
        stage.mkdir(parents=True)
        (stage / "test.flac").touch()
        lib = Mock()
        lib.items.return_value = []
        with patch.object(worker, "resolve", return_value=[track]), \
                patch.object(worker.mg, "search", return_value=("token", [pick])), \
                patch.object(worker.mg, "_api", return_value={"id": "mg1"}) as api, \
                patch.object(worker.paths, "incoming_path", return_value=root), \
                patch.object(worker.scan, "readable_file", return_value=True), \
                patch.object(worker.mg, "wait_for_job", return_value={"final_path": "/music/Albums/test.flac"}):
            result = worker.acquire(db, day, lib)
            assert "1 geladen" in result
            assert result == worker.acquire(db, day, lib)
            assert api.call_count == 1 and api.call_args.args[2]["album_name"] == "Record"
            lib.items.return_value = [SimpleNamespace(artist=artist, title="First",
                                       album="Record", path=stage / "test.flac")]
            assert worker.dispatch(db, lib, day, 1, track) == ("owned", None)
            lib.items.return_value = []
            api.side_effect = worker.mg.MGUnavailable("lost response")
            try:
                worker.dispatch(db, lib, day, 2, track)
            except worker.mg.MGUnavailable:
                pass
            assert worker.dispatch(db, lib, day, 2, track) == ("uncertain", None)
            assert api.call_count == 2
            db.execute("INSERT INTO tip_downloads VALUES(?,3,1,'First','queued','old',NULL)",
                       (day,))
            restart = dict(status="failed", error="Interrupted by a restart", title="First")
            api.side_effect = [dict(restart, final_path="/music/test.flac"), restart,
                               {"id": "retry"}, restart]
            assert worker.dispatch(db, lib, day, 3, track) == ("queued", "old")
            assert worker.dispatch(db, lib, day, 3, track) == ("queued", "retry")
            assert worker.dispatch(db, lib, day, 3, track) == ("unconfirmed", "retry")
            assert db.execute("SELECT failed_id FROM tip_interruptions").fetchall() == [("old",)]
            db.execute("INSERT INTO tip_downloads VALUES(?,4,1,'First','unconfirmed','low',NULL)",
                       (day,))
            low = dict(restart, source="youtube", error="Audio quality too low (96kbps)",
                       title="FIRST [AB123C]", artist=artist, selected_duration_secs=120)
            api.side_effect = [low, low, {"id": "better"}]
            assert worker.dispatch(db, lib, day, 4, track) == ("held", None)
            with patch.object(worker.mg, "search", return_value=("tok", [pick, dict(
                    pick, source="soundcloud", video_id="bbb")])):
                assert worker.dispatch(db, lib, day, 4, track) == ("queued", "better")
                assert api.call_args.args[2]["source"] == "soundcloud"

        with db:
            db.execute("INSERT INTO tip_days(day,summary) VALUES(?,?)", (day, result))
        assert worker.next_job(db, day)["kind"] == "tips"
        with db:
            db.execute("UPDATE tip_rechecks SET done=1 WHERE day=?", (day,))
        assert worker.next_job(db, day) is None
        bot = SimpleNamespace(send_message=AsyncMock(side_effect=TimeoutError))
        try:
            asyncio.run(worker.notify(bot, [1]))
        except TimeoutError:
            pass
        assert worker.next_job(db, day) is None
        bot.send_message = AsyncMock(return_value=SimpleNamespace(message_id=7))
        for recipients in ([], [-1], [1, 2], [1], [1]):
            asyncio.run(worker.notify(bot, recipients))
        assert bot.send_message.await_count == 1
        assert db.execute("SELECT message_id FROM tip_days").fetchone() == (7,)
        with db:
            db.execute("UPDATE tip_rechecks SET edit=1 WHERE day=?", (day,))
        bot.edit_message_text = AsyncMock()
        for _ in range(2):
            asyncio.run(worker.notify(bot, [1]))
        assert bot.send_message.await_count == bot.edit_message_text.await_count == 1
        assert bot.edit_message_text.call_args.kwargs["message_id"] == 7


def retry_timeout(root):
    path = root / "retry.db"
    enabled = root / "enabled"
    enabled.write_text(day)
    with closing(tips.open_db(path)) as db:
        for _ in range(2):
            tips.record(db, issue, "pi")
    job = dict(id="tiptest", tip_day=day)
    bot = SimpleNamespace(send_message=AsyncMock(return_value=SimpleNamespace(message_id=5)))
    lib = Mock()
    lib.items.return_value = []
    with patch.object(tips, "REMOTE", path), patch.object(worker, "ENABLED", enabled), \
            patch.object(worker.jobs, "load_jobs", return_value=[]), \
            patch.object(worker.jobs, "update_job") as update, \
            patch.object(worker.jobs, "add_job", return_value=job), \
            patch.object(worker, "check_staging"), \
            patch.object(worker.mg, "minimum_kbps", return_value=192), \
            patch.object(worker.paths, "ingest_lock", side_effect=lambda **k: nullcontext(True)), \
            patch.object(worker.engine, "library_snapshot", side_effect=lambda **k: nullcontext(lib)), \
            patch.object(worker, "resolve", side_effect=[worker.requests.Timeout(),
                         [tracks.Track("Test", "Song")]]), \
            patch.object(worker, "candidate", return_value=("token", {"video_id": "id"})), \
            patch.object(worker.mg, "download", return_value="confirmed") as download, \
            patch.object(worker, "settle", return_value="loaded"), closing(worker.connect()) as db:
        for attempt in range(2):
            assert worker.next_job(db, day) == job
            worker.execute(job)
            assert update.call_args.kwargs["status"] == "done"
            asyncio.run(worker.notify(bot, [1]))
            assert bot.send_message.await_count == attempt
        assert worker.next_job(db, day) is None
        worker.execute(job)
        assert download.call_count == 1


async def locked_commit(root):
    path = root / "copy.db"
    enabled = root / "enabled"
    enabled.write_text(day)
    queue = asyncio.Queue()
    app = SimpleNamespace(bot_data={"queue": queue}, bot=None)
    with closing(tips.open_db(root / "source.db")) as source, closing(tips.open_db(path)) as copy:
        for _ in range(2):
            tips.record(source, issue, "pi")
        source.backup(copy)

    loop = asyncio.get_running_loop()
    committing = asyncio.Event()
    connect = worker.connect
    waits = []

    def trace(sql):
        if sql == "COMMIT":
            loop.call_soon_threadsafe(committing.set)

    def observed():
        conn = connect()
        if not waits:
            conn.execute("PRAGMA busy_timeout=100")
        else:
            conn.set_trace_callback(trace)
        return conn

    async def delay(seconds):
        waits.append(seconds)
        if len(waits) == 1:
            assert queue.empty() and not worker.jobs.load_jobs()
        if len(waits) >= 3:
            raise asyncio.CancelledError

    with patch.object(tips, "REMOTE", path), patch.object(worker, "ENABLED", enabled), \
            patch.object(worker.jobs, "state_dir", return_value=str(root)), \
            closing(connect()) as reader, patch.object(worker, "connect", observed), \
            patch.object(worker, "asyncio", SimpleNamespace(to_thread=asyncio.to_thread, sleep=delay)):
        with reader:
            reader.execute("INSERT INTO tip_days(day,summary) VALUES(?, 'old')", (day,))
            reader.execute("INSERT INTO tip_downloads VALUES(?,0,1,'Song','queued','mg',NULL)", (day,))
        reader.execute("BEGIN")
        reader.execute("SELECT * FROM tip_days").fetchall()
        task = asyncio.create_task(worker.watch(app, lambda: []))
        try:
            await asyncio.wait_for(committing.wait(), 3)
            # The event loop handles another callback while the retry waits at COMMIT.
            await asyncio.sleep(0)
            assert waits == [5] and queue.empty() and not task.done()
            reader.rollback()
            await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), 3)
            assert waits == [5, 60, 60]
            assert queue.qsize() == 1
            job = queue.get_nowait()
            assert job["tip_day"] == day and worker.jobs.load_jobs() == [job]
        finally:
            reader.rollback()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


with tempfile.TemporaryDirectory() as folder:
    asyncio.run(locked_commit(Path(folder)))
    smoke(Path(folder))
    retry_timeout(Path(folder))
print("tip jobs ok")
