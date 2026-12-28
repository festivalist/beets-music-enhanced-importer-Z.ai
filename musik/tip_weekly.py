"""One Berlin Monday pass over the previous week's confirmed tips."""

from dataclasses import asdict
from datetime import datetime, timedelta
import json
import time
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from . import jobs, musicgrabber as mg
from .tip_tracks import Track, matches, norm


SCHEMA = """
    CREATE TABLE IF NOT EXISTS tip_tracklists(
        day TEXT, slot INTEGER, tracks TEXT NOT NULL, PRIMARY KEY(day,slot)
    );
    CREATE TABLE IF NOT EXISTS tip_weeks(monday TEXT PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS tip_week_days(
        day TEXT PRIMARY KEY, monday TEXT NOT NULL, loaded_before INTEGER NOT NULL,
        done INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS tip_week_attempts(
        monday TEXT, artist TEXT, title TEXT, failed_id TEXT,
        PRIMARY KEY(monday,artist,title)
    );
"""


def busy_days():
    return {j["tip_day"] for j in jobs.load_jobs()
            if j.get("kind") == "tips" and (j["status"] in ("queued", "running")
                or (j["status"] == "error" and time.time() - (j.get("finished") or 0) < 300))}


def schedule(db, start, now=None):
    """Freeze the set at the first poll in the 01:00 hour. Resume unfinished
    days from that same set, including after a worker or Pi restart."""
    if now is None:
        now = datetime.now(ZoneInfo("Europe/Berlin"))
    monday = now.date() - timedelta(days=now.weekday())
    end = monday.isoformat()
    if now.weekday() == 0 and now.hour == 1:
        first = max(start, (monday - timedelta(days=7)).isoformat())
        with db:
            if db.execute("INSERT OR IGNORE INTO tip_weeks VALUES(?)", (end,)).rowcount:
                db.execute("""
                    INSERT INTO tip_week_days(day,monday,loaded_before)
                    SELECT d.day, ?, (SELECT count(*) FROM tip_downloads x
                                      WHERE x.day=d.day AND x.status='loaded')
                    FROM tip_days d WHERE d.day>=? AND d.day<?
                    AND EXISTS (SELECT 1 FROM checks c WHERE c.day=d.day
                        AND origin='pi' AND result='ok' AND added=0)
                """, (end, first, end))
    row = db.execute("""
        SELECT day FROM tip_week_days LEFT JOIN tip_rechecks USING(day)
        WHERE monday=? AND day>=? AND tip_week_days.done=0
        AND coalesce(tip_rechecks.done,1)=1 ORDER BY day LIMIT 1
    """, (end, start)).fetchone()
    if not row:
        return
    day = row[0]
    if day in busy_days():
        return
    return jobs.add_job("Musiktipps Wochenprüfung " + day, 0,
                        kind="tips", tip_day=day, tip_week=end)


def tracklist(db, day, slot, tip, resolve):
    # A stable list also keeps the numbering of earlier reservations intact.
    row = db.execute("SELECT tracks FROM tip_tracklists WHERE day=? AND slot=?",
                     (day, slot)).fetchone()
    if row:
        return [Track(**t) for t in json.loads(row[0])]
    tracks = resolve(tip)
    if tracks:
        with db:
            db.execute("INSERT OR IGNORE INTO tip_tracklists VALUES(?,?,?)",
                       (day, slot, json.dumps([asdict(t) for t in tracks])))
    return tracks


def begin(db, day, monday):
    with db:
        row = db.execute("SELECT 1 FROM tip_week_days WHERE day=? AND monday=? AND done=0",
                         (day, monday)).fetchone()
        if not row:
            return False
        # A weekly failure must never arm the daily immediate retry.
        db.execute("INSERT OR IGNORE INTO tip_rechecks(day,done) VALUES(?,1)", (day,))
        return db.execute("SELECT done FROM tip_rechecks WHERE day=?", (day,)).fetchone()[0] == 1


def finish(db, day, monday, summary):
    with db:
        changed = db.execute("""
            UPDATE tip_week_days SET done=1 WHERE day=? AND monday=? AND done=0
            RETURNING loaded_before
        """, (day, monday)).fetchone()
        loaded = db.execute("SELECT count(*) FROM tip_downloads WHERE day=? AND status='loaded'",
                            (day,)).fetchone()[0]
        if changed and loaded > changed[0]:
            db.execute("UPDATE tip_days SET summary=? WHERE day=?", (summary, day))
            db.execute("UPDATE tip_rechecks SET edit=1 WHERE day=?", (day,))


def claim(db, monday, track, failed_id):
    # Commit before the search. Even a crash with a missing HTTP response
    # cannot authorize a second attempt for this recording in this week.
    with db:
        return db.execute("INSERT OR IGNORE INTO tip_week_attempts VALUES(?,?,?,?)",
                          (monday, norm(track.artist), norm(track.title), failed_id)).rowcount


def other_order(db, key, track):
    """Check all issue dates, including deliveries not yet imported by beets."""
    rows = db.execute("""
        WITH slots AS (SELECT day, artist, row_number() OVER
            (PARTITION BY day ORDER BY rowid)-1 AS slot FROM tips)
        SELECT artist,title,status,mg_id FROM tip_downloads JOIN slots USING(day,slot)
        WHERE (day,slot,number) != (?,?,?)
    """, key)
    for artist, title, status, mg_id in rows.fetchall():
        if norm(artist) != norm(track.artist) or norm(title) != norm(track.title):
            continue
        if status == "loaded":
            return "loaded"
        if status == "unconfirmed" and mg_id:
            old = mg._api("GET", f"/api/jobs/{mg_id}")
            if old.get("status") == "failed" and not old.get("final_path"):
                continue
        return "uncertain"


def mg_busy(track, pick=None):
    """Read local MG history, including orders submitted outside the bot."""
    page = 1
    while True:
        params = urlencode(dict(q=track.title, page=page, per_page=100))
        data = mg._api("GET", "/api/jobs?" + params)
        for job in data["jobs"]:
            if job.get("file_deleted") or (job["status"] == "failed" and not job.get("final_path")):
                continue
            if (pick and pick.get("video_id") and job.get("video_id") == pick["video_id"]
                    and job.get("source") == pick["source"]):
                return True
            artist = job.get("artist") or ""
            title = job.get("album_track_title") or job.get("title") or ""
            if ((norm(artist) == norm(track.artist) and norm(title) == norm(track.title))
                    or matches(track, dict(artist=artist, title=title,
                                           duration_secs=job.get("selected_duration_secs")))):
                return True
        if page >= data["pages"]:
            return False
        page += 1
