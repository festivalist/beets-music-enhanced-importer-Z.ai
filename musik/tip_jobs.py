"""Opt-in consumer of the Pi inbox. Only the serial bot worker contacts MG."""

import asyncio
from collections import Counter
from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import time
import traceback

import requests
from mediafile import MediaFile, UnreadableFileError

from . import engine, jobs, musicgrabber as mg, paths, scan, tips, tip_weekly, upgrades
from .tip_tracks import candidate, matches, owned, resolve

ENABLED = tips.REMOTE.with_name("tips-enabled")


def connect():
    db = sqlite3.connect(tips.REMOTE.as_uri() + "?mode=rw", uri=True, timeout=10)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS tip_days(
            day TEXT PRIMARY KEY, summary TEXT NOT NULL, message_id INTEGER
        );
        CREATE TABLE IF NOT EXISTS tip_downloads(
            day TEXT, slot INTEGER, number INTEGER, title TEXT NOT NULL,
            status TEXT NOT NULL, mg_id TEXT, detail TEXT,
            PRIMARY KEY(day,slot,number)
        );
        CREATE TABLE IF NOT EXISTS tip_upgrades(
            mg_id TEXT PRIMARY KEY, codec TEXT NOT NULL, bps INTEGER NOT NULL,
            minimum INTEGER NOT NULL, claimed INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tip_interruptions(
            day TEXT, slot INTEGER, number INTEGER, failed_id TEXT NOT NULL,
            PRIMARY KEY(day,slot,number)
        );
        CREATE TABLE IF NOT EXISTS tip_rechecks(
            day TEXT PRIMARY KEY, done INTEGER DEFAULT 0, edit INTEGER DEFAULT 0
        );
    """ + tip_weekly.SCHEMA)
    return db


def next_job(db, start):
    # A previous version could finish a day after a source timeout even
    # when an interrupted order still needed reconciliation.
    missing = db.execute("""
        SELECT DISTINCT day FROM tip_downloads JOIN tip_days USING(day)
        WHERE (status='queued' OR (status='unconfirmed'
               AND detail LIKE 'Audio quality too low%')) AND day>=?
        AND NOT EXISTS (SELECT 1 FROM tip_rechecks r WHERE r.day=tip_days.day)
    """, (start,)).fetchall()
    if missing:
        with db:
            db.executemany("INSERT OR IGNORE INTO tip_rechecks(day) VALUES(?)", missing)
    busy = tip_weekly.busy_days()
    for day, in db.execute("""
        SELECT day FROM issues WHERE day>=?
        AND (day NOT IN (SELECT day FROM tip_days)
             OR day IN (SELECT day FROM tip_rechecks WHERE done=0))
        AND EXISTS (SELECT 1 FROM checks WHERE checks.day=issues.day
                    AND origin='pi' AND result='ok' AND added=0)
        ORDER BY day
    """, (start,)):
        if day not in busy:
            return jobs.add_job("Musiktipps " + day, 0, kind="tips", tip_day=day)


def _poll(start):
    with closing(connect()) as db:
        return next_job(db, start) or tip_weekly.schedule(db, start)


def _pending():
    with closing(connect()) as db:
        return db.execute("""SELECT day,summary,message_id FROM tip_days
                        LEFT JOIN tip_rechecks USING(day)
                        WHERE coalesce(done,1)=1 AND (message_id IS NULL OR edit=1)
                        ORDER BY day LIMIT 1""").fetchone()


def _ack(day, message_id):
    with closing(connect()) as db, db:
        db.execute("UPDATE tip_days SET message_id=? WHERE day=?", (message_id, day))
        db.execute("UPDATE tip_rechecks SET edit=0 WHERE day=?", (day,))


async def notify(bot, chats):
    if len(chats) != 1 or chats[0] <= 0:
        return
    row = await asyncio.to_thread(_pending)
    if row:
        day, summary, message_id = row
        kwargs = dict(chat_id=chats[0], text=summary, disable_web_page_preview=True)
        if message_id:
            await asyncio.wait_for(bot.edit_message_text(message_id=message_id, **kwargs), 20)
        else:
            message = await asyncio.wait_for(bot.send_message(**kwargs), 20)
            message_id = message.message_id
        await asyncio.to_thread(_ack, day, message_id)


async def watch(app, allowlist):
    while True:
        try:
            if ENABLED.is_file() and tips.REMOTE.is_file():
                start = tips.issue_date(ENABLED.read_text().strip())
                try:
                    job = await asyncio.to_thread(_poll, start)
                except sqlite3.OperationalError as exc:
                    if getattr(exc, "sqlite_errorcode", 0) & 255 != sqlite3.SQLITE_BUSY:
                        raise
                    print("tips: database busy, retrying in 5s")
                    await asyncio.sleep(5)
                    continue
                if job:
                    app.bot_data["queue"].put_nowait(job)
                try:
                    await notify(app.bot, allowlist())
                except Exception as exc:
                    print("tips: Telegram pending", type(exc).__name__)
        except Exception:
            traceback.print_exc()
        await asyncio.sleep(60)


def dispatch(db, lib, day, slot, track, genre="", *, week=None):
    key = day, slot, track.number
    exclude_source = None
    previous = db.execute("SELECT status,mg_id,title FROM tip_downloads "
                          "WHERE day=? AND slot=? AND number=?", key).fetchone()
    if week and (not previous or previous[0] != "loaded") and owned(lib, track, any_album=True):
        return "owned", None
    if previous:
        state, old_id, title = previous
        if title != track.title:
            return "held", None
        if state not in ("queued", "unconfirmed") or not old_id:
            return state, old_id
        old = mg._api("GET", f"/api/jobs/{old_id}")
        if old.get("status") != "failed" or old.get("final_path"):
            return state, old_id
        # MG may replace our title with a label's catalogue suffix.
        if old.get("title") != title and not (track.seconds and matches(track, {
                "artist": old.get("artist") or "", "title": old.get("title") or "",
                "duration_secs": old.get("selected_duration_secs")})):
            return state, old_id
        reason = old.get("error") or ""
        if reason.startswith("Audio quality too low") and old.get("source"):
            exclude_source = old["source"]
        elif not week and reason != "Interrupted by a restart":
            return state, old_id
    if not week and owned(lib, track):
        return "owned", None
    if week:
        other = tip_weekly.other_order(db, key, track)
        if other:
            return other, None
        if tip_weekly.mg_busy(track):
            return "uncertain", None
        if not tip_weekly.claim(db, week, track, previous[1] if previous else None):
            return "held", None
    try:
        token, pick = candidate(track, exclude_source=exclude_source, genre=genre)
    except mg.MGUnavailable:
        pick = None
    if not pick:
        # A partial response from search_all can omit a busy provider.
        if not week:
            with db:
                db.execute("INSERT OR IGNORE INTO tip_rechecks(day) VALUES(?)", (day,))
        return "held", None
    if week and tip_weekly.mg_busy(track, pick):
        return "uncertain", None
    # Reserve BEFORE the POST. A lost reply must never cause a second download.
    with db:
        if previous:
            if not week and not db.execute("INSERT OR IGNORE INTO tip_interruptions VALUES(?,?,?,?)",
                                           (*key, old_id)).rowcount:
                return "unconfirmed", old_id
            db.execute("UPDATE tip_downloads SET status='uncertain',mg_id=NULL,detail=NULL "
                       "WHERE day=? AND slot=? AND number=?", key)
        else:
            db.execute("INSERT INTO tip_downloads(day,slot,number,title,status) "
                       "VALUES(?,?,?,?,'uncertain')", (*key, track.title))
    mg_id = mg.download(pick, token, tip_track=track)
    with db:
        db.execute("UPDATE tip_downloads SET status='queued',mg_id=?,detail=? "
                   "WHERE day=? AND slot=? AND number=?", (mg_id, pick.get("quality"), *key))
    return "queued", mg_id


def _upgrade(path, minimum, claimed):
    """MediaFile can estimate Opus bitrate from size and duration."""
    try:
        audio = MediaFile(scan.openable(str(path)))
        if audio.format not in upgrades.LOSSY_FORMATS:
            return None
        bps = int(audio.bitrate or 0)
        if 0 < bps < max(minimum * 1000, claimed * 800):
            return audio.format, bps, minimum, claimed
    except (UnreadableFileError, OSError, ValueError, TypeError) as exc:
        print("tips: bitrate unavailable", type(exc).__name__)
    return None


def settle(db, mg_id, minimum=192):
    upgrade = None
    try:
        job = mg.wait_for_job(mg_id)
        detail = job.get("final_path") or ""
        relative = Path(detail).relative_to("/music")
        base = (Path(paths.incoming_path()) / "musicgrabber").resolve(strict=True)
        path = (base / relative).resolve(strict=True)
        state = "loaded" if path.is_relative_to(base) and scan.readable_file(str(path)) else "unconfirmed"
        if state == "loaded":
            row = db.execute("SELECT detail FROM tip_downloads WHERE mg_id=? AND status='queued'",
                             (mg_id,)).fetchone()
            claimed = mg.claimed_kbps(row[0] if row else None) or mg.claimed_kbps(job.get("quality"))
            upgrade = _upgrade(path, minimum, claimed)
    except (mg.MGJobFailed, mg.MGUnavailable, OSError, ValueError) as exc:
        state, detail = "unconfirmed", str(exc)[:200]
    with db:
        if upgrade:
            db.execute("INSERT OR IGNORE INTO tip_upgrades VALUES(?,?,?,?,?)", (mg_id, *upgrade))
        db.execute("UPDATE tip_downloads SET status=?,detail=? WHERE mg_id=?",
                   (state, detail, mg_id))
    return state


LABELS = {"loaded": "geladen", "owned": "im Bestand", "held": "vorgemerkt",
          "uncertain": "Übergabe unklar", "unconfirmed": "nicht bestätigt"}


def _upgrade_note(db, day):
    rows = db.execute("""
        SELECT title,codec,bps,minimum,claimed FROM tip_downloads JOIN tip_upgrades USING(mg_id)
        WHERE day=? AND status='loaded' ORDER BY slot,number
    """, (day,)).fetchall()
    if not rows:
        return ""
    notes = [f"⚠️ Für Upgrade vorgemerkt ({len(rows)})"]
    for title, codec, bps, minimum, claimed in rows[:8]:
        target = f"Minimum {minimum}" if bps < minimum * 1000 else f"angekündigt {claimed}"
        rate = f"{bps / 1000:g}".replace(".", ",")
        notes.append(f"• {title[:75]} · {codec} {rate} kbit/s ({target} kbit/s)")
    if len(rows) > 8:
        notes.append(f"… und {len(rows) - 8} weitere")
    return "\n".join(notes)


def acquire(db, day, lib, *, week=None, minimum=192):
    issue = tips.read_issue(db, day)
    tips.validate(issue)
    results = []
    for slot, tip in enumerate(issue["tips"]):
        counts = Counter()
        results.append((tip, counts))
        try:
            tracks = tip_weekly.tracklist(db, day, slot, tip, resolve)
        except (requests.RequestException, ValueError, TypeError, KeyError, IndexError) as exc:
            print("tips: source unavailable", slot, type(exc).__name__)
            if not week and isinstance(exc, requests.RequestException):
                with db:
                    db.execute("INSERT OR IGNORE INTO tip_rechecks(day) VALUES(?)", (day,))
            tracks = []
        if not tracks:
            counts["loaded"] = db.execute(
                "SELECT COUNT(*) FROM tip_downloads WHERE day=? AND slot=? AND status='loaded'",
                (day, slot)).fetchone()[0]
            counts["held"] += 1
        for track in tracks:
            try:
                status, mg_id = dispatch(db, lib, day, slot, track, tip["genre"], week=week)
            except (mg.MGUnavailable, mg.MGJobFailed) as exc:
                print("tips: MG unavailable", slot, track.number, type(exc).__name__)
                status, mg_id = "uncertain", None
            # Do not let downloads compete with subsequent searches for
            # the same provider slot on the Pi.
            if status == "queued":
                status = settle(db, mg_id, minimum=minimum)
            counts[status] += 1
    lines = ["🎵 Musiktipps vom " + day + "\nMusicGrabber · vor dem beets-Import"]
    if note := _upgrade_note(db, day):
        lines.append(note)
    for tip, counts in results:
        note = ", ".join(f"{n} {LABELS[state]}" for state, n in counts.items() if n)
        lines.append(f"{tip['genre'][:40]} · {tip['artist'][:90]} – {tip['title'][:110]}\n{note}")
    return "\n\n".join(lines)[:4000]


def check_staging():
    root = Path(paths.library_root()).resolve(strict=True)
    incoming = Path(paths.incoming_path())
    stage = incoming / "musicgrabber"
    config = mg.mg_config()
    if (not config.get("enabled") or config["url"].rstrip("/") != mg.DEFAULTS["url"] or
            stage.resolve(strict=True) != root / "_incoming" / "musicgrabber"):
        raise ValueError("MG staging not configured")
    mount = subprocess.check_output(
        ["docker", "inspect", "-f",
         '{{range .Mounts}}{{if eq .Destination "/music"}}{{.Source}}{{end}}{{end}}',
         "musicgrabber"], text=True, timeout=15).strip()
    if not mount or Path(mount).resolve(strict=True) != stage.resolve():
        raise ValueError("wrong MusicGrabber mount")
    mg.ensure_staging_layout()
    for sub in ("Singles", "Albums"):
        if (stage / sub).resolve(strict=True).parent != stage.resolve():
            raise ValueError("unsafe MG staging")


def execute(job):
    day = job["tip_day"]
    week = job.get("tip_week")
    jobs.update_job(job["id"], status="running", started=time.time())
    try:
        if not ENABLED.is_file() or day < tips.issue_date(ENABLED.read_text().strip()):
            raise ValueError("tips disabled")
        with closing(connect()) as db:
            done = db.execute("SELECT summary FROM tip_days WHERE day=?", (day,)).fetchone()
            pending = db.execute("SELECT 1 FROM tip_rechecks WHERE day=? AND done=0", (day,)).fetchone()
            if week and not tip_weekly.begin(db, day, week):
                summary = "Wochenprüfung bereits erledigt oder Tageslauf ausstehend"
            elif not week and done and not pending:
                summary = done[0]
            else:
                with paths.ingest_lock(wait=120) as locked:
                    if not locked:
                        raise TimeoutError("ingest busy")
                    check_staging()
                    minimum = mg.minimum_kbps()
                    with engine.library_snapshot(temp_dir="/dev/shm") as lib:
                        summary = acquire(db, day, lib, week=week, minimum=minimum)
                with db:
                    if week:
                        tip_weekly.finish(db, day, week, summary)
                    elif done:
                        db.execute("UPDATE tip_days SET summary=? WHERE day=?", (summary, day))
                        db.execute("UPDATE tip_rechecks SET done=1,edit=? WHERE day=?",
                                   (summary != done[0], day))
                    else:
                        db.execute("INSERT INTO tip_days(day,summary) VALUES(?,?)", (day, summary))
        status = "done"
    except Exception as exc:
        traceback.print_exc()
        status, summary = "error", f"Musiktipps {day} · {type(exc).__name__}"
    jobs.update_job(job["id"], status=status, finished=time.time(), summary=summary)
