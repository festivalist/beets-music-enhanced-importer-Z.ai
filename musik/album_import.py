"""MG album jobs — compare one pressing with the readable beets inventory.

The bulk response (including its track list) is download telemetry only.
Keep the reference immutable across the initial check, ingest and retries.
"""

from dataclasses import dataclass, replace
import re
import time

import requests
from beets.dbcore.query import StringQuery
from beets.library import Album

from . import releases
from .gapfill import LibraryFiles, tokens
from .similar import UUID_RE


@dataclass(frozen=True)
class Track:
    disc: int
    position: int
    index: int  # beets can number continuously across media
    title: str
    artist: str
    seconds: float
    recording: str
    release_track: str
    isrcs: tuple[str, ...]

    @property
    def label(self):
        return f"{self.disc}.{self.position} {self.title}"


@dataclass(frozen=True)
class Edition:
    release: str
    group: str
    artist: str
    title: str
    tracks: tuple[Track, ...]
    source: str = "MusicBrainz"


def _credit(data):
    return "".join(c["name"] + c.get("joinphrase", "")
                   for c in data.get("artist-credit") or []).strip()


def _lookup(url, params):
    for delay in (0, 2, 4):
        if delay:
            time.sleep(delay)
        try:
            response = requests.get(url, headers=releases.HEADERS,
                                    params=params, timeout=(5, 20))
            if response.status_code == 200:
                return response.json()
            if response.status_code != 429 and response.status_code < 500:
                break
        except requests.Timeout:
            continue
        except (requests.RequestException, ValueError):
            break
    return None


def _deezer(edition, release):
    """Only follow an edition's own Deezer relation or barcode. Never
    select the first homonymous search hit or accept a truncated page."""
    identifiers = set()
    for rel in release.get("relations") or []:
        url = (rel.get("url") or {}).get("resource", "")
        match = re.fullmatch(r"https?://(?:www\.)?deezer\.com/(?:\w+/)?album/(\d+)/?", url)
        if match:
            identifiers.add(match[1])
    barcode = release.get("barcode") or ""
    if len(identifiers) == 1:
        key = identifiers.pop()
    elif not identifiers and re.fullmatch(r"\d{12,14}", barcode):
        key = "upc:" + barcode
    else:
        return edition
    data = _lookup(f"https://api.deezer.com/album/{key}", {})
    if not data or data.get("error"):
        return edition
    if key.startswith("upc:"):
        if str(data.get("upc")).lstrip("0") != barcode.lstrip("0"):
            return edition
    elif str(data.get("id")) != key:
        return edition
    rows = data["tracks"]["data"]
    if (tokens(data["title"]) != tokens(edition.title)
            or tokens(data["artist"]["name"]) != tokens(edition.artist)
            or data["nb_tracks"] != len(edition.tracks)
            or len(rows) != len(edition.tracks) or data["tracks"].get("next")):
        return edition
    tracks = []
    for row, track in zip(rows, edition.tracks):
        seconds = int(row["duration"])
        if (row["disk_number"] != track.disc
                or row["track_position"] != track.position
                or tokens(row["title"]) != tokens(track.title)
                or tokens(row["artist"]["name"]) != tokens(track.artist)
                or seconds <= 0
                or (track.seconds and abs(seconds - track.seconds) > 8)):
            return edition
        tracks.append(replace(track, seconds=seconds))
    return replace(edition, tracks=tuple(tracks), source="Deezer + MusicBrainz")


def reference(release_id: str, group: str) -> Edition | None:
    """The selected MB release binds the independent track list to the
    offer and supplies recording IDs even when Deezer has no matching CD."""
    if not UUID_RE.fullmatch(release_id) or not UUID_RE.fullmatch(group):
        return None
    data = _lookup(f"https://musicbrainz.org/ws/2/release/{release_id}", {
        "inc": "artists media recordings artist-credits release-groups url-rels isrcs",
        "fmt": "json",
    })
    try:
        if not data or data["id"] != release_id or data["release-group"]["id"] != group:
            return None
        artist = _credit(data)
        tracks = []
        for disc, medium in enumerate(data["media"], 1):
            rows = medium["tracks"]
            if (medium["position"] != disc or not rows
                    or medium["track-count"] != len(rows) or medium.get("track-offset")):
                return None
            for position, row in enumerate(rows, 1):
                rec = row["recording"]
                title = (row.get("title") or rec.get("title") or "").strip()
                credit = _credit(row) or _credit(rec) or artist
                if (row["position"] != position or not title or not credit
                        or not UUID_RE.fullmatch(rec["id"])):
                    return None
                tracks.append(Track(
                    disc, position, len(tracks) + 1, title, credit,
                    int(row.get("length") or rec.get("length") or 0) / 1000,
                    rec["id"], row.get("id") or "", tuple(rec.get("isrcs") or [])))
        if (not tracks or not artist or not data["title"]
                or data.get("media-count", len(data["media"])) != len(data["media"])
                or data.get("track-count", len(tracks)) != len(tracks)):
            return None
        edition = Edition(release_id, group, artist, data["title"], tuple(tracks))
    except (AttributeError, KeyError, TypeError, ValueError):
        return None
    try:
        return _deezer(edition, data)
    except (AttributeError, KeyError, TypeError, ValueError):
        return edition  # unusable second source, intact MB release


