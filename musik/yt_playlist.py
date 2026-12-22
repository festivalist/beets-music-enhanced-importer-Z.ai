"""Download playlist recordings by video ID, retaining evidence across imports."""
import json
import os
import re
import sys
from pathlib import Path

import mutagen

MANIFEST = "_youtube.json"
SOURCE = "----:com.apple.iTunes:SOURCE"
VIDEO = re.compile(r"[A-Za-z0-9_-]{11}")


def clean(value):
    return " ".join((value or "").split())


def spec(info):
    entries = []
    for row in info.get("entries") or []:
        row = row or {}
        vid = row.get("id") or ""
        artist = re.sub(r" - Topic$", "", clean(row.get("channel") or row.get("uploader")))
        title = re.sub(r"\s*[\[(](?:official (?:music )?(?:video|audio|visuali[sz]er)|lyric video)[\])]\s*$",
                       "", clean(row.get("title")), flags=re.I)
        entries.append({"video_id": vid, "artist": artist, "title": title,
                        "seconds": row.get("duration") or 0, "album": clean(row.get("album")),
                        "file": f"yt-{vid}.m4a" if VIDEO.fullmatch(vid) else "unavailable"})
    return {"name": clean(info.get("title")), "entries": entries}


def read(folder):
    try:
        return json.loads((Path(folder) / MANIFEST).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def source(folder, query, cookies):
    from .playlists import _music_info, _ytdlp_fetch

    cached = read(folder)
    if cached:
        return cached
    pid = re.search(r"[?&]list=([\w-]+)", query)
    if not pid:
        raise ValueError("Keine Playlist-ID")
    key = pid[1]
    info = _music_info(key) or _ytdlp_fetch("https://www.youtube.com/playlist?list=" + key, cookies)
    data = spec(info or {})
    if not data["entries"] or not data["name"]:
        raise ValueError("Keine lesbare YouTube-Playlist")
    save(folder, data)
    return data


def save(folder, data):
    path = Path(folder) / MANIFEST
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)


def close_length(entry, length):
    return bool(entry.get("seconds") and length and abs(entry["seconds"] - length) <= 3)


def credits(entry, artist, title, album=""):
    if not entry["artist"] or not entry["title"]:
        return False
    if (clean(artist).casefold(), clean(title).casefold()) != (
            entry["artist"].casefold(), entry["title"].casefold()):
        return False
    # A studio and concert release can have identical track names and durations.
    variant = r"\b(live|concert|unplugged|remix|acoustic|extended)\b"
    return not (set(re.findall(variant, clean(album).casefold())) -
                set(re.findall(variant, (entry.get("album", "") + " " + entry["title"]).casefold())))


def evidence(entry, path):
    """2 = source, 1 = compatible unlabelled copy, 0 = contradiction."""
    try:
        audio = mutagen.File(path)
        if audio is None or not close_length(entry, audio.info.length):
            return 0
        values = audio.get(SOURCE, []) if str(path).lower().endswith(".m4a") else []
        ids = set(re.findall(r"youtube\.com/watch\?v=([\w-]{11})", str(values)))
        if not ids:
            return 1 if entry.get("library_only") else 0
        return 2 if ids == {entry["video_id"]} else 0
    except (OSError, ValueError, mutagen.MutagenError):
        return 0


def staged(path):
    path = Path(os.fsdecode(path))
    if not path.name.startswith("yt-") or not path.parent.name.startswith("fetch-"):
        return None
    data = read(path.parent)
    if data:
        return next((e for e in data["entries"] if e["file"] == path.name), None)


def valid_file(entry, path):
    from .scan import tag_of

    return bool(evidence(entry, path) and credits(
        entry, tag_of(path, "artist"), tag_of(path, "title"), tag_of(path, "album")))


def fetch_one(client, folder, entry):
    from mutagen.mp4 import MP4, MP4FreeForm

    vid = entry["video_id"]
    if not VIDEO.fullmatch(vid) or not entry["artist"] or not entry["title"]:
        raise ValueError("Unvollständige Quelldaten")
    target = folder / f"yt-{vid}.m4a"
    if target.is_file() and valid_file(entry, target):
        return
    url = "https://www.youtube.com/watch?v=" + vid
    info = client.extract_info(url, download=True)
    if info["id"] != vid:
        raise ValueError("Falsche Video-ID")
    temp = folder / f"{vid}.pending"
    audio = MP4(temp)
    if not entry["seconds"]:
        entry["seconds"] = info.get("duration")
    if not close_length(entry, audio.info.length):
        raise ValueError("Abweichende Dauer")
    audio["©nam"] = [entry["title"]]
    audio["©ART"] = audio["aART"] = [entry["artist"]]
    if entry["album"]:
        audio["©alb"] = [entry["album"]]
    if info.get("release_year"):
        audio["©day"] = [str(info["release_year"])]
    audio[SOURCE] = [MP4FreeForm(url.encode())]
    audio.save()
    temp.replace(target)


def run(folder, cookies, pause):
    from yt_dlp import YoutubeDL
    from .fetch import read_context

    folder = Path(folder)
    data = source(folder, read_context(str(folder))["query"], cookies)
    entries = data["entries"]
    opts = {"format": "bestaudio[ext=m4a]", "noplaylist": True,
            "outtmpl": str(folder / "%(id)s.pending"), "quiet": True,
            "noprogress": True, "overwrites": True, "sleep_interval": pause}
    if cookies:
        opts["cookiefile"] = cookies
    failed = 0
    with YoutubeDL(opts) as client:
        for i, entry in enumerate(entries, 1):
            try:
                missing_length = not entry["seconds"]
                fetch_one(client, folder, entry)
                if missing_length:
                    save(folder, data)
                print(f"{i}/{len(entries)} {entry['title']}")
            except Exception as exc:
                print(f"{i}/{len(entries)} Fehler: {type(exc).__name__}: {str(exc)[:180]}")
                failed += 1
    print(f"Failed downloads: {failed}/{len(entries)}")
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], sys.argv[2], int(sys.argv[3])))
