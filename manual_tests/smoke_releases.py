"""5.19: MusicBrainz coverage and retries using the real state and report files."""
import json
import sys
import tempfile
from contextlib import nullcontext, redirect_stdout
from datetime import datetime, timezone
from email.utils import formatdate
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import paths, engine, releases as R, state

LAST = datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp()
NOW = LAST + 10 * 86400
artists = [SimpleNamespace(artist=name, mb_artistid=f"00000000-0000-0000-0000-{i:012}")
           for i, name in enumerate(("Alpha", "Beta"), 1)]


def response(code, payload=None, retry=None):
    r = requests.Response()
    r.status_code = code
    r._content = json.dumps(payload).encode()
    if retry is not None:
        r.headers["Retry-After"] = str(retry)
    return r


def group(title, kind="Album"):
    return {"id": title, "title": title, "primary-type": kind,
            "first-release-date": "2026-01-03"}


def page(*groups, total=None, offset=0):
    return response(200, {"release-groups": groups, "release-group-offset": offset,
                          "release-group-count": len(groups) if total is None else total})


def run(*responses, since=None):
    out = StringIO()
    with patch.object(R.requests, "get", side_effect=responses) as get, \
            patch.object(R.time, "sleep") as sleep, redirect_stdout(out):
        code = R.cmd_releases(since=since)
    report = (root / "new-releases.md").read_text(encoding="utf-8")
    return code, report, get.call_args_list, [c.args[0] for c in sleep.call_args_list]


def reset_last_check():
    snapshot = state.load()
    snapshot["meta"][R.STATE_KEY] = LAST
    state.save(snapshot)


def last():
    return state.load()["meta"][R.STATE_KEY]


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    paths.state_dir = R.reports_dir = lambda: tmp
    engine.setup_beets = lambda: None
    engine.open_library = lambda: SimpleNamespace(items=lambda: artists)
    reset_last_check()
    with patch.object(R.time, "time", return_value=NOW):
        # The second artist keeps failing after the retry budget is spent.
        busy = response(429, retry=12)
        code, report, calls, waits = run(page(group("First")), busy, busy, busy)
        assert code != 0 and last() == LAST, (code, last())
        assert len(calls) == 4 and waits.count(12) == 2, (calls, waits)
        assert "First" in report and "Beta" in report and "429" in report
        assert "partial" in report.lower() and "1/2" in report

        # The missed EP predates the failed check and must still be included.
        code, report, calls, waits = run(page(group("First")), page(group("Missed", "EP")))
        assert code == 0 and last() == NOW and len(calls) == 2
        assert "2026-01-01" in report and "Missed" in report and "First" in report

        artists.pop()
        reset_last_check()
        for error in (response(403), requests.Timeout(), response(200, {}),
                      response(200, {"release-groups": None}), page(total=2)):
            assert run(error)[0] != 0 and last() == LAST
        assert run(response(400, "invalid type"), requests.Timeout())[0] != 0
        assert last() == LAST
        code, _, calls, waits = run(response(503, retry=3600))
        assert code and last() == LAST and len(calls) == 1 and sum(waits) < 60
        code, _, calls, waits = run(*[response(500)] * 3)
        assert code and last() == LAST and len(calls) == 3 and waits == [5, 10]

        # A failed second page also keeps the entire window open.
        first = page(group("First"), total=2)
        code, report, calls, _ = run(first, response(404))
        assert code and last() == LAST and "First" in report
        assert calls[-1].kwargs["params"]["offset"] == 1
        code, report, calls, waits = run(first, response(503, retry=formatdate(NOW + 15, usegmt=True)),
                                         page(group("Second"), total=2, offset=1))
        assert code == 0 and last() == NOW and 15 in waits
        assert "First" in report and "Second" in report
        assert [c.kwargs["params"]["offset"] for c in calls] == [0, 1, 1]

        reset_last_check()
        code, report, calls, _ = run(response(400, "invalid type"),
                                     page(group("Album"), group("Excluded", "Single")),
                                     since="2026-01-02")
        assert code == 0 and last() == LAST and "type" not in calls[-1].kwargs["params"]
        assert "Album" in report and "Excluded" not in report
        assert run(first, page(group("First"), total=2, offset=1))[0] != 0
        assert last() == LAST
        with patch.object(paths, "ingest_lock", return_value=nullcontext(False)):
            assert run(page())[0] != 0 and last() == LAST
        with patch.object(R, "open", side_effect=OSError("report unavailable"), create=True):
            try:
                run(page())
            except OSError as exc:
                assert "report unavailable" in str(exc)
            else:
                raise AssertionError("report failure went unnoticed")
        assert last() == LAST

        # A concurrent writer must not lose state during the network phase.
        def concurrent_update(*args, **kwargs):
            current = state.load()
            current["units"]["other"] = {"status": "review"}
            state.save(current)
            return page()

        with patch.object(R.requests, "get", side_effect=concurrent_update):
            assert R.cmd_releases() == 0
        assert state.load()["units"]["other"]["status"] == "review"
        assert last() == NOW

print("smoke_releases OK")
