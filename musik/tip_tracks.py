"""Resolve release metadata and require recording identity before MG dispatch."""

import html
import json
import math
import os
import re
import time
import unicodedata
from dataclasses import dataclass, replace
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
    featured: bool = False


def norm(s):
    text = unicodedata.normalize("NFKC", s).casefold()
    return " ".join(re.findall(r"\w+", text.replace("’", "").replace("'", "")))


def primary(s):
    return re.split(r"\s+\(?feat(?:uring)?\.?\s+", s, maxsplit=1, flags=re.I)[0]


_CATALOGUE = re.compile(r"^[A-Z]{1,10}[- ]?\d+[A-Z]?\s+[-/]\s+(?=.+ - )", re.I)


def _credits(value):
    return tuple(norm(name) for name in re.split(r",\s*|\s+(?:&|and)\s+",
                 value.strip().rstrip(","), flags=re.I))


def _release_credits(tip, data):
    """Return declared remixers, or no extras for a single-artist release."""
    artist, title = norm(tip["artist"]), norm(tip["title"])
    current = data["current"]
    if not artist or not title or artist in ("various artists", "various", "va"):
        raise ValueError("ambiguous release")
    if current.get("artist") and norm(current["artist"]) != norm(data["artist"]):
        raise ValueError("conflicting credits")
    name = current["title"]
    if norm(data["artist"]) == artist and norm(name) == title:
        return ()
    # A catalogue number never substitutes for the lead credit.
    name = _CATALOGUE.sub("", name)
    lead, _, release = name.partition(" - ")
    if norm(lead) != artist:
        raise ValueError("label artist mismatch")
    if norm(data["artist"]) == artist and norm(release) == title:
        return ()
    remix = re.fullmatch(r"(.+?)\s+EP\s+incl\.?\s*/\s*(.+)\s+remixes", release, re.I)
    if not remix or norm(remix[1]) != title:
        raise ValueError("label title mismatch")
    extras = _credits(remix[2])
    if not all(extras) or _credits(data["artist"]) != (artist, *extras):
        raise ValueError("undeclared remixers")
    return extras


def _album_tracks(tip, rows, extras):
    artist, album = tip["artist"], tip["title"]
    tracks = []
    originals = 0
    remixers = []
    for i, row in enumerate(rows, 1):
        seconds = float(row["duration"])
        if row.get("track_num") != i or not math.isfinite(seconds) or seconds <= 0:
            raise ValueError("incomplete track list")
        credit, sep, title = (row["title"] or "").partition(" - ")
        if not sep:
            title = credit
            credit = row.get("artist") or artist
        elif row.get("artist") and norm(row["artist"]) != norm(credit):
            raise ValueError("conflicting track credits")
        if not norm(title):
            raise ValueError("empty title")
        if extras:
            # Only a one-song remix EP can supply a missing song name.
            mix = re.fullmatch(r"(.+?)\s+\((.+?) Remix(?: Remix)?\)", title, re.I)
            if mix and norm(mix[1]) in (norm(album), norm(artist)):
                names = _credits(mix[2])
                if _credits(credit) not in (names, (norm(artist), *names)):
                    raise ValueError("remix credit mismatch")
                remixers.extend(names)
                title = f"{album} ({mix[2]} Remix)"
            elif norm(credit) == norm(artist) and norm(title) == norm(album + " (Original Mix)"):
                originals += 1
            else:
                raise ValueError("ambiguous remix EP")
        elif norm(credit) != norm(artist):
            raise ValueError("foreign track artist")
        tracks.append(Track(artist, title, seconds, album, i, len(rows)))
    if extras and (originals != 1 or sorted(remixers) != sorted(extras)):
        raise ValueError("incomplete remix EP")
    if len({norm(t.title) for t in tracks}) != len(rows):
        raise ValueError("ambiguous track titles")
    return tracks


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
    rows = data["trackinfo"]
    if not 1 <= len(rows) <= 100:
        raise ValueError("invalid track count")
    if len(rows) == 1:
        if (norm(data["artist"]) != norm(artist) or norm(data["current"]["title"]) != norm(title)
                or norm(rows[0].get("artist") or artist) != norm(artist)
                or norm(rows[0]["title"]) not in (norm(title), norm(artist + " " + title))):
            raise ValueError("single title mismatch")
        return [Track(artist, title, float(rows[0]["duration"]))]
    if (tip["kind"] not in ("album", "ep", "unknown") or not url.path.startswith("/album/")
            or data["current"].get("type") != "album"):
        return []
    tracks = _album_tracks(tip, rows, _release_credits(tip, data))
    featured = data["current"].get("featured_track_id")
    selected = [i for i, row in enumerate(rows)
                if featured and row.get("track_id") == featured
                and not any(row.get(k) for k in ("private", "is_draft", "unreleased_track"))]
    if len(selected) == 1 and data.get("featured_track_id", featured) == featured:
        i = selected[0]
        tracks[i] = replace(tracks[i], featured=True)
    return tracks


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
        if not result.get("duration_secs") or not math.isclose(
                result["duration_secs"], track.seconds, abs_tol=3, rel_tol=0):
            return False
        # Labels sometimes publish "Artist - Title [catalogue number]".
        title = re.sub(r"\s+\[[A-Z]{1,10}[- ]?\d+[A-Z]?\]$", "", title)
        title = _CATALOGUE.sub("", title)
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


def _edition_match(it, track, title):
    """Some stores omit 'EP' and '(Original Mix)' in library tags only."""
    return (track.total > 1 and track.seconds > 0
            and norm(it.artist or "") == norm(track.artist)
            and norm(it.title or "") in (norm(title), norm(track.title))
            and norm(re.sub(r"\s+EP$", "", it.album or "", flags=re.I))
            == norm(re.sub(r"\s+EP$", "", track.album, flags=re.I))
            and (it.track, it.tracktotal) == (track.number, track.total)
            and math.isclose(it.length, track.seconds, abs_tol=1, rel_tol=0))


def owned(lib, track, *, any_album=False):
    from beets.dbcore.query import SubstringQuery
    title = re.sub(r"\s+\(Original Mix\)$", "", track.title, flags=re.I)
    words = re.findall(r"\w+", primary(title))
    if not words:
        return False
    word = max(words, key=len)
    for it in lib.items(SubstringQuery("title", word)):
        same_tags = (norm(primary(it.artist or "")) == norm(primary(track.artist))
                     and norm(primary(it.title or "")) == norm(primary(track.title)))
        same_album = not track.album or norm(it.album or "") == norm(track.album)
        # A catalogue suffix or another release (e.g. a compilation)
        # requires the same mix and an independently matching duration.
        tagged = same_tags and same_album
        verified = (not tagged and (same_album or any_album) and track.seconds > 0
                    and matches(track, {"artist": it.artist or "", "title": it.title or "",
                                        "duration_secs": it.length}))
        if not tagged and not verified and not _edition_match(it, track, title):
            continue
        if not os.path.isfile(it.path):
            raise OSError("missing beets path")
        return True
    return False
