# -*- coding: utf-8 -*-
"""Smoke test for the bot code-state guard (Story 5.9).

Run:  python manual_tests/smoke_bot_code_guard.py
Ein Pull während laufender Queue darf nie auf halb alten Imports treffen
(Batch b012 starb an `ImportError: cannot import name
'ensure_plexignore'`). Der Worker prüft vor jedem Job den Datei-
Fingerprint gegen den Stand bei Prozessstart; bei Abweichung wird der
Job NICHT ausgeführt (bleibt 'queued' in der Persistenz, ein Chat-Notice
geht raus) und der Prozess startet geordnet neu (Exit 75 → systemd
`Restart=on-failure`) — `jobs.recover_interrupted()` nimmt den Job im
frischen Prozess wieder an.

Geprüft: Fingerprint-Erkennung (mtime + neue Datei) gegen ein
isoliertes Fake-Package (echte Repo-Dateien werden nicht angefasst),
Gate blockt Job bei geändertem Code (Store bleibt 'queued', Restart-
Hook feuert, Chat-Notice geht raus), Gate lässt unveränderten Code
durch, und der Story-Fall „Pull zwischen zwei Jobs" — Job 2 wird nicht
mehr im Mischbestand gestartet.
"""

import asyncio
import json
import os
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from musik import jobs as J  # noqa: E402
import musik.bot as B  # noqa: E402


class _Restarted(Exception):
    """Sentinel statt os._exit im Smoke."""


def seed(base: str, jobs: list) -> None:
    sd = os.path.join(base, "state")
    os.makedirs(sd, exist_ok=True)
    with open(os.path.join(sd, "bot-jobs.json"), "w", encoding="utf-8") as fh:
        json.dump(jobs, fh, ensure_ascii=False)


def job(jid: str, status: str, text: str = "https://open.spotify.com/track/1",
        chat_id: int = 7) -> dict:
    return {"id": jid, "text": text, "chat_id": chat_id, "status": status,
            "created": 1000.0, "started": None, "finished": None,
            "summary": ""}


def make_fake_project() -> str:
    """Isoliertes PROJECT_DIR mit einer Mini-„musik“-Package."""
    base = tempfile.mkdtemp(prefix="smoke-codeguard-")
    pkg = os.path.join(base, "musik")
    os.makedirs(pkg)
    for name in ("a.py", "b.py"):
        with open(os.path.join(pkg, name), "w", encoding="utf-8") as fh:
            fh.write("# fake\n")
    return base


def touch(base: str, name: str = "a.py") -> None:
    path = os.path.join(base, "musik", name)
    st = os.stat(path)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))


class Sentinels:
    def __init__(self):
        self.run_job_calls: list[str] = []
        self.restart_calls = 0
        self.notices: list[tuple] = []

    def install(self) -> None:
        calls = self.run_job_calls

        def fake_run_job(job, app, loop):
            calls.append(job["id"])
            J.update_job(job["id"], status="done")

        def fake_restart():
            self.restart_calls += 1
            raise _Restarted()

        B._run_job = fake_run_job  # type: ignore
        B._self_restart_now = fake_restart  # type: ignore

    async def fake_send(self, **kwargs):
        self.notices.append((kwargs.get("chat_id"), kwargs.get("text")))


async def _drive_worker(app, queue) -> asyncio.Task:
    worker = asyncio.create_task(B._worker(app))
    return worker


def case1_fingerprint():
    base = make_fake_project()
    real_project = B.PROJECT_DIR
    B.PROJECT_DIR = base  # type: ignore
    try:
        snap = B.code_state()
        assert set(snap) == {"musik/a.py", "musik/b.py"}, snap
        assert not B.code_changed_since(snap)
        touch(base)
        assert B.code_changed_since(snap), "mtime change not detected"
        with open(os.path.join(base, "musik", "c.py"), "w") as fh:
            fh.write("# new\n")
        assert B.code_changed_since(snap), "new file not detected"
        os.remove(os.path.join(base, "musik", "c.py"))
        assert B.code_changed_since(snap), "removed file not detected"
        # das echte Repo sieht seine musik-Package
        B.PROJECT_DIR = real_project  # type: ignore
        real = B.code_state()
        assert "musik/bot.py" in real, sorted(real)[:5]
    finally:
        B.PROJECT_DIR = real_project  # type: ignore
    print("1) Fingerprint: mtime/Datei-Änderungen erkannt, Repo sieht "
          "musik-Package OK")


