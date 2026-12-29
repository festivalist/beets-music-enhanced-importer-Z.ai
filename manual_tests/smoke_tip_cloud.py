"""Private feed, missing dates, replay and invalid source boundaries."""
import datetime as dt
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import tip_cloud as cloud, tip_inbox, tips

day = dt.date(2020, 1, 23)
config = dict(repo="example/private-feed", token="dummy", start="2020-01-21")
issue = dict(date=day.isoformat(), run_id=str(uuid4()), tips=[
    dict(artist="Band", title="Song " + str(i), kind="track", genre="Rock",
         source="https://example.org/song") for i in range(4)])
calls = []


def fetch(url, token, raw=False):
    calls.append(url)
    assert url.startswith("https://api.github.com/repos/example/private-feed")
    if not raw:
        return {"private": True}
    return issue if day.isoformat() in url else None


with tempfile.TemporaryDirectory() as work, patch.object(tips, "REMOTE", Path(work) / "tips.db"):
    cloud.pull(config, day, fetch)
    assert len(calls) == 4 and len(tip_inbox.issues()[0]["tips"]) == 4
    calls.clear()
    cloud.pull(config, day, fetch)
    assert len(calls) == 3 and not tips.REMOTE.exists()
    for fake in (lambda *a, **k: {"private": False},
                 lambda *a, **k: issue if k else {"private": True}):
        try:
            cloud.pull(config, day, fake)
        except ValueError:
            continue
        raise AssertionError("public repo or wrong day accepted")
    assert len(tip_inbox.issues()) == 1
print("tip cloud OK")
