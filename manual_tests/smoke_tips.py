"""15.1: isolate both stores and replay issues, including lost acknowledgements."""

import base64
from contextlib import closing
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

SCRIPT = Path(__file__).resolve().parents[1] / "musik" / "tips.py"
spec = importlib.util.spec_from_file_location("tips", SCRIPT)
tips = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tips)

DAY = "2026-01-03"
ISSUE = {
    "date": DAY,
    "run_id": "be9452a1-0ef0-46a9-8c64-94da6caf05db",
    "tips": [
        dict(artist="Björk’s Test", title=f"Über {i} & '$(echo)'", kind=kind,
             genre="House / Rock", source=f"https://example.org/{i}?a=1&b=2")
        for i, kind in enumerate(("album", "track", "ep", "unknown"))
    ],
}


def rejects(error, function, *args):
    try:
        function(*args)
    except error:
        return
    raise AssertionError(f"expected {error.__name__}")


def smoke(root):
    with closing(tips.open_db(root / "local.db")) as db, closing(tips.open_db(root / "pi.db")) as pi:
        tips.missing(db, DAY, "scheduled")
        assert tips.status(db)["missing"] == [DAY]
        for bad in ([], [ISSUE["tips"][0]] * 2,
                    [*ISSUE["tips"], dict(ISSUE["tips"][1], artist=" BJÖRK’S   test ")],
                    [dict(ISSUE["tips"][0], source="file:///tmp/x")],
                    [dict(ISSUE["tips"][0], kind="other")]):
            rejects(ValueError, tips.record, db, dict(ISSUE, tips=bad), "manual")
        rejects(ValueError, tips.record, db, dict(ISSUE, unrelated="news"), "manual")
        assert not tips.status(db)["recent"]
        assert tips.record(db, ISSUE, "scheduled")["added"] == 4
        assert not tips.status(db)["missing"]
        changed = deepcopy(ISSUE)
        changed["tips"][0]["title"] = "Other"
        rejects(ValueError, tips.record, db, changed, "scheduled")
        reversed_issue = dict(ISSUE, tips=ISSUE["tips"][::-1])
        assert tips.record(db, reversed_issue, "scheduled")["added"] == 0
        assert tips.read_issue(db, DAY) == ISSUE

        def lost(issue):
            assert tips.record(pi, issue, "pi")["added"] == 4
            raise TimeoutError

        rejects(TimeoutError, tips.sync, db, lost)
        rejects(ValueError, tips.sync, db, lambda x: dict(tips.record(pi, x, "pi"), count=3))
        rejects(ValueError, tips.sync, db, lambda x: dict(tips.record(pi, x, "pi"), added=4))
        assert tips.status(db)["pending"] == [DAY]
        tips.sync(db, lambda x: tips.record(pi, x, "pi"))
        assert not tips.status(db)["pending"]
        assert tips.read_issue(pi, DAY) == ISSUE
        tips.sync(db, lost)

        # A listening hint can arrive later without replacing any tip.
        enriched = deepcopy(ISSUE)
        enriched["tips"][0]["pick"] = "Radio Mix"
        assert tips.record(db, enriched, "scheduled")["added"] == 0
        tips.sync(db, lambda x: tips.record(pi, x, "pi"))
        assert tips.read_issue(pi, DAY) == enriched
        assert tips.record(db, enriched, "scheduled")["added"] == 0
        assert not tips.status(db)["pending"]
        enriched["tips"][0]["pick"] = "Other"
        rejects(ValueError, tips.record, db, enriched, "manual")
        enriched["tips"][0]["pick"] = ""
        rejects(ValueError, tips.record, db, enriched, "manual")

    # Real CLI with a disposable sender, Pi home and separate Python processes.
    sender = root / "musik" / "tips.py"
    sender.parent.mkdir()
    shutil.copyfile(SCRIPT, sender)
    env = dict(os.environ, HOME=str(root), USERPROFILE=str(root))

    def run(*args, data=None):
        output = subprocess.check_output([sys.executable, "-I", str(sender), *args],
                                         env=env, input=data)
        return json.loads(output)

    payload = json.dumps(ISSUE, ensure_ascii=False).encode()
    for expected in (4, 0):
        collected = run("--scheduled", "collect", base64.b64encode(payload).decode())
        assert collected["added"] == expected
        assert run("receive", data=json.dumps(ISSUE).encode()) == collected
    assert run("status")["checks_utc"][0][2:] == ["scheduled", "ok", 0]
    assert run("receive-status")["received"] == [[DAY, 4]]


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        smoke(Path(folder))
    print("ok: dry run, replay and delivery recovery")
