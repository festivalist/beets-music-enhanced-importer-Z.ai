"""Check delivery and actual Plex contents independently of ingest."""
import datetime as dt
import json
from pathlib import Path
import sys
import time

from . import tip_inbox as inbox, tip_playlist as pl, tips


def findings(now):
    root = tips.REMOTE.parent
    problems = []
    cloud = root / "listening-cloud.json"
    if cloud.exists():
        status = cloud.with_suffix(".status")
        if (not status.exists() or time.time() - status.stat().st_mtime > 5400
                or not json.loads(status.read_bytes()).get("ok")):
            problems.append("Privater Cloud-Abruf nicht bestätigt")
    issues = {i["date"]: i for i in inbox.issues()}
    due = now.date() - dt.timedelta(days=now.hour < 11)
    for offset in range(7):
        day = (due - dt.timedelta(days=offset)).isoformat()
        if day < "2026-12-23":
            break
        issue = issues.get(day)
        if not issue:
            problems.append(day + " Übergabe fehlt")
        elif not issue["tips"]:
            problems.append(day + " keine ChatGPT-Ausgabe")
        elif issue["rejected"] or len(issue["tips"]) < 4:
            problems.append(day + " unvollständig")
    pulse = root / "listening-pulse"
    if not pulse.exists() or time.time() - pulse.stat().st_mtime > 5400:
        problems.append("Playlist-Abgleich seit über 90 Minuten nicht bestätigt")
    try:
        state = json.loads((root / "tips-plex.json").read_text())
        cfg = pl.plex.plex_config()
        day = due.isoformat()
        if issues.get(day, {}).get("tips"):
            source = inbox.folder() / (day + ".json")
            if pulse.exists() and pulse.stat().st_mtime >= source.stat().st_mtime:
                for lane in (pl.ROCK, pl.ELECTRONIC):
                    if (any(pl._lane(t["genre"]) == lane for t in issues[day]["tips"])
                            and not any(t.get("day") == day and t["lane"] == lane
                                        for t in state["tracks"])):
                        problems.append(day + " " + lane + " ohne neuen Bibliothekstreffer")
        for title in (pl.ROCK, pl.ELECTRONIC):
            remote, parts = pl._remote(cfg, state["targets"][title], title)
            expected = [t["dest"] for t in state["tracks"] if t["lane"] == title]
            if (not expected or not pl._equal(remote, parts, expected, title)
                    or not all(Path(p).is_file() for p in expected)):
                problems.append(title + " in Plex unvollständig")
    except Exception:
        problems.append("Plex-Abgleich nicht prüfbar")
    return problems


def notify(message):
    from . import bot
    import requests
    ids = bot._allowlist()
    token = bot._load_token()
    if len(ids) != 1 or ids[0] <= 0 or not token:
        raise ValueError("private Telegram destination required")
    result = requests.post("https://api.telegram.org/bot" + token + "/sendMessage",
                           json=dict(chat_id=ids[0], text=message), timeout=20)
    if not result.ok or not result.json().get("ok"):
        raise RuntimeError("Telegram unavailable")


def check(now, deliver=False):
    path = tips.REMOTE.with_name("listening-alert.json")
    try:
        problems = findings(now)
    except Exception:
        problems = ["Eingang der Musiktipps nicht lesbar"]
    print(json.dumps(problems))
    if not deliver:
        return
    old = json.loads(path.read_text()) if path.exists() else {}
    if problems == old.get("problems", []):
        return
    if problems:
        notify("Musiktipps – Störung\n" + "\n".join(problems))
    elif old:
        notify("Musiktipps – Eingang und beide Plex-Listen wieder bestätigt.")
    inbox.save(path, dict(problems=problems))


if __name__ == "__main__":
    try:
        check(dt.datetime.now(), sys.argv[1:] == ["--notify"])
    except Exception as exc:
        sys.exit("Musiktipps: " + type(exc).__name__)
