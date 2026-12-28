"""Story 5.14: real process contention on a private, configured lock."""
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from musik import paths, state, cli


def stale_save():
    first = state.load()
    state.put_unit(first, {"path": "album", "status": "auto"})
    state.save(first)
    doctor, review = state.load(), state.load()
    state.get_unit(review, "album")["status"] = "review"
    state.save(review)
    doctor["meta"]["doctor_last_run"] = 1
    for stale in (doctor, dict(doctor)):
        try:
            state.save(stale)
        except state.StateConflict:
            pass
        else:
            raise AssertionError("stale state accepted")
    assert state.get_unit(state.load(), "album")["status"] == "review", "stale save lost review"


def configure(tmp):
    paths.CONFIG_FILE = str(tmp / "private.yaml")
    os.environ["MUSIK_CONFIG_FILE"] = paths.CONFIG_FILE
    directory = tmp / "custom state"
    if not Path(paths.CONFIG_FILE).exists():
        Path(paths.CONFIG_FILE).write_text(json.dumps({"musik": {"state_dir": str(directory)}}))
    assert Path(paths.state_dir()) == directory
    return directory


def resume(tmp):
    from musik import bot
    staging = tmp / "staging"
    job = {"id": "test", "text": "https://youtu.be/example", "staging_dir": str(staging)}
    fj = SimpleNamespace(query=job["text"], files=["track"], playlists=[],
                         ok=True, errors=[], added=1, outcomes=[])

    def inspect(folder):
        assert Path(folder) == staging
        (tmp / "ready").touch()
        deadline = time.monotonic() + 120
        while not (tmp / "continue").exists():
            assert time.monotonic() < deadline
            time.sleep(.05)
        return fj

    def record(*args, **kwargs):
        assert kwargs.get("status") != "error", kwargs

    def import_once(_job):
        st = state.load()
        assert not state.get_unit(st, "track")
        state.put_unit(st, {"path": "track", "status": "auto"})
        state.save(st)
        (tmp / "imported").touch(exist_ok=False)

    bot.jobs_mod.update_job = record
    bot.fetch.job_from_dir = inspect
    bot.fetch.run_fetch = lambda *a, **kw: [fj]
    bot.fetch._import_job = import_once
    bot.fetch.summarize_job = lambda job: "ok"
    bot.plex_mod.refresh_library = lambda: (False, "")
    bot.playlists_mod.upload = lambda _: []
    bot._is_free_text = lambda _: False
    bot._execute_fetch_resume(job, lambda _: None)


def timer(tmp):
    from musik import ingest, plex
    plex.plex_config = lambda: None

    def run(root=None):
        st = state.load()
        assert state.get_unit(st, "track"), "timer raced the resume"
        st["meta"]["timer"] = True
        state.save(st)
        return 0

    ingest.cmd_ingest = run
    return cli.main(["ingest"])


def compete(tmp):
    from musik import bot, doctor, fetch, plex
    sd = configure(tmp)
    stale_save()
    (tmp / "staging").mkdir()
    plex.plex_config = lambda: None

    # Run the real doctor cache load/save, isolating tools, library and Plex.
    fetch.tool_versions = lambda: {}
    lib = SimpleNamespace(items=lambda: [], albums=lambda: [], directory=str(tmp))
    doctor.integrity.open_checked = lambda: (lib, None)
    doctor.integrity.inspect_items = lambda *a: doctor.integrity.Findings()
    doctor.plex_section_findings = lambda *a: []
    doctor.plex_ignore_findings = lambda: []
    doctor.find_orphans = lambda *a: ([], [])
    doctor.reports_dir = lambda: str(tmp)
    with paths.ingest_lock() as held, ThreadPoolExecutor(1) as pool:
        assert held and bot._run_exclusive(lambda: None, patience=0)
        assert pool.submit(bot._ingest_busy, str(sd)).result(timeout=5)

    child = [sys.executable, str(Path(__file__).resolve()), str(tmp)]
    tick = child + ["timer"]
    if sys.platform.startswith("linux"):
        tick = ["sh", str(ROOT / "install.d/lib/musik-ingest-timer"), "--configured", *tick]
    proc = subprocess.Popen([*child, "resume"])
    try:
        deadline = time.monotonic() + 120
        while not (tmp / "ready").exists():
            assert proc.poll() is None and time.monotonic() < deadline
            time.sleep(.05)
        assert bot._ingest_busy(str(sd))
        assert not bot._run_exclusive(lambda: sys.exit("entered busy lock"), patience=.1)
        assert cli.main(["doctor", "--quick"]) == 75
        assert "doctor_last_run" not in state.load()["meta"]
        rc = subprocess.run(tick, timeout=90, capture_output=True)
        if sys.platform.startswith("linux"):
            assert rc.returncode == 0 and b"Lock belegt" in rc.stdout, rc
        else:
            assert rc.returncode == 75, rc
        assert "timer" not in state.load()["meta"]
    finally:
        (tmp / "continue").touch()
        proc.wait(timeout=60)
    assert proc.returncode == 0 and (tmp / "imported").exists()
    assert cli.main(["doctor", "--quick"]) == 0
    subprocess.run(tick, timeout=90, check=True)
    final = state.load()
    assert final["meta"]["timer"] and final["meta"]["doctor_last_run"]
    assert state.get_unit(final, "album")["status"] == "review"
    assert state.get_unit(final, "track")["status"] == "auto"
    print(sys.platform, "resume + doctor + timer OK")


if len(sys.argv) == 1:
    with tempfile.TemporaryDirectory() as tmp:
        compete(Path(tmp))
else:
    tmp = Path(sys.argv[1])
    configure(tmp)
    if sys.argv[2] == "resume":
        resume(tmp)
    else:
        sys.exit(timer(tmp))
