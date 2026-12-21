"""Story 15.1. Standalone dry run, deliberately outside the beets bootstrap."""

import argparse
import base64
import datetime as dt
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import unicodedata
from contextlib import closing
from urllib.parse import urlsplit
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "state" / "musiktipps.db"
REMOTE = Path.home() / ".local" / "state" / "musik" / "musiktipps.db"
FIELDS = ("artist", "title", "kind", "genre", "source")


def issue_date(value):
    day = dt.date.fromisoformat(value)
    if value != day.isoformat() or day > dt.date.today():
        raise ValueError("invalid or future issue date")
    return value


def key(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def validate(issue):
    if not isinstance(issue, dict) or set(issue) != {"date", "run_id", "tips"}:
        raise ValueError("expected date, run_id and tips only")
    issue_date(issue["date"])
    if str(UUID(issue["run_id"])) != issue["run_id"]:
        raise ValueError("invalid source run ID")
    tips = issue["tips"]
    if not isinstance(tips, list) or not 1 <= len(tips) <= 100:
        raise ValueError("empty or oversized issue")
    identities = set()
    for tip in tips:
        if not isinstance(tip, dict) or set(tip) - {"pick"} != set(FIELDS):
            raise ValueError("incomplete music tip")
        for field in tip:
            value = tip[field]
            if (not isinstance(value, str) or not value.strip() or len(value) > 2048
                    or not value.isprintable()):
                raise ValueError(f"invalid {field}")
            tip[field] = value.strip()
        if tip["kind"] not in ("track", "album", "ep", "unknown"):
            raise ValueError("invalid release type")
        url = urlsplit(tip["source"])
        if (url.scheme not in ("https", "http") or not url.hostname
                or url.username is not None or " " in tip["source"]):
            raise ValueError("expected public source link")
        identity = key(tip["artist"]), key(tip["title"])
        if identity in identities:
            raise ValueError("duplicate tip within issue")
        identities.add(identity)


def open_db(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=15)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS issues (
            day TEXT PRIMARY KEY, run_id TEXT UNIQUE NOT NULL, delivered_at TEXT
        );
        CREATE TABLE IF NOT EXISTS tips (
            day TEXT, artist_key TEXT, title_key TEXT, artist TEXT, title TEXT,
            kind TEXT, genre TEXT, source TEXT,
            PRIMARY KEY(day, artist_key, title_key)
        );
        CREATE TABLE IF NOT EXISTS tip_picks (
            day TEXT, artist_key TEXT, title_key TEXT, pick TEXT NOT NULL,
            PRIMARY KEY(day, artist_key, title_key)
        );
        CREATE TABLE IF NOT EXISTS checks (
            checked_at TEXT DEFAULT CURRENT_TIMESTAMP, day TEXT, origin TEXT,
            result TEXT, added INTEGER
        );
    """)
    return db


def read_issue(db, day):
    run_id, = db.execute("SELECT run_id FROM issues WHERE day=?", (day,)).fetchone()
    rows = db.execute("SELECT artist,title,kind,genre,source FROM tips WHERE day=? ORDER BY rowid",
                      (day,))
    entries = [dict(zip(FIELDS, r)) for r in rows]
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='tip_picks'").fetchone():
        picks = {(a, t): p for a, t, p in db.execute(
            "SELECT artist_key,title_key,pick FROM tip_picks WHERE day=?", (day,))}
        for tip in entries:
            pick = picks.get((key(tip["artist"]), key(tip["title"])))
            if pick:
                tip["pick"] = pick
    return {"date": day, "run_id": run_id, "tips": entries}


def record(db, issue, origin):
    validate(issue)
    day = issue["date"]
    with db:
        inserted = db.execute("INSERT INTO issues(day,run_id) VALUES(?,?) "
                              "ON CONFLICT(day) DO NOTHING", (day, issue["run_id"])).rowcount
        if inserted:
            for tip in issue["tips"]:
                db.execute("INSERT INTO tips VALUES(?,?,?,?,?,?,?,?)", (
                    day, key(tip["artist"]), key(tip["title"]), *(tip[f] for f in FIELDS)))
        else:
            old = read_issue(db, day)
            # Never silently merge a different extraction into an accepted issue.
            def contents(tips):
                return {tuple(t[f] for f in FIELDS) for t in tips}

            if old["run_id"] != issue["run_id"] or contents(old["tips"]) != contents(issue["tips"]):
                raise ValueError("conflicting issue, check original before retrying")
        # A later replay may supply the overview's listening recommendation.
        # Never change an existing pick or reopen the acquisition job.
        for tip in issue["tips"]:
            if "pick" not in tip:
                continue
            pk = day, key(tip["artist"]), key(tip["title"])
            if db.execute("INSERT OR IGNORE INTO tip_picks VALUES(?,?,?,?)",
                          (*pk, tip["pick"])).rowcount:
                if origin != "pi":
                    db.execute("UPDATE issues SET delivered_at=NULL WHERE day=?", (day,))
            else:
                old_pick, = db.execute("SELECT pick FROM tip_picks WHERE day=? "
                                       "AND artist_key=? AND title_key=?", pk).fetchone()
                if key(old_pick) != key(tip["pick"]):
                    raise ValueError("conflicting listening pick")
        added = inserted * len(issue["tips"])
        db.execute("INSERT INTO checks(day,origin,result,added) VALUES(?,?,'ok',?)",
                   (day, origin, added))
    return {"date": day, "run_id": issue["run_id"], "count": len(issue["tips"]), "added": added}


def missing(db, day, origin):
    with db:
        db.execute("INSERT INTO checks(day,origin,result,added) VALUES(?,?,'missing',0)",
                   (issue_date(day), origin))


def status(db):
    issues = db.execute("""
        SELECT day, count(*), delivered_at FROM issues JOIN tips USING(day)
        GROUP BY day ORDER BY day DESC LIMIT 7
    """).fetchall()
    gaps = db.execute("SELECT DISTINCT day FROM checks WHERE result='missing' "
                      "EXCEPT SELECT day FROM issues").fetchall()
    pending = db.execute("SELECT day FROM issues WHERE delivered_at IS NULL ORDER BY day").fetchall()
    checks = db.execute("SELECT * FROM checks ORDER BY rowid DESC LIMIT 6").fetchall()
    return dict(recent=issues, missing=[d for d, in gaps],
                pending=[d for d, in pending], checks_utc=checks)


def send(issue):
    script = ROOT / "musik-tips.ps1"
    # Windows PowerShell must load its own modules even when started from pwsh 7.
    env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
         "-File", str(script), "-Send"],
        input=json.dumps(issue, ensure_ascii=True), capture_output=True, text=True, timeout=60,
        env=env)
    if result.returncode:
        raise RuntimeError("Pi not confirmed. Check musik-tips.ps1 -Setup and connectivity")
    return json.loads(result.stdout)


def sync(db, deliver=send):
    for day in status(db)["pending"]:
        issue = read_issue(db, day)
        # Replay intentionally. Also covers a lost reply after a successful insert.
        for replay in (False, True):
            receipt = deliver(issue)
            if (receipt["date"], receipt["run_id"], receipt["count"]) != (
                    day, issue["run_id"], len(issue["tips"])):
                raise ValueError("unexpected Pi receipt")
            if replay and receipt["added"] != 0:
                raise ValueError("Pi failed duplicate check")
            print(json.dumps(receipt))
        with db:
            db.execute("UPDATE issues SET delivered_at=CURRENT_TIMESTAMP WHERE day=?", (day,))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    collect = sub.add_parser("collect")
    collect.add_argument("payload", help="base64 encoded UTF-8 JSON, or - for stdin JSON")
    sub.add_parser("missing").add_argument("day")
    for action in ("status", "receive", "receive-status", "sync"):
        sub.add_parser(action)
    parser.add_argument("--scheduled", action="store_true")
    args = parser.parse_args()
    origin = "scheduled" if args.scheduled else "manual"
    remote = args.action in ("receive", "receive-status")
    with closing(open_db(REMOTE if remote else LOCAL)) as db:
        if args.action == "receive-status":
            print(json.dumps({"received": db.execute(
                "SELECT day,count(*) FROM tips GROUP BY day ORDER BY day DESC LIMIT 7"
            ).fetchall(), "checks_utc": status(db)["checks_utc"]}))
        elif args.action == "status":
            print(json.dumps(status(db)))
        elif args.action == "missing":
            missing(db, args.day, origin)
            print(json.dumps(status(db)))
        elif args.action == "sync":
            sync(db)
        else:
            if remote or args.payload == "-":
                data = sys.stdin.buffer.read(1024 * 1024 + 1)
            else:
                data = base64.b64decode(args.payload, validate=True)
            if len(data) > 1024 * 1024:
                raise ValueError("oversized input")
            print(json.dumps(record(db, json.loads(data), "pi" if remote else origin)))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, AttributeError, OSError, RuntimeError,
            sqlite3.Error, subprocess.TimeoutExpired) as error:
        sys.exit(f"musiktipps: {error}")
