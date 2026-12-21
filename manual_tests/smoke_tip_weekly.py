"""15.7: Berlin week boundaries, durable claims, partial albums and silent weeks."""
import asyncio
from contextlib import closing, nullcontext
from datetime import datetime
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import paths, tip_jobs as worker, tip_weekly as weekly, tips
from musik.tip_tracks import Track

MON = "2026-01-05"
FIRST = "2025-12-29"
SUN = "2026-01-04"
START = "2025-12-01"
DUE = datetime.fromisoformat(MON + "T01:00")
empty = {"pages": 0, "jobs": []}


def issue(db, day, confirmed=True):
    tip = dict(artist="Artist", title="Record", kind="ep", genre="Rock",
               source="https://label.bandcamp.com/album/record")
    payload = dict(date=day, run_id=str(uuid4()), tips=[tip])
    tips.record(db, payload, "pi")
    if confirmed:
        tips.record(db, payload, "pi")
    with db:
        db.execute("INSERT INTO tip_days VALUES(?, 'original', 44)", (day,))


def store(db, day, number, title, state, mg_id=None):
    with db:
        db.execute("INSERT INTO tip_downloads VALUES(?,0,?,?,?,?,NULL)",
                   (day, number, title, state, mg_id))


def calendar(db):
    for day in ("2025-12-28", FIRST, SUN, MON):
        issue(db, day)
    issue(db, "2025-12-31", confirmed=False)
    assert weekly.schedule(db, START, datetime(2026, 1, 4, 23, 59)) is None
    assert weekly.schedule(db, START, datetime(2026, 1, 5, 0, 59)) is None
    assert weekly.schedule(db, START, datetime(2026, 1, 5, 2)) is None
    first = weekly.schedule(db, START, DUE)
    assert first["tip_day"] == FIRST and first["tip_week"] == MON
    assert db.execute("SELECT day FROM tip_week_days ORDER BY day").fetchall() == [(FIRST,), (SUN,)]
    assert weekly.schedule(db, START, DUE) is None
    assert weekly.schedule(db, START, datetime(2026, 1, 6, 11)) is None
    return first


def partial(db, first):
    tracks = [Track("Artist", title, 123, "Record", n, 6)
              for n, title in enumerate(("Loaded", "Owned", "Unknown", "Missing", "Busy", "Absent"), 1)]
    for day in (FIRST, SUN):
        weekly.tracklist(db, day, 0, {}, lambda _: tracks)
    store(db, FIRST, 1, "Loaded", "loaded", "ok")
    db.execute("UPDATE tip_week_days SET loaded_before=1 WHERE day=?", (FIRST,))
    store(db, FIRST, 3, "Unknown", "uncertain")
    other = dict(artist="Artist", title="Busy", status="running")

    def history(verb, url):
        assert verb == "GET" and url.startswith("/api/jobs?")
        return dict(jobs=[other], pages=1) if "q=Busy" in url else empty

    def settle(conn, mg_id, minimum):
        with conn:
            conn.execute("UPDATE tip_downloads SET status='loaded' WHERE mg_id=?", (mg_id,))
        return "loaded"

    def candidate(t, **kwargs):
        return ("token", {"video_id": "video"}) if t.title == "Missing" else ("", None)

    bot = SimpleNamespace(send_message=AsyncMock(), edit_message_text=AsyncMock())
    with patch.object(worker, "resolve", side_effect=AssertionError("cached list")), \
            patch.object(worker, "owned", side_effect=lambda lib, t, **kw: t.title == "Owned"), \
            patch.object(worker.mg, "_api", side_effect=history), \
            patch.object(worker, "candidate", side_effect=candidate) as search, \
            patch.object(worker.mg, "download", return_value="new") as download, \
            patch.object(worker, "settle", side_effect=settle):
        worker.execute(first)
        assert worker.jobs.get_job(first["id"])["status"] == "done"
        # Restart, repeated job, duplicate release on Sunday and repeated polling.
        worker.execute(first)
        with closing(worker.connect()) as fresh:
            second = weekly.schedule(fresh, START, datetime(2026, 1, 6, 12))
            assert second["tip_day"] == SUN
            worker.execute(second)
            assert weekly.schedule(fresh, START, DUE) is None
            assert fresh.execute("SELECT count(*) FROM tip_weeks").fetchone() == (1,)
            assert fresh.execute("SELECT sum(done) FROM tip_week_days").fetchone() == (2,)
            assert worker.next_job(fresh, START) is None
            for _ in range(2):
                asyncio.run(worker.notify(bot, [1]))
        assert [c.args[0].title for c in search.call_args_list] == ["Missing", "Absent"]
        assert download.call_count == 1
        assert bot.send_message.await_count == 0 and bot.edit_message_text.await_count == 1
        assert bot.edit_message_text.call_args.kwargs["message_id"] == 44
        assert "2 geladen" in bot.edit_message_text.call_args.kwargs["text"]


