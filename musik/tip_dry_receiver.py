"""Replay accepted JSON tips into a local simulation of the 15.2 handoff."""
import argparse
from contextlib import closing
import json
import sqlite3
import sys

from . import tip_inbox, tips


def collect():
    inbox = tip_inbox.folder()
    inbox.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    added = 0
    failed = []
    with closing(sqlite3.connect(inbox.parent / "listening-dry-run.db", timeout=30)) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS receipts (
            day TEXT NOT NULL, run_id TEXT NOT NULL, artist_key TEXT NOT NULL,
            title_key TEXT NOT NULL, artist TEXT NOT NULL, title TEXT NOT NULL,
            kind TEXT NOT NULL, genre TEXT NOT NULL, source TEXT NOT NULL, pick TEXT,
            received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(day, artist_key, title_key)
        )""")
        for path in sorted(inbox.glob("????-??-??.json")):
            try:
                issue = json.loads(path.read_bytes())
                if issue["date"] != path.stem or not isinstance(issue["tips"], list):
                    raise ValueError("invalid daily issue")
                with db:
                    count = 0
                    for tip in issue["tips"]:
                        tips.validate(dict(date=path.stem, run_id=issue["run_id"], tips=[tip]))
                        identity = (path.stem, tips.key(tip["artist"]), tips.key(tip["title"]))
                        count += db.execute("""
                            INSERT INTO receipts(day, artist_key, title_key, run_id, artist,
                                                 title, kind, genre, source, pick)
                            VALUES (?,?,?,?,?,?,?,?,?,?)
                            ON CONFLICT(day, artist_key, title_key) DO NOTHING
                        """, (*identity, issue["run_id"], *(tip[k] for k in tips.FIELDS),
                              tip.get("pick"))).rowcount
                        if tip.get("pick"):
                            db.execute("""UPDATE receipts SET pick=?
                                WHERE day=? AND artist_key=? AND title_key=?
                                  AND run_id=? AND pick IS NULL""",
                                (tip["pick"], *identity, issue["run_id"]))
                added += count
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                failed.append(f"{path.name}: {type(exc).__name__}")
        total, = db.execute("SELECT COUNT(*) FROM receipts").fetchone()
    return dict(added=added, total=total, failed=failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quiet", action="store_true", help="print only failures")
    args = parser.parse_args()
    result = collect()
    if result["failed"] or not args.quiet:
        print(json.dumps(result))
    sys.exit(bool(result["failed"]))