async def case2_gate_blocks():
    base = tempfile.mkdtemp(prefix="smoke-codeguard-")
    seed(base, [job("g1", "queued")])
    J.state_dir = lambda: os.path.join(base, "state")  # type: ignore
    s = Sentinels()
    s.install()
    fake_base = make_fake_project()
    real_project = B.PROJECT_DIR
    B.PROJECT_DIR = fake_base  # type: ignore
    B._CODE_STATE_AT_START = {"musik/a.py": (111, 3)}  # ≠ Platte
    try:
        q: asyncio.Queue = asyncio.Queue()
        app = types.SimpleNamespace(
            bot_data={"queue": q},
            bot=types.SimpleNamespace(send_message=s.fake_send))
        q.put_nowait(J.load_jobs()[0])
        worker = asyncio.create_task(B._worker(app))
        try:
            await asyncio.wait_for(asyncio.shield(worker), 10)
        except _Restarted:
            pass
        stored = {j["id"]: j for j in J.load_jobs()}
        assert s.restart_calls == 1, s.restart_calls
        assert s.run_job_calls == [], "Job lief im Mischbestand!"
        assert stored["g1"]["status"] == "queued", stored["g1"]
        assert s.notices and s.notices[0][0] == 7, s.notices
        assert "neu" in s.notices[0][1], s.notices
        worker.cancel()
    finally:
        B.PROJECT_DIR = real_project  # type: ignore
        B._CODE_STATE_AT_START = None
    print("2) Gate bei geändertem Code: Job bleibt queued, Restart + "
          "Notice OK")


async def case3_gate_passes():
    base = tempfile.mkdtemp(prefix="smoke-codeguard-")
    seed(base, [job("p1", "queued"), job("p2", "queued", chat_id=0)])
    J.state_dir = lambda: os.path.join(base, "state")  # type: ignore
    s = Sentinels()
    s.install()
    fake_base = make_fake_project()
    real_project = B.PROJECT_DIR
    B.PROJECT_DIR = fake_base  # type: ignore
    B._CODE_STATE_AT_START = B.code_state()  # frisch — kein Pull
    try:
        q: asyncio.Queue = asyncio.Queue()
        app = types.SimpleNamespace(
            bot_data={"queue": q},
            bot=types.SimpleNamespace(send_message=s.fake_send))
        for j in J.load_jobs():
            q.put_nowait(j)
        worker = asyncio.create_task(B._worker(app))
        await q.join()
        worker.cancel()
        stored = {j["id"]: j for j in J.load_jobs()}
        assert sorted(s.run_job_calls) == ["p1", "p2"], s.run_job_calls
        assert s.restart_calls == 0, "unberechtigter Restart"
        assert all(stored[i]["status"] == "done" for i in ("p1", "p2"))
    finally:
        B.PROJECT_DIR = real_project  # type: ignore
        B._CODE_STATE_AT_START = None
    print("3) Gate bei unverändertem Code: beide Jobs laufen, kein "
          "Restart OK")


async def case4_pull_between_jobs():
    base = tempfile.mkdtemp(prefix="smoke-codeguard-")
    seed(base, [job("j1", "queued"), job("j2", "queued")])
    J.state_dir = lambda: os.path.join(base, "state")  # type: ignore
    s = Sentinels()
    s.install()
    fake_base = make_fake_project()
    real_project = B.PROJECT_DIR
    B.PROJECT_DIR = fake_base  # type: ignore
    B._CODE_STATE_AT_START = B.code_state()

    calls = s.run_job_calls
    orig_fake_run = B._run_job

    def pulling_run_job(job, app, loop):
        orig_fake_run(job, app, loop)
        if job["id"] == "j1":
            touch(fake_base)  # der „git pull“ fällt zwischen die Jobs

    B._run_job = pulling_run_job  # type: ignore
    try:
        q: asyncio.Queue = asyncio.Queue()
        app = types.SimpleNamespace(
            bot_data={"queue": q},
            bot=types.SimpleNamespace(send_message=s.fake_send))
        for j in J.load_jobs():
            q.put_nowait(j)
        worker = asyncio.create_task(B._worker(app))
        try:
            await asyncio.wait_for(asyncio.shield(worker), 10)
        except _Restarted:
            pass
        stored = {j["id"]: j for j in J.load_jobs()}
        assert calls == ["j1"], f"Job-Reihenfolge falsch: {calls}"
        assert s.restart_calls == 1, s.restart_calls
        assert stored["j2"]["status"] == "queued", "Job 2 hätte laufen dürfen"
        assert stored["j1"]["status"] == "done", stored["j1"]
        worker.cancel()
    finally:
        B.PROJECT_DIR = real_project  # type: ignore
        B._CODE_STATE_AT_START = None
    print("4) Pull zwischen zwei Jobs: Job 2 läuft nicht im Mischbestand, "
          "bleibt queued OK")


if __name__ == "__main__":
    case1_fingerprint()
    asyncio.run(case2_gate_blocks())
    asyncio.run(case3_gate_passes())
    asyncio.run(case4_pull_between_jobs())
    print("smoke_bot_code_guard: alle Assertionen grün")
