"""15.3: publish verified daily tips after ingest, independently of acquisition."""

from collections import defaultdict
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3

from . import engine, paths, playlists, plex, quality, scan, tips
from .tip_tracks import Track, _edition_match, matches, norm, primary

TITLE = "Meine täglichen Musiktipps"


def _issues():
    with closing(sqlite3.connect(tips.REMOTE.as_uri() + "?mode=ro", uri=True)) as db:
        return db.execute("""
            SELECT day,slot,tracks FROM tip_tracklists JOIN tip_days USING(day)
            WHERE EXISTS (SELECT 1 FROM checks WHERE checks.day=tip_days.day
                          AND origin='pi' AND result='ok' AND added=0)
            ORDER BY day DESC,slot
        """).fetchall()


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


def _build(lib, rows, root, excluded):
    tracks = [Track(**entry) for _, _, raw in rows for entry in json.loads(raw)]
    artists = {norm(primary(t.artist)) for t in tracks}
    index = defaultdict(list)
    # One narrow pass over the snapshot. Only materialize items by relevant artists.
    for ident, artist in lib._connection().execute("SELECT id, artist FROM items"):
        key = norm(primary(artist or ""))
        if key in artists:
            index[key].append(lib.get_item(ident))

    entries, seen, files = [], set(), set()
    for track in tracks:
        key = _identity(track.artist, track.title)
        if key in seen:
            continue
        choices = []
        for item in index[norm(primary(track.artist))]:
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
        entries.append(dict(item_id=best.id, dest=dest, stamp=_stamp(dest),
                            artist=" ".join(best.artist.splitlines()),
                            title=" ".join(best.title.splitlines())))
    return entries


def _entries(rows, m3u):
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
    if m3u.is_symlink() or (m3u.exists() and old.get("m3u") != str(m3u)):
        raise ValueError("unmanaged M3U")
    token = playlists.library_token()
    source = hashlib.sha256(json.dumps(rows).encode()).hexdigest()
    if (token and old.get("library") == token and old.get("source") == source
            and all(_safe(t["dest"], root, excluded) and _stamp(t["dest"]) == t.get("stamp")
                    for t in old["tracks"])):
        return old["tracks"]
    with engine.library_snapshot(temp_dir="/dev/shm") as lib:
        tracks = _build(lib, rows, root, excluded)
    data = dict(library=token, source=source, m3u=str(m3u), tracks=tracks)
    tmp = cache.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, cache)
    return tracks


def _remote(cfg, m3u):
    pl = plex._find_uploaded_playlist(cfg, str(m3u), unique_title=TITLE)
    if not pl:
        return None, []
    if not pl["id"]:
        raise ValueError("missing playlist id")
    return pl, plex._playlist_parts(cfg, pl["id"])


def _equal(pl, parts, expected):
    return (pl and pl["title"] == TITLE and pl["leaf_count"] == len(parts) == len(expected)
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
    m3u = Path(playlists.m3u_dir()) / (TITLE + ".m3u")
    entries = _entries(rows, m3u)
    if not entries:
        return
    pl, parts = _remote(cfg, m3u)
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
        playlists.write_m3u(dict(name=TITLE, tracks=ready), str(m3u))
    if _equal(pl, parts, expected):
        return
    ok, _ = plex.upload_playlist(str(m3u), title=TITLE)
    if not ok or not _equal(*_remote(cfg, m3u), expected):
        return "Musiktipps in Plex noch nicht bestätigt, nächster Versuch beim Ingest"
    return f"Plexamp „{TITLE}“ mit {len(ready)} Titeln bestätigt"


def sync_after_ingest():
    try:
        note = sync()
        if note:
            print("ingest:", note)
    except Exception as exc:
        # Keep the ingest result independent of a temporary Plex or inbox failure.
        print("ingest: Musiktipps zurückgestellt", type(exc).__name__)
