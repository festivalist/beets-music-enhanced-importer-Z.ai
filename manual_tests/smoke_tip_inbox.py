"""Playlist-only feed, partial recovery, duplicate and outage handling."""
import datetime as dt
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import tip_inbox as inbox, tip_watch as watch, tips


with tempfile.TemporaryDirectory() as work, patch.object(tips, "REMOTE", Path(work) / "tips.db"):
    tip = dict(artist="Band", title="Single", genre="Rock", kind="track", source="https://example.org")
    issue = dict(date="2020-01-01", run_id=str(uuid4()), tips=[{}, tip, tip])
    assert inbox.receive(issue)["rejected"] == 1
    assert inbox.receive(issue)["count"] == 1
    issue["tips"] = [dict(tip, kind="ep", title="EP", pick="Song")]
    assert inbox.receive(issue)["count"] == 2
    assert not tips.REMOTE.exists()
    assert inbox.issues()[0]["tips"][1]["pick"] == "Song"
    now = dt.datetime(2026, 12, 29, 11)
    assert "2026-12-29 Übergabe fehlt" in watch.findings(now)
    assert "2026-12-29 Übergabe fehlt" not in watch.findings(now.replace(hour=10))
    with patch.object(watch, "notify") as send:
        watch.check(now, True)
        watch.check(now, True)
        send.assert_called_once()
        with patch.object(watch, "findings", return_value=[]):
            watch.check(now, True)
            assert send.call_count == 2
print("tip inbox OK")
