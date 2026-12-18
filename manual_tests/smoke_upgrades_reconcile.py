# -*- coding: utf-8 -*-
"""Smoke test for `upgrades.reconcile_stale` (Story 13.4).

Run:  python manual_tests/smoke_upgrades_reconcile.py
Pure logic against a temp state dir — no bot import (works without the
`telegram` package), no network.

Checks durable per-track receipts, cooperative pause, restart and legacy batches.
"""

import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

tmp = tempfile.mkdtemp()

from musik import paths   # noqa: E402

paths._bootstrapped = True
paths.state_dir = lambda: tmp   # noqa: E402

from musik.upgrades import load, reconcile_stale, cmd_batch, save   # noqa: E402
from musik import upgrades as U

failures = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        failures.append(name)


class Crash(BaseException):
    pass


class MG:
    def __init__(self):
        self.started = []

    def mg_config(self):
        return {}

    def available(self):
        return True

    def ensure_staging_layout(self):
        singles.mkdir(parents=True, exist_ok=True)

    def search(self, query, limit):
        title = query.split(" - ")[1]
        return "token", [dict(artist="Alpha", title=title, video_id=title, source="test")]

    def ranked_results(self, query, rows):
        return rows

    def download(self, pick, token):
        job = pick["video_id"]
        self.started.append(job)
        (singles / (job + ".wav")).write_bytes(b"test")
        return job

    def wait_for_job(self, job):
        return dict(id=job, status="completed", source="test", video_id=job,
                    file_path=f"/music/Singles/{job}.wav")


def run(progress=None):
    with patch.object(U, "_gate_file", return_value=("ready", "")):
        return cmd_batch("batch", progress=progress, mg_mod=mg, lib=object(),
                         lock_runner=lambda fn, patience: (fn(), True)[1],
                         apply_fn=lambda files: applied.extend(files))


def batch():
    return load()["batches"][0]


def reset():
    global singles, mg, applied
    root = Path(tempfile.mkdtemp(dir=tmp))
    singles = root / "_incoming" / "musicgrabber" / "Singles"
    U.state_dir = lambda: str(root)
    paths._config_data = lambda: {"musik": {"incoming_dir": str(root / "_incoming"),
                                           "trash_dir": str(root / "_trash")}}
    mg, applied = MG(), []
    items = [dict(batch="batch", id=i, artist="Alpha", title=name)
             for i, name in enumerate(("One", "Two"), 1)]
    save({"batches": [dict(id="batch", items=items, status="queued")]})


def interrupt(fn):
    try:
        fn()
    except Crash:
        return
    raise AssertionError("fault injection missed")


reset()
def fail_receipt(st):
    if st["batches"][0]["items"][0].get("delivery"):
        raise Crash()
    save(st)


with patch.object(U, "save", side_effect=fail_receipt):
    interrupt(run)
assert U.delivery_marker().exists(), "delivery released before durable receipt"
assert reconcile_stale() == ["batch"]
assert batch()["status"] == "parked" and run()[1]
assert mg.started == ["One"] and not applied

reset()
def between(*args):
    assert batch()["items"][0]["delivery"]["job_id"] == "One"
    raise Crash()


interrupt(lambda: run(between))
assert not U.delivery_marker().exists()
assert reconcile_stale() == ["batch"] and batch()["status"] == "paused"
assert not reconcile_stale()
assert run()[1] == 0 and mg.started == ["One", "Two"] and len(applied) == 2

reset()
def during_wait(job):
    assert U.request_pause("batch")
    assert batch()["status"] == "running"
    assert batch()["items"][0]["request"]["job_id"] == job
    return MG.wait_for_job(mg, job)


with patch.object(mg, "wait_for_job", side_effect=during_wait):
    assert run()[1] == 0
assert batch()["status"] == "paused" and mg.started == ["One"] and not applied
assert not U.request_pause("batch")
assert run()[1] == 0 and mg.started == ["One", "Two"] and len(applied) == 2

reset()
interrupt(lambda: run(between))
Path(batch()["items"][0]["staged_path"]).write_bytes(b"changed")
reconcile_stale()
assert run()[1] and batch()["status"] == "parked"
assert mg.started == ["One"] and not applied
assert not U.plan(dict(batches=[batch()], candidates=[{"id": 1}]))["batches"][1:]

reset()
with patch.object(U, "_release_marker", side_effect=Crash):
    interrupt(run)
assert batch()["items"][0]["delivery"]["job_id"] == "One"
assert U.delivery_marker().exists() and reconcile_stale() == ["batch"]
assert run()[1] == 0 and mg.started == ["One", "Two"]
assert not U.delivery_marker().exists()

for damaged in ("{", '{"batch":"other"}'):
    reset()
    with patch.object(U, "_release_marker", side_effect=Crash):
        interrupt(run)
    U.delivery_marker().write_text(damaged, encoding="utf-8")
    reconcile_stale()
    assert run()[1] and batch()["status"] == "parked"
    assert U.delivery_marker().read_text("utf-8") == damaged
    assert mg.started == ["One"] and not applied

reset()
def fail_job_id(st):
    if st["batches"][0]["items"][0].get("request", {}).get("job_id"):
        raise Crash()
    save(st)


with patch.object(U, "save", side_effect=fail_job_id):
    interrupt(run)
assert "job_id" not in batch()["items"][0]["request"]
reconcile_stale()
assert run()[1] and mg.started == ["One"] and U.delivery_marker().exists()

reset()
with patch.object(mg, "wait_for_job", side_effect=Crash):
    interrupt(run)
assert batch()["items"][0]["request"]["job_id"] == "One"
reconcile_stale()
assert batch()["status"] == "parked" and U.delivery_marker().exists()
assert run()[1] and mg.started == ["One"]

U.state_dir = lambda: tmp

save({"batches": [
    {"id": "bZ", "status": "running", "started_ts": 1.0},
    {"id": "bDone", "status": "done"},
    {"id": "bPartial", "status": "partial"},
    {"id": "bQueued", "status": "queued"},
    {"id": "bErr", "status": "error"},
    {"id": "bPend", "status": "ingest-pending"},
]})
healed = reconcile_stale()
check("zombie id returned", healed == ["bZ"])
st = load()
by_id = {b["id"]: b for b in st["batches"]}
check("legacy running -> parked", by_id["bZ"]["status"] == "parked")
check("legacy Singles held", U.delivery_marker().exists())
check("heal timestamp recorded", by_id["bZ"].get("zombie_healed_ts", 0) > 0)
for bid in ("bDone", "bPartial", "bQueued", "bErr", "bPend"):
    check(f"{bid} untouched", by_id[bid]["status"] != "ingest-pending"
          or bid == "bPend")

lines, code = cmd_batch("bZ", lock_runner=lambda body, patience: False)
check("legacy batch blocked", code == 1 and "geparkt" in str(lines))

# empty / missing state: no-op
save({})
check("empty state no-op", reconcile_stale() == [])
os.unlink(os.path.join(tmp, "upgrades.json"))
check("missing state no-op", reconcile_stale() == [])

print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'ALL PASS'}")
sys.exit(1 if failures else 0)
