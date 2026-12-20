"""Resolve release metadata and require recording identity before MG dispatch."""

import html
import json
import os
import re
import time
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlsplit

import requests

from . import musicgrabber as mg, releases


@dataclass(frozen=True)
class Track:
    artist: str
    title: str
    seconds: float = 0
    album: str = ""
    number: int = 1
    total: int = 1


def norm(s):
    text = unicodedata.normalize("NFKC", s).casefold()
    return " ".join(re.findall(r"\w+", text.replace("’", "").replace("'", "")))


def primary(s):
    return re.split(r"\s+\(?feat(?:uring)?\.?\s+", s, maxsplit=1, flags=re.I)[0]


def bandcamp(tip):
    url = urlsplit(tip["source"])
    if (url.scheme != "https" or not re.fullmatch(r"[a-z0-9-]+\.bandcamp\.com", url.netloc)
            or not re.fullmatch(r"/(album|track)/[\w-]+/?", url.path)):
        return None
    r = requests.get(url._replace(query="", fragment="").geturl(), headers=releases.HEADERS,
                     timeout=(5, 15), allow_redirects=False)
    r.raise_for_status()
    match = re.search(r'data-tralbum="([^"]+)"', r.text)
    if r.status_code != 200 or not match:
        raise ValueError("unavailable Bandcamp metadata")
    data = json.loads(html.unescape(match[1]))
    artist, title = tip["artist"], tip["title"]
    if norm(data["artist"]) != norm(artist) or norm(data["current"]["title"]) != norm(title):
        raise ValueError("source mismatch")
    rows = data["trackinfo"]
    if not 1 <= len(rows) <= 100:
        raise ValueError("invalid track count")
    if len(rows) == 1:
        if norm(rows[0]["title"]) not in (norm(title), norm(artist + " " + title)):
            raise ValueError("single title mismatch")
        return [Track(artist, title, float(rows[0]["duration"]))]
    if tip["kind"] not in ("album", "ep") or not url.path.startswith("/album/"):
        return []
    return [Track(artist, row["title"], float(row["duration"]), title, i, len(rows))
            for i, row in enumerate(rows, 1)]


def resolve(tip):
    tracks = bandcamp(tip)
    if tracks is not None:
        return tracks
    if tip["kind"] == "track":
        return [Track(tip["artist"], tip["title"])]
    if tip["kind"] not in ("album", "ep"):
        return []
    # Only use a unique official edition. Never use a search hit for the
    # album name as a substitute for its track list.
    artist, title = tip["artist"], tip["title"]
    query = f'release:"{title}" AND artist:"{artist}" AND status:official'
    url = "https://musicbrainz.org/ws/2/release"
    r = requests.get(url, params={"query": query, "fmt": "json"}, headers=releases.HEADERS,
                     timeout=20)
    r.raise_for_status()
    data = r.json()
    editions = [row for row in data["releases"]
                if norm(row["title"]) == norm(title) and row.get("status") == "Official"
                and norm(row["release-group"]["primary-type"]) == tip["kind"]
                and len(row["artist-credit"]) == 1
                and norm(row["artist-credit"][0]["name"]) == norm(artist)]
    if len(editions) != 1 or data["count"] > len(data["releases"]):
        return []
    time.sleep(1)
    r = requests.get(url + "/" + editions[0]["id"],
                     params={"inc": "recordings+artist-credits", "fmt": "json"},
                     headers=releases.HEADERS, timeout=20)
    r.raise_for_status()
    media = r.json()["media"]
    if len(media) != 1 or not 1 <= len(media[0]["tracks"]) <= 100:
        return []
    rows = media[0]["tracks"]
    if any(norm(t["artist-credit"][0]["name"]) != norm(artist) for t in rows):
        return []
    return [Track(artist, row["title"], row["length"] / 1000, title, i, len(rows))
            for i, row in enumerate(rows, 1)]


def matches(track, result):
    artist = re.sub(r"\s+- Topic$", "", result["artist"], flags=re.I)
    title = result["title"]
    if not norm(track.artist) or not norm(track.title):
        return False
    if track.seconds:
        if not result.get("duration_secs") or abs(result["duration_secs"] - track.seconds) > 3:
            return False
        # Labels sometimes publish "Artist - Title [catalogue number]".
        title = re.sub(r"\s+\[[A-Z]{1,10}[- ]?\d+[A-Z]?\]$", "", title)
        if " - " in title:
            credit, song = title.split(" - ", 1)
            if norm(credit) == norm(track.artist) and norm(song) == norm(track.title):
                return True
        if norm(artist) == norm(primary(track.artist)) and norm(title) == norm(track.title):
            return True
    return norm(artist) == norm(track.artist) and norm(title) == norm(track.title)


def candidate(track, *, exclude_source=None, genre=""):
    queries = [f"{track.artist} - {primary(track.title)}"]
    if primary(track.artist) != track.artist:
        guest = re.split(r"\s+feat(?:uring)?\.?\s+", track.artist, flags=re.I)[-1]
        queries.append(f"{track.title} {guest}")
    searches = [(query, "all") for query in queries]
    searches.append((queries[-1], "youtube"))
    if genre and track.seconds:
        searches.append((f"{track.title} {track.artist} {genre}", "youtube"))
    for query, source in searches:
        token, results = mg.search(query, limit=15, source=source)
        valid = [r for r in results if r["source"] != exclude_source and matches(track, r)]
        ranked = mg.ranked_results(query, valid)
        if ranked:
            return token, max(ranked, key=lambda r: (r["quality_tier"], r["relevance"],
                              -abs((r["duration_secs"] or 0) - track.seconds)))
    return "", None


def owned(lib, track):
    from beets.dbcore.query import SubstringQuery
    word = max(re.findall(r"\w+", primary(track.title)), key=len)
    for it in lib.items(SubstringQuery("title", word)):
        if norm(primary(it.artist or "")) != norm(primary(track.artist)):
            continue
        if norm(primary(it.title or "")) != norm(primary(track.title)):
            continue
        if track.album and norm(it.album or "") != norm(track.album):
            continue
        if not os.path.isfile(it.path):
            raise OSError("missing beets path")
        return True
    return False
