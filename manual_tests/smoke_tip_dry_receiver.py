"""Backfill, overlap, missed polls and replay against the isolated receiver."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import tempfile
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import tip_dry_receiver as receiver, tip_inbox as inbox, tips


def issue(day, entries):
    return dict(date=f"2020-12-{day}", run_id=str(uuid4()), tips=entries)


with tempfile.TemporaryDirectory() as work, patch.object(tips, "REMOTE", Path(work) / "tips.db"):
    entries = [dict(artist="Band", title=f"Titel {i}", kind=kind, genre="Rock",
                    source="https://example.org") for i, kind in
               enumerate(("album", "ep", "track", "unknown"))]
    for day in (23, 24, 26, 27, 28, 29):
        inbox.receive(issue(day, entries))
    inbox.receive(dict(issue(25, []), no_update=True))
    files = {path: path.read_bytes() for path in inbox.folder().iterdir()}
    with ThreadPoolExecutor(max_workers=2) as pool:
        runs = list(pool.map(lambda _: receiver.collect(), range(2)))
    assert sum(r["added"] for r in runs) == 24 and not any(r["failed"] for r in runs)
    assert receiver.collect() == dict(added=0, total=24, failed=[])
    assert all(path.read_bytes() == data for path, data in files.items())

    next_day = issue(30, entries[:1])
    inbox.receive(next_day)
    assert receiver.collect() == dict(added=1, total=25, failed=[])
    next_day["tips"] = [dict(entries[0], pick="Hörtipp"), entries[1], entries[1], {}]
    assert inbox.receive(next_day)["rejected"] == 1
    broken = inbox.folder() / "2020-12-22.json"
    broken.write_text("{", encoding="utf-8")
    result = receiver.collect()
    assert result["added"] == 1 and result["total"] == 26 and len(result["failed"]) == 1
    inbox.save(broken, issue(22, entries[2:3]))
    assert receiver.collect() == dict(added=1, total=27, failed=[])
    assert receiver.collect() == dict(added=0, total=27, failed=[])
    with closing(sqlite3.connect(Path(work) / "listening-dry-run.db")) as db:
        assert db.execute("""SELECT run_id, pick FROM receipts
                             WHERE day=? AND title=?""",
                          (next_day["date"], entries[0]["title"])).fetchall() == [
                              (next_day["run_id"], "Hörtipp")]
    assert not tips.REMOTE.exists()
print("simulated tip handoff OK")