@dataclass
class Inventory:
    album: Album | None
    missing: list[Track]
    gaps: list[Track]  # empty positions only, never overwrite a conflicting row
    found: int

    @property
    def status(self):
        if not self.missing:
            return "done"
        return "partial" if self.found else "error"


def albums(lib, release_id):
    return list(lib.albums(StringQuery("mb_albumid", release_id)))


def _same_recording(item, track):
    if item.mb_trackid and item.mb_trackid != track.recording:
        return False
    isrcs = set((item.isrc or "").split(";")) - {""}
    if isrcs and track.isrcs and isrcs.isdisjoint(track.isrcs):
        return False
    if (track.release_track and item.mb_releasetrackid
            and item.mb_releasetrackid not in (track.release_track, track.recording)):
        return False
    return bool(item.mb_trackid
                or (track.release_track and item.mb_releasetrackid == track.release_track)
                or isrcs.intersection(track.isrcs))


def inventory(lib, edition: Edition) -> Inventory | None:
    """Never union ambiguous album rows or count a file twice. In particular
    a singleton, another release in this group and a dead row are no proof."""
    matches = albums(lib, edition.release)
    if len(matches) > 1:
        return None
    if not matches:
        return Inventory(None, list(edition.tracks), [], 0)
    album = matches[0]
    if album.mb_releasegroupid and album.mb_releasegroupid != edition.group:
        return None
    files = LibraryFiles(lib)
    by_position = {(t.disc, t.position): t for t in edition.tracks}
    by_index = {(t.disc, t.index): t for t in edition.tracks}
    found, occupied, seen = set(), set(), set()
    uncertain = set()
    for item in album.items():
        slot = (item.disc, item.track)
        track = by_position.get(slot)
        # A continuous number is unambiguous beyond this disc's length,
        # or when the track total explicitly describes the entire set.
        if not track or item.tracktotal == len(edition.tracks):
            track = by_index.get(slot, track)
        same = track and _same_recording(item, track)
        if not same:
            # A recording at the wrong/unknown position is not coverage,
            # but re-acquiring it could create a second copy.
            uncertain.add(item.mb_trackid)
        if not track:
            continue
        occupied.add(track)
        if ((item.mb_albumid and item.mb_albumid != edition.release)
                or (item.mb_releasegroupid and item.mb_releasegroupid != edition.group)
                or not same):
            continue
        identity = files.identity(item)
        if identity is not None and identity not in seen and track not in found:
            found.add(track)
            seen.add(identity)
    return Inventory(album, [t for t in edition.tracks if t not in found],
                     [t for t in edition.tracks
                      if t not in occupied and t.recording not in uncertain], len(found))


def check_and_fill(lib, edition, send):
    """Caller owns the ingest lock. Only a proven partial album qualifies
    for one bounded retry pass, never an empty or ambiguous edition."""
    from . import album_gaps

    check = inventory(lib, edition)
    if check is None:
        return "unverified", ["Album ungeprüft", "Edition in beets nicht eindeutig."], {}
    attempts = []
    total = len(edition.tracks)
    if check.found and check.gaps:
        send(f"🔎 {check.found}/{total} im Bestand. "
             f"Suche {len(check.gaps)} fehlende Aufnahme(n).")
        attempts = album_gaps.fill(lib, edition, check)
        check = inventory(lib, edition)
        if check is None:
            return "unverified", ["Album ungeprüft", "Edition nicht mehr eindeutig."], {}
    heading = {"done": "Album vollständig", "partial": "Album teilweise vorhanden",
               "error": "Album fehlgeschlagen"}[check.status]
    lines = [f"{heading} · {check.found}/{total} im Bestand"]
    if check.missing:
        names = ", ".join(t.label for t in check.missing[:6])[:380]
        lines.append(f"Fehlend oder nicht bestätigt ({len(check.missing)}) — {names}")
    if attempts:
        lines.append(f"{len(attempts)} Position(en) einzeln gesucht.")
        for attempt in attempts:
            if attempt.get("fallback"):
                lines.append(f"⚠️ {attempt['track']} mit {attempt['kbps']} kbit/s ergänzt.")
    return check.status, lines, {
        "reference": edition.source, "total": total, "found": check.found,
        "missing": [t.label for t in check.missing], "retries": attempts,
    }