def silent(db):
    issue(db, FIRST)
    issue(db, SUN)
    store(db, SUN, 1, "Song", "loaded", "done")
    weekly.tracklist(db, SUN, 0, {}, lambda _: [Track("Artist", "Song")])
    bot = SimpleNamespace(send_message=AsyncMock(), edit_message_text=AsyncMock())
    with patch.object(worker, "resolve", side_effect=AssertionError), \
            patch.object(worker, "candidate", side_effect=AssertionError), \
            patch.object(worker.mg, "_api", side_effect=AssertionError):
        job = weekly.schedule(db, SUN, DUE)
        assert job["tip_day"] == SUN
        worker.execute(job)
        assert worker.jobs.get_job(job["id"])["status"] == "done"
        assert not weekly.schedule(db, START, DUE)
        asyncio.run(worker.notify(bot, [1]))
        assert not bot.send_message.called and not bot.edit_message_text.called


def reservations(db):
    issue(db, FIRST)
    lib = Mock()
    lib.items.return_value = []
    track = Track("Artist", "Lost")
    pick = dict(video_id="v", source="youtube")
    with patch.object(worker.mg, "_api", return_value=empty) as api, \
            patch.object(worker, "candidate", return_value=("token", pick)) as search, \
            patch.object(worker.mg, "download", side_effect=worker.mg.MGUnavailable) as post:
        def send(t):
            return worker.dispatch(db, lib, FIRST, 0, t, week=MON)
        try:
            send(track)
        except worker.mg.MGUnavailable:
            pass
        assert send(track) == ("uncertain", None)
        assert post.call_count == search.call_count == 1
        # A committed search claim survives a crash before the download reservation.
        claimed = Track("Artist", "Claimed", number=2)
        assert weekly.claim(db, MON, claimed, None)
        assert send(claimed) == ("held", None)
        assert search.call_count == 1
        # An order placed externally while searching stops the POST.
        busy = Track("Artist", "Parallel", number=3)
        api.side_effect = [empty, dict(jobs=[dict(artist="Artist", title="Parallel",
                                                 status="queued")], pages=1)]
        assert send(busy) == ("uncertain", None)
        assert post.call_count == 1
        store(db, FIRST, 4, "Low", "unconfirmed", "low")
        failed = dict(status="failed", title="Low", source="soundcloud",
                      error="Audio quality too low (160kbps)")
        api.side_effect = [dict(failed, final_path="/music/album/song"), failed, empty, empty]
        low = Track("Artist", "Low", number=4)
        assert send(low) == ("unconfirmed", "low")
        post.side_effect = None
        post.return_value = "better"
        assert send(low) == ("queued", "better")
        assert search.call_args.kwargs["exclude_source"] == "soundcloud"
        assert post.call_count == 2
        issue(db, SUN)
        store(db, SUN, 5, "Repeat", "unconfirmed", "unresolved")
        repeated = Track("Artist", "Repeat", number=5)
        api.side_effect = [dict(status="running"), dict(status="failed", final_path="/music/song")]
        assert send(repeated) == ("uncertain", None)
        assert send(repeated) == ("uncertain", None)
        assert post.call_count == 2


def no_issues(db):
    assert weekly.schedule(db, START, DUE) is None
    assert weekly.schedule(db, START, DUE) is None
    assert not worker.jobs.load_jobs()
    assert db.execute("SELECT count(*) FROM tip_weeks").fetchone() == (1,)
    assert db.execute("SELECT count(*) FROM tip_week_days").fetchone() == (0,)


with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    enabled = root / "enabled"
    enabled.write_text(START)
    for check in (partial, silent, reservations, no_issues):
        path = root / (check.__name__ + ".db")
        tips.open_db(path).close()
        with patch.object(tips, "REMOTE", path), patch.object(worker, "ENABLED", enabled), \
                patch.object(worker.jobs, "state_dir", return_value=str(root / check.__name__)), \
                patch.object(worker.paths, "ingest_lock", side_effect=lambda **k: nullcontext(True)), \
                patch.object(worker, "check_staging"), \
                patch.object(worker.mg, "minimum_kbps", return_value=192), \
                patch.object(worker.engine, "library_snapshot", side_effect=lambda **k: nullcontext(Mock())), \
                closing(worker.connect()) as db:
            if check is partial:
                partial(db, calendar(db))
            else:
                check(db)
print("tip weekly ok")
