"""Pull private daily recommendation metadata. No Windows or library access."""
import datetime as dt
import json
import os
import re
import sys

import requests

from . import tip_inbox, tips


def get(url, token, raw=False):
    media = "application/vnd.github.raw+json" if raw else "application/vnd.github+json"
    with requests.get(url, headers={"Accept": media, "Authorization": "Bearer " + token},
                      timeout=(5, 15), allow_redirects=False, stream=True) as response:
        if response.status_code == 404 and raw:
            return None
        if response.status_code != 200:
            raise RuntimeError("GitHub HTTP " + str(response.status_code))
        body = bytearray()
        for block in response.iter_content(8192):
            body.extend(block)
            if len(body) > 131072:
                raise ValueError("oversized response")
        return json.loads(body)


def settings_from(config):
    info = config.stat()
    if config.is_symlink() or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError("require private configuration")
    return json.loads(config.read_bytes())


def pull(settings, today, fetch=get):
    repo, token = settings["repo"], settings["token"]
    if not re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_-]+", repo) or not token:
        raise ValueError("invalid configuration")
    url = "https://api.github.com/repos/" + repo
    if fetch(url, token).get("private") is not True:
        raise ValueError("private repository required")
    start = dt.date.fromisoformat(settings["start"])
    failures = []
    for offset in range(21):
        day = today - dt.timedelta(days=offset)
        if day < start:
            break
        name = day.isoformat()
        local = tip_inbox.folder() / (name + ".json")
        if local.exists():
            old = json.loads(local.read_bytes())
            if not old["rejected"] and len(old["tips"]) >= 4:
                continue
        try:
            issue = fetch(url + "/contents/days/" + name + ".json", token, raw=True)
            if issue is None:
                continue
            if (issue["date"] != name or not isinstance(issue["tips"], list)
                    or len(issue["tips"]) > 100
                    or (not issue["tips"] and issue.get("no_update") is not True)):
                raise ValueError("invalid daily issue")
            print(json.dumps(tip_inbox.receive(issue)))
        except (ValueError, KeyError, TypeError, AttributeError):
            failures.append(name)
    if failures:
        raise ValueError("invalid issues: " + ", ".join(failures))


if __name__ == "__main__":
    config = tips.REMOTE.with_name("listening-cloud.json")
    if not config.exists():
        sys.exit("Cloud-Eingang nicht konfiguriert")
    try:
        pull(settings_from(config), dt.date.today())
        tip_inbox.save(config.with_suffix(".status"), {"ok": True})
    except Exception as exc:
        tip_inbox.save(config.with_suffix(".status"), {"ok": False})
        sys.exit("Cloud-Eingang: " + type(exc).__name__)
