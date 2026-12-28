# -*- coding: utf-8 -*-
"""Smoke test for boot-time job recovery (Story 11.6).

Run:  python manual_tests/smoke_job_watchdog.py
The bot queue is in-memory only, so after a restart every 'running'
record is a zombie (its thread is gone) and 'queued' records would be
silently lost. Checks: zombies become error with an honest summary,
queued jobs survive in file order for re-enqueue, done jobs are
untouched, and the restart notice lists the killed job texts (with the
"+N weitere" overflow).
"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from musik import jobs as J  # noqa: E402


def seed(base: str, jobs: list) -> str:
    sd = os.path.join(base, "state")
    os.makedirs(sd, exist_ok=True)
    with open(os.path.join(sd, "bot-jobs.json"), "w", encoding="utf-8") as fh:
        json.dump(jobs, fh, ensure_ascii=False)
    return sd


def job(jid: str, status: str, text: str = "q", chat_id: int = 1) -> dict:
    return {"id": jid, "text": text, "chat_id": chat_id, "status": status,
            "created": 1000.0, "started": None, "finished": None,
            "summary": ""}


def case1_mixed_store():
    base = tempfile.mkdtemp(prefix="smoke-jw-")
    seed(base, [
        job("done1", "done", "old link"),
        job("run1", "running", "https://music.youtube.com/playlist?list=X"),
        job("q1", "queued", "https://open.spotify.com/track/1"),
        job("run2", "running", "free text search"),
        job("q2", "queued", "https://music.youtube.com/watch?v=y"),
    ])
    J.state_dir = lambda: os.path.join(base, "state")  # type: ignore
    killed, requeued = J.recover_interrupted()
    assert [j["id"] for j in killed] == ["run1", "run2"], killed
    assert [j["id"] for j in requeued] == ["q1", "q2"], requeued
    stored = {j["id"]: j for j in J.load_jobs()}
    for jid in ("run1", "run2"):
        assert stored[jid]["status"] == "error", stored[jid]
        assert "Neustart" in stored[jid]["summary"], stored[jid]
        assert stored[jid]["finished"], stored[jid]
    assert stored["q1"]["status"] == "queued"
    assert stored["done1"]["status"] == "done"
    assert stored["done1"]["summary"] == ""
    print("1) mixed store: running->error, queued kept in order, done untouched OK")


def case2_empty_store():
    base = tempfile.mkdtemp(prefix="smoke-jw-")
    seed(base, [])
    J.state_dir = lambda: os.path.join(base, "state")  # type: ignore
    killed, requeued = J.recover_interrupted()
    assert killed == [] and requeued == []
    print("2) empty store: no-op OK")


def case3_notice_formatting():
    import musik.bot as B

    msgs = [f"link {i}" for i in range(7)]
    notice = B._restart_notice(msgs)
    assert "7 Job(s)" in notice
    assert "• link 0" in notice and "• link 4" in notice
    assert "link 5" not in notice, "only first 5 listed"
    assert "+2 weitere" in notice
    single = B._restart_notice(["only one"])
    assert "1 Job(s)" in single and "weitere" not in single
    print("3) restart notice: list + overflow + single OK")


def case4_retention():
    with tempfile.TemporaryDirectory() as base:
        sd = seed(base, [job("first", "running")] +
                  [job(str(i), "queued") for i in range(100)])
        J.state_dir = lambda: sd
        old = J.load_jobs()
        J.update_job("first", summary="new")
        try:
            J._save(old)
        except J.JobStoreError:
            pass
        else:
            raise AssertionError("old snapshot accepted")
        assert J.get_job("first")["summary"] == "new", "stale snapshot restored"
        assert len(J.load_jobs()) == 101
        # A late result must enter the history by completion, not submission.
        with J._store() as records:
            for i in range(102):
                records.append(dict(job(f"old{i}", "done"), finished=i + 1))
            J._save(records)
        assert len(J.load_jobs()) == 201 and J.get_job("old1") is None
        assert J.get_job("first")["status"] == "running"
        J.update_job("first", status="done", finished=200)
        assert J.queue_stats()["recent"][0]["id"] == "first"
        assert J.get_job("old2") is None and len(J.load_jobs()) == 200
        # Even a replacement by a writer ignoring our lock must be detected.
        with J._store() as records:
            seed(base, [job("replacement", "queued")])
            try:
                J._save(records)
            except J.JobStoreError:
                pass
            else:
                raise AssertionError("external replacement overwritten")
        assert J.get_job("replacement")


def case5_damaged():
    with tempfile.TemporaryDirectory() as base:
        J.state_dir = lambda: base
        path = Path(base, "bot-jobs.json")
        for data in (b'[{"id":', b'{}', b'[{}]', b'\xff',
                     json.dumps([job("a", "queued")] * 2).encode()):
            path.write_bytes(data)
            for operation in (J.load_jobs, J.recover_interrupted, lambda: J.add_job("x", 0)):
                try:
                    operation()
                except J.JobStoreError:
                    pass
                else:
                    raise AssertionError("broken queue treated as empty")
                assert path.read_bytes() == data


def writer(folder, field):
    J.state_dir = lambda: folder
    Path(folder, field).touch()
    deadline = time.monotonic() + 10
    while not Path(folder, "go").exists():
        assert time.monotonic() < deadline
        time.sleep(0.01)
    for i in range(12):
        assert J.update_job("shared", **{field: i})
        J.add_job(f"{field}-{i}", 0)


def case6_concurrent():
    with tempfile.TemporaryDirectory() as base:
        folder = seed(base, [job("shared", "running")])
        J.state_dir = lambda: folder
        workers = [subprocess.Popen([sys.executable, __file__, folder, name])
                   for name in ("bot", "timer")]
        try:
            deadline = time.monotonic() + 10
            while not all(Path(folder, name).exists() for name in ("bot", "timer")):
                assert time.monotonic() < deadline
                time.sleep(0.01)
        finally:
            Path(folder, "go").touch()
            exits = [p.wait(timeout=30) for p in workers]
        assert exits == [0, 0], exits
        assert len(J.load_jobs()) == 25
        shared = J.get_job("shared")
        assert shared["bot"] == shared["timer"] == 11, shared


if __name__ == "__main__":
    if len(sys.argv) > 1:
        writer(*sys.argv[1:])
        sys.exit(0)
    case1_mixed_store()
    case2_empty_store()
    case3_notice_formatting()
    case4_retention()
    case5_damaged()
    case6_concurrent()
    if shutil.which("node"):
        subprocess.run(["node", str(Path(__file__).with_name("monitor_jobs.cjs"))], check=True)
    print("smoke_job_watchdog: alle Assertionen grün")
