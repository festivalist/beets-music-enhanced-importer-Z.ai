"""15.3 / 15.9: publish two listening selections independently of acquisition."""

from collections import defaultdict
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3

from . import engine, paths, playlists, plex, quality, scan, tips, tip_inbox
from .tip_tracks import Track, _edition_match, matches, norm, primary

LEGACY = "Meine täglichen Musiktipps"
ROCK = "Musiktipps – Rock & Metal"
ELECTRONIC = "Musiktipps – Elektronik"

_ROCK = re.compile(r"\b(?:\w*rock|(?:\w*metal)(?:core)?|punk\w*|hardcore|grunge|deathcore)\b")
_ELECTRONIC = re.compile(
    r"\b(?:\w*techno|\w*house|electro\w*|elektro\w*|edm|trance|dubstep|dnb|"
    r"drum (?:and )?bass|breakbeat\w*|electronica|synthwave|ambient|idm|hardstyle|garage)\b")


def _lane(genre):
    value = norm(genre)
    rock, electronic = _ROCK.search(value), _ELECTRONIC.search(value)
    if bool(rock) == bool(electronic):
        return None
    return ROCK if rock else ELECTRONIC


def _issues():
    with closing(sqlite3.connect(tips.REMOTE.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("""
            SELECT day,slot,tracks FROM tip_tracklists JOIN tip_days USING(day)
            WHERE EXISTS (SELECT 1 FROM checks WHERE checks.day=tip_days.day
                          AND origin='pi' AND result='ok' AND added=0)
            ORDER BY day DESC,slot
        """).fetchall()
        issues = {day: tips.read_issue(db, day)["tips"] for day in {r[0] for r in rows}}
        ordered = [(day, issues[day][slot], raw) for day, slot, raw in rows]
    for issue in tip_inbox.issues():
        for tip in issue["tips"]:
            if norm(tip["artist"]) in ("various artists", "va", "various"):
                continue
            song = tip.get("pick") or (tip["title"] if tip["kind"] == "track" else None)
            tracks = [dict(artist=tip["artist"], title=song)] if song else []
            ordered.append((issue["date"], dict(tip, local_day=issue["date"]), json.dumps(tracks)))
    return [(tip, raw) for _, tip, raw in sorted(ordered, key=lambda x: x[0], reverse=True)]


def _identity(artist, title):
    return norm(artist), norm(title)


def _confirmed(item, track):
    if matches(track, dict(artist=item.artist, title=item.title, duration_secs=item.length)):
        return True
    short = re.sub(r"\s+\(Original Mix\)$", "", track.title, flags=re.I)
    return _edition_match(item, track, short)


def _safe(path, root, excluded):
    # Resolve for containment only. The original spelling must match Plex.
    actual = Path(path).resolve()
    return (actual.is_relative_to(root) and not any(actual.is_relative_to(p) for p in excluded)
            and not any(c in path for c in "\r\n") and os.path.isfile(path))


def _stamp(path):
    stat = os.stat(path)
    return [stat.st_size, stat.st_mtime_ns]


def _pick(tip, tracks, items):
    """Choose from evidence, before checking availability. Never fill gaps by position."""
    if len(tracks) == 1:
        return tracks[0]
    if tip.get("pick"):
        wanted = norm(tip["pick"])
        exact = [t for t in tracks if norm(t.title) == wanted]
        candidates = exact or [t for t in tracks if
            norm(re.sub(r"\s+\(Original Mix\)$", "", primary(t.title), flags=re.I)) == wanted]
        return candidates[0] if len(candidates) == 1 else None
    singles = [t for t in tracks if any(
        (getattr(item, "albumtype", "") or "").casefold() == "single" and _confirmed(item, t)
        for item in items)]
    if len(singles) == 1:
        return singles[0]
    featured = [t for t in tracks if t.featured and t.seconds >= 60
                and not re.search(r"\b(intro|outro|interlude|skit|teaser|preview)\b", norm(t.title))]
    return featured[0] if len(featured) == 1 else None


def _build(lib, rows, root, excluded):
    releases = [(tip, [Track(**entry) for entry in json.loads(raw)]) for tip, raw in rows]
    artists = {norm(primary(t.artist)) for _, tracks in releases for t in tracks}
    artists.update(norm(primary(tip["artist"])) for tip, _ in releases)
    index = defaultdict(list)
    # One narrow pass over the snapshot. Only materialize items by relevant artists.
    for ident, artist in lib._connection().execute("SELECT id, artist FROM items"):
        key = norm(primary(artist or ""))
        if key in artists:
            index[key].append(lib.get_item(ident))

    entries, seen, files, albums = [], set(), set(), set()
    for tip, tracks in releases:
        lane = _lane(tip["genre"])
        album = _identity(tip["artist"], tip["title"])
        if not lane or album in albums:
            continue
        if not tracks and tip.get("local_day"):
            names = {i.title for i in index[norm(primary(tip["artist"]))]
                     if i and i.title and _identity(i.artist, i.album or "") == album}
            if len(names) == 1:
                tracks = [Track(tip["artist"], names.pop())]
        if not tracks:
            continue
        items = index[norm(primary(tracks[0].artist))]
        track = _pick(tip, tracks, items)
        if not track:
            continue
        albums.add(album)
        key = _identity(track.artist, track.title)
        if key in seen:
            continue
        choices = []
        for item in items:
            if not item or not item.title or not _confirmed(item, track):
                continue
            path = os.fsdecode(item.path)
            if _safe(path, root, excluded) and scan.readable_file(path):
                choices.append((path, item))
        if not choices:
            continue
        dest, best = max(choices, key=lambda x: (quality.score(x[0]), -x[1].id))
        tag = _identity(best.artist, best.title)
        if tag in seen or dest in files:
            continue
        seen.update((key, tag))
        files.add(dest)
        entries.append(dict(lane=lane, item_id=best.id, dest=dest, stamp=_stamp(dest),
                            artist=" ".join(best.artist.splitlines()),
                            title=" ".join(best.title.splitlines())))
        if tip.get("local_day"):
            entries[-1]["day"] = tip["local_day"]
    return entries


def _entries(rows, targets):
    root = Path(paths.library_root()).resolve()
    excluded = [root / p[:-2] for p in plex.plexignore_patterns()]
    excluded.extend(root / d for d in ("_incoming", "_trash", "_imported-sources", "_playlists"))
    # Keep a separate cache: the generic playlist repath uses fuzzy matching,
    # which is inappropriate for named mixes and unconfirmed recommendations.
    cache = tips.REMOTE.with_name("tips-plex.json")
    try:
        old = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    managed = old.get("targets", {ROCK: old.get("m3u")})
    for title, m3u in targets.items():
        if m3u.is_symlink() or (m3u.exists() and managed.get(title) != str(m3u)):
            raise ValueError("unmanaged M3U")
    token = playlists.library_token()
    source = hashlib.sha256(json.dumps(["curated-v1", rows]).encode()).hexdigest()
    if (token and old.get("library") == token and old.get("source") == source
            and all(_safe(t["dest"], root, excluded) and _stamp(t["dest"]) == t.get("stamp")
                    for t in old["tracks"])):
        return old["tracks"]
    with engine.library_snapshot(temp_dir="/dev/shm") as lib:
        tracks = _build(lib, rows, root, excluded)
    data = dict(library=token, source=source,
                targets={k: str(v) for k, v in targets.items()}, tracks=tracks)
    tmp = cache.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, cache)
    return tracks


def _remote(cfg, m3u, title):
    pl = plex._find_uploaded_playlist(cfg, str(m3u), unique_title=title)
    if not pl:
        return None, []
    if not pl["id"]:
        raise ValueError("missing playlist id")
    return pl, plex._playlist_parts(cfg, pl["id"])


def _equal(pl, parts, expected, title):
    return (pl and pl["title"] == title and pl["leaf_count"] == len(parts) == len(expected)
            and all(path in files for files, path in zip(parts, expected)))


def sync():
    """Called under the ingest lock. Never start searches, imports or scans."""
    if not tips.REMOTE.is_file() or not tips.REMOTE.with_name("tips-enabled").is_file():
        return
    cfg = plex.plex_config()
    if not cfg or not cfg["playlists"]:
        return
    rows = _issues()
    if not rows:
        return
    folder = Path(playlists.m3u_dir())
    # PMS identifies uploaded lists by the source path, even after a rename.
    targets = {ROCK: folder / (LEGACY + ".m3u"), ELECTRONIC: folder / (ELECTRONIC + ".m3u")}
    entries = _entries(rows, targets)
    remote = {title: _remote(cfg, path, title) for title, path in targets.items()}
    notes = []
    for title, m3u in targets.items():
        other = ELECTRONIC if title == ROCK else ROCK
        occupied = set().union(*remote[other][1])
        selected = [t for t in entries if t["lane"] == title and t["dest"] not in occupied]
        if not selected:
            continue
        note = _publish(cfg, m3u, title, selected, *remote[title])
        if note:
            notes.append(note)
            remote[title] = _remote(cfg, m3u, title)
    return " · ".join(notes) or None


def _publish(cfg, m3u, title, entries, pl, parts):
    current = set().union(*parts)
    section = None
    if any(t["dest"] not in current for t in entries):
        section = plex._resolve_section(cfg)
        if not section:
            return "Musiktipps warten auf die Musikbibliothek in Plex"
    ready = [t for t in entries if t["dest"] in current
             or plex._indexed_path(cfg, section[0], t["dest"])]
    if not ready:
        return "Musiktipps warten auf den Plex-Scan"
    expected = [t["dest"] for t in ready]
    local = m3u.read_text(encoding="utf-8").splitlines() if m3u.is_file() else []
    if [line for line in local if line and not line.startswith("#")] != expected:
        playlists.write_m3u(dict(name=title, tracks=ready), str(m3u))
    if _equal(pl, parts, expected, title):
        return
    ok, _ = plex.upload_playlist(str(m3u), title=title)
    if not ok or not _equal(*_remote(cfg, m3u, title), expected, title):
        return "Musiktipps in Plex noch nicht bestätigt, nächster Versuch beim Ingest"
    return f"Plexamp „{title}“ mit {len(ready)} Titeln bestätigt"


def sync_after_ingest():
    try:
        note = sync()
        if (tips.REMOTE.is_file() and tips.REMOTE.with_name("tips-enabled").is_file()
                and (plex.plex_config() or {}).get("playlists")):
            tips.REMOTE.with_name("listening-pulse").touch()
        if note:
            print("ingest:", note)
    except Exception as exc:
        # Keep the ingest result independent of a temporary Plex or inbox failure.
        print("ingest: Musiktipps zurückgestellt", type(exc).__name__)
