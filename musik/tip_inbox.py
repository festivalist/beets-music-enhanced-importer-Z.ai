"""Private playlist metadata only. Never write the acquisition database."""
import base64
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from uuid import UUID

from . import tips


def folder():
    return tips.REMOTE.parent / "listening"


def save(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w") as f:
        json.dump(data, f)
    os.replace(f.name, path)


def receive(issue):
    day = tips.issue_date(issue["date"])
    run = issue["run_id"]
    if str(UUID(run)) != run or not isinstance(issue["tips"], list):
        raise ValueError("invalid run")
    path = folder() / (day + ".json")
    old = json.loads(path.read_text()) if path.exists() else None
    if old and old["run_id"] != run:
        raise ValueError("conflicting run")
    accepted = old["tips"] if old else []
    rejected = 0
    for tip in issue["tips"]:
        try:
            tips.validate(dict(date=day, run_id=run, tips=[tip]))
            key = tuple(tips.key(tip[k]) for k in ("artist", "title"))
            match = next((t for t in accepted if tuple(tips.key(t[k]) for k in
                          ("artist", "title")) == key), None)
            if not match:
                accepted.append(tip)
            elif match != tip:
                if not match.get("pick") and dict(match, pick=tip.get("pick")) == tip:
                    match.update(tip)
                else:
                    raise ValueError("conflicting tip")
        except (ValueError, TypeError, AttributeError):
            rejected += 1
    if not accepted and not issue.get("no_update"):
        raise ValueError("no valid tips")
    data = dict(date=day, run_id=run, tips=accepted, rejected=rejected)
    save(path, data)
    return dict(date=day, run_id=run, count=len(accepted), rejected=rejected)


def issues():
    return [json.loads(p.read_text()) for p in sorted(folder().glob("????-??-??.json"), reverse=True)]


def send(issue):
    helper = Path(os.environ["LOCALAPPDATA"]) / "MusicBrainz-automated" / "pi.ps1"
    encoded = base64.b64encode(json.dumps(issue).encode()).decode()
    command = ("cd ~/musik && flock ~/.local/state/musik/listening.lock "
               ".venv/bin/python -m musik.tip_inbox receive " + encoded)
    result = subprocess.run(["pwsh.exe", "-NoProfile", "-File", str(helper),
                             "-Command", command], check=True, capture_output=True,
                            timeout=60, text=True,
                            env={k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"})
    receipt = json.loads(result.stdout)
    if any(receipt[k] != issue[k] for k in ("date", "run_id")):
        raise ValueError("unexpected Pi receipt")
    return receipt


def main():
    action = sys.argv[1]
    if action == "receive":
        print(json.dumps(receive(json.loads(base64.b64decode(sys.argv[2])))))
        return
    if action == "report":
        print(json.dumps([(d["date"], len(d["tips"]), d["rejected"]) for d in issues()[:30]]))
        return
    out = tips.LOCAL.parent / "listening"
    if action == "put":
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        day = tips.issue_date(data["date"])
        save(out / (day + ".json"), data)
    elif action == "legacy":
        with sqlite3.connect(tips.LOCAL.as_uri() + "?mode=ro", uri=True) as db:
            for day in tips.status(db)["pending"]:
                save(out / (day + ".json"), tips.read_issue(db, day))
    elif action != "retry":
        raise ValueError("use put, legacy, retry or report")
    failed = []
    for path in sorted(out.glob("????-??-??.json")):
        try:
            receipt = send(json.loads(path.read_text(encoding="utf-8-sig")))
            print(json.dumps(receipt))
            if receipt["rejected"]:
                failed.append(path.stem)
            else:
                path.replace(path.with_suffix(".sent"))
        except Exception as exc:
            print(path.stem, type(exc).__name__)
            failed.append(path.stem)
    if failed:
        sys.exit("pending: " + ", ".join(failed))


if __name__ == "__main__":
    main()
