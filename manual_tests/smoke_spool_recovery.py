"""9.13: restart, interrupted handoff and concurrent bot/timer processes."""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import jobs, paths, spool, state


def isolate(folder):
    paths.state_dir = jobs.state_dir = lambda: folder


def wait_for(path):
    end = time.monotonic() + 20
    while not path.exists():
        assert time.monotonic() < end, path
        time.sleep(0.02)


def child(folder, mode):
    isolate(folder)
    if mode == "before":
        assert spool.take()
        os._exit(31)
    if mode == "write":
        # Pause after reading A, before replacing the store with A+B.
        save = jobs._save

        def delayed_save(records):
            Path(folder, "writing").touch()
            wait_for(Path(folder, "commit"))
            save(records)

        jobs._save = delayed_save
        jobs.add_job("parallel", 0)
        return
    if mode == "during":
        spool.flip_retry = lambda paths: os._exit(32)
    if mode == "after":
        spool._finish = lambda *args: os._exit(33)
    if mode == "review":
        save = state.save

        def stop_after_write(st):
            save(st)
            os._exit(34)

        state.save = stop_after_write
    if mode == "hold":
        real = spool.flip_retry

        def delayed(targets):
            Path(folder, "entered").touch()
            wait_for(Path(folder, "release"))
            return real(targets)

        spool.flip_retry = delayed
    spool.drain_and_execute()


def child_cmd(folder, mode):
    return [sys.executable, __file__, folder, mode]


def enqueue():
    job = jobs.add_job("monitor", 0, kind="retry", unit_paths=[])
    assert spool.add("retry", job["id"], {"unit_paths": []})
    return job["id"]


def main(folder):
    from musik import bot
    isolate(folder)
    job = jobs.add_job("monitor", 0, kind="retry", unit_paths=[])
    jobs.update_job(job["id"], status="running")
    bot._spool_or_note("retry", job, {"unit_paths": []}, lambda msg: None)
    killed, queued = jobs.recover_interrupted()
    before = spool.take()
    after = spool.take()
    assert not killed and not queued and before == after and len(before) == 1, (
        killed, queued, before, after)
    jid = job["id"]
    with patch.object(bot, "_execute_retry") as direct:
        bot._execute_job(job, print)
        direct.assert_not_called()
    assert not spool.add("retry", jid, {"unit_paths": []})

    st = state.load()
    state.put_unit(st, {"path": "album", "status": "network"})
    state.save(st)
    assert subprocess.call(child_cmd(folder, "before"), timeout=30) == 31
    assert spool.take() == before
    assert subprocess.call(child_cmd(folder, "after"), timeout=30) == 33
    assert jobs.recover_interrupted() == ([], [])
    updated = state.get_unit(state.load(), "album")["updated"]
    with patch.object(spool, "flip_retry", side_effect=AssertionError("replayed")) as replay:
        assert spool.drain_and_execute() == 1
        replay.assert_not_called()
    assert state.get_unit(state.load(), "album")["updated"] == updated
    assert jobs.get_job(jid)["status"] == "done"
    assert not spool.add("retry", jid, {"unit_paths": []})

    unknown = enqueue()
    assert subprocess.call(child_cmd(folder, "during"), timeout=30) == 32
    assert spool.drain_and_execute() == 1
    assert jobs.get_job(unknown)["status"] == "error"
    assert "unklar" in jobs.get_job(unknown)["summary"]

    st = state.load()
    state.put_unit(st, {"path": "review", "status": "review"})
    state.save(st)
    review_id = jobs.add_job("ignore", 0, kind="review")["id"]
    assert spool.add("review", review_id, {
        "decisions": [{"decision": "ignore", "unit_path": "review"}]})
    assert subprocess.call(child_cmd(folder, "review"), timeout=30) == 34
    with patch("musik.review.apply_decisions_rows") as apply:
        assert spool.drain_and_execute() == 1
        apply.assert_not_called()
    assert jobs.get_job(review_id)["status"] == "done"
    assert state.get_unit(state.load(), "review")["status"] == "ignored"

    # A timer owns A while a second process drains, boots and adds B.
    a = enqueue()
    with subprocess.Popen(child_cmd(folder, "hold")) as worker:
        try:
            wait_for(Path(folder, "entered"))
            assert jobs.recover_interrupted() == ([], [])
            assert spool.drain_and_execute() == 0
            b = enqueue()
            assert not jobs.update_job(a, status="running")
        finally:
            Path(folder, "release").touch()
        assert worker.wait(timeout=30) == 0
    assert jobs.get_job(a)["status"] == "unverified"  # already pending
    assert [r["job_id"] for r in spool.take()] == [b]
    with subprocess.Popen(child_cmd(folder, "write")) as writer:
        try:
            wait_for(Path(folder, "writing"))
            with paths.file_lock(os.path.join(folder, "bot-jobs.json.lock")) as locked:
                assert not locked
        finally:
            Path(folder, "commit").touch()
        assert writer.wait(timeout=30) == 0
    assert spool.drain_and_execute() == 1
    _, queued = jobs.recover_interrupted()
    assert [j["text"] for j in queued] == ["parallel"]
    jobs.update_job(queued[0]["id"], status="done")

    # Old .draining and spool files overlap after a crash. A stale copy
    # of a finished job cannot supersede the result.
    legacy = jobs.add_job("legacy", 0, kind="retry")["id"]
    entry = dict(before[0], job_id=legacy)
    for suffix in ("", ".draining"):
        Path(folder, "action-spool.json" + suffix).write_text(
            json.dumps([entry, before[0], dict(entry, job_id="lost")]), encoding="utf-8")
    assert jobs.recover_interrupted() == ([], [])
    assert spool.take() == [entry]
    assert spool.drain_and_execute() == 1
    assert jobs.get_job(legacy)["status"] == "unverified"
    assert jobs.get_job("lost")["status"] == "error"
    assert spool.open_actions()["open"] == 0


if __name__ == "__main__":
    if len(sys.argv) > 1:
        child(*sys.argv[1:])
        sys.exit(0)
    with tempfile.TemporaryDirectory() as tmp:
        main(tmp)
