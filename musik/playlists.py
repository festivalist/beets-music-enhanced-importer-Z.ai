"""Plex-Playlists aus Fetch-Jobs (`musik fetch` / musik bot).

A downloaded playlist ends up track-by-track in its real album folders —
which is right for the library, but loses the playlist itself. This module
rebuilds it: order and title come from spotDL's `--m3u` sidecar (written
into the job dir before beets moves anything), the final library paths come
from diffing the beets DB around the import chain, and the result is a
plain .m3u with absolute library paths. `musik/plex.py` uploads that file
to the Plex server, which turns it into a normal playlist (visible in
Plexamp like any other).

New YouTube jobs use a recording manifest. Legacy SomeDL jobs use
source metadata and download positions, then file timestamps.

State: one JSON per job under <state_dir>/playlists/, so a later `/asis`
of parked review tracks can fill the missing entries and re-upload.
"""

import difflib
import json
import os
import re
import time

from . import state as state_mod
from .paths import (
    bootstrap,
    incoming_dir,
    library_root,
    musik_config,
    state_dir,
)

EXTINF_RE = re.compile(r"^#EXTINF:\s*(-?\d+)\s*,\s*(.*?)\s*$", re.I)


# --------------------------------------------------------------------------
# entry collection (runs BEFORE the import chain: staging files still exist)
# --------------------------------------------------------------------------

def is_playlist_query(query: str) -> bool:
    """Playlist links only — album/track/artist links should not spawn a
    second copy of an album as a Plex playlist."""
    q = (query or "").lower()
    if "open.spotify.com" in q or "spotify.link" in q:
        return "/playlist/" in q or "/playlist?" in q
    if any(h in q for h in ("youtube.com", "youtu.be")):
        return "list=" in q
    return False


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def _parse_sidecar(path: str) -> list[dict]:
    """Entries from an m3u/m3u8: [{file, artist, title}] in file order.

    spotDL writes `#EXTINF:<dur>,<album-artist> - <title>` followed by the
    file path; plain playlists without EXTINF fall back to parsing the
    basename ('{artists} - {title}.m4a').
    """
    entries: list[dict] = []
    pending_meta: tuple[str, str] | None = None
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                m = EXTINF_RE.match(line)
                if m:
                    meta = m.group(2)
                    if " - " in meta:
                        artist, title = meta.split(" - ", 1)
                        pending_meta = (artist.strip(), title.strip())
                    else:
                        pending_meta = ("", meta.strip())
                    continue
                if line.startswith("#"):
                    continue
                base = os.path.basename(
                    line.replace("\\", "/").rstrip("/"))
                if not base:
                    continue
                artist, title = pending_meta or ("", "")
                if not title and " - " in os.path.splitext(base)[0]:
                    b_artist, b_title = os.path.splitext(base)[0].split(" - ", 1)
                    artist, title = artist or b_artist, b_title
                entries.append({
                    "file": base, "artist": artist, "title": title,
                })
                pending_meta = None
    except OSError:
        return []
    return entries


def _tag_entries(files: list[str]) -> list[dict]:
    """Fallback entries from the staging files' own tags, PRESERVING the
    given order (callers pass download/playlist order). SomeDL jobs tag
    from MusicBrainz, so these are good match keys."""
    from .scan import tag_of

    entries = []
    for f in files:
        try:
            artist = tag_of(f, "albumartist") or tag_of(f, "artist") or ""
            title = tag_of(f, "title") or ""
        except Exception:
            artist, title = "", ""
        entries.append({
            "file": os.path.basename(f),
            "artist": str(artist), "title": str(title),
        })
    return entries


def _ytdlp_fetch(url: str, cookies: str | None) -> dict | None:
    """Flat playlist metadata via yt-dlp (bundled with spotDL). Network
    part, isolated for testability; None on any failure."""
    try:
        from yt_dlp import YoutubeDL
    except ImportError:
        return None
    opts = {
        "quiet": True, "no_warnings": True, "skip_download": True,
        "noplaylist": False, "extract_flat": True,
    }
    if cookies and os.path.isfile(cookies):
        opts["cookiefile"] = cookies
    try:
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as e:
        print(f"playlists: yt-dlp konnte die Playlist nicht lesen "
              f"({str(e)[:120]}) — Reihenfolge-Fallback")
        return None
    return info if info and info.get("_type") == "playlist" else None


def _same_credit(entry: dict, item: dict) -> bool:
    """Keep accents and version suffixes intact."""
    for field in ("artist", "title"):
        value = (entry.get(field) or "").casefold().split()
        if not value or value != (item.get(field) or "").casefold().split():
            return False
    return True


def _download_positions(log_path: str, files: list[str], total: int) -> dict[int, str]:
    """SomeDL may replace video credits with album credits. Trust a
    position only when its successful download names one unique file."""
    names = {}
    for path in files:
        key = _norm(os.path.splitext(os.path.basename(path))[0])
        if key:
            names[key] = path if key not in names else None
    try:
        with open(log_path, encoding="utf-8", errors="replace") as log:
            lines = log.readlines()
    except OSError:
        return {}
    positions = {}
    for i, line in enumerate(lines):
        match = re.match(r"\s*Downloaded successfully:\s+(\d+)/(\d+) (.+)", line)
        if not match or int(match[2]) != total:
            continue
        key = _norm(match[3])
        path = names.get(key)
        if not path and i + 1 < len(lines):  # wrapped console label
            path = names.get(key + _norm(lines[i + 1]))
        if path:
            positions[int(match[1])] = path
    return positions


def _order_from_info(info: dict, files: list[str],
                     tags: dict[str, dict] | None = None,
                     positions: dict[int, str] | None = None) -> tuple[str, list[dict]] | None:
    """(playlist name, entries in true playlist order) from flat yt-dlp
    info. Files are matched to entries by video title — SomeDL names
    files after the video title and retags via MusicBrainz, so basename
    and title tag both work as match keys. Keep identifiable gaps for a
    strict library lookup. Leftover files are appended at the end."""
    yt_entries = [e for e in (info.get("entries") or [])
                  if e and (e.get("title") or "").strip()]
    if not yt_entries:
        return None
    tags = tags if tags is not None else {
        t["file"]: t for t in _tag_entries(files)}
    positions = positions or {}
    reserved = set(positions.values())
    used: set[str] = set()
    ordered: list[dict] = []

    def find(yt_title: str, mode: str) -> str | None:
        nt = _norm(yt_title)
        if not nt:
            return None
        for f in files:
            if f in used or f in reserved:
                continue
            if mode == "name":
                nb = _norm(os.path.splitext(os.path.basename(f))[0])
                if nb and nt == nb:
                    return f
            elif mode == "name-loose":
                nb = _norm(os.path.splitext(os.path.basename(f))[0])
                if nb and (nt in nb or nb in nt):
                    return f
            else:  # tag title (MusicBrainz-corrected)
                tt = _norm((tags.get(os.path.basename(f)) or {}).get("title", ""))
                if tt and (nt == tt or nt in tt or tt in nt):
                    return f
        return None

    for pos, ye in enumerate(yt_entries, 1):
        credit = {"artist": ye.get("channel"), "title": ye["title"]}
        f = positions.get(pos)
        if not f or f in used:
            f = next((path for path in files if path not in used and path not in reserved
                      and _same_credit(credit, tags.get(os.path.basename(path), {}))), None)
        if not f:
            f = (find(ye["title"], "name") or find(ye["title"], "name-loose")
                 or find(ye["title"], "tag"))
        if f is None:
            artist = re.sub(r" - Topic$", "", ye.get("channel") or "").strip()
            title = ye["title"].strip()
            if ye.get("id") and artist and title:
                ordered.append({"file": "youtube:" + ye["id"],
                                "artist": artist, "title": title,
                                "library_only": True})
            continue
        used.add(f)
        te = tags.get(os.path.basename(f)) or {}
        ordered.append({
            "file": os.path.basename(f),
            "artist": (te.get("artist") or ye.get("channel") or ""),
            "title": (te.get("title") or ye["title"]),
        })
    if not ordered:
        return None
    for f in files:  # leftovers: failed matches, retry latecomers
        if f not in used:
            te = tags.get(os.path.basename(f)) or {}
            ordered.append({"file": os.path.basename(f),
                            "artist": te.get("artist", ""),
                            "title": te.get("title", "")})
    name = (info.get("title") or "").strip()
    return name, ordered


def _music_info(playlist_id: str) -> dict | None:
    """Use SomeDL's track list first. Video uploaders can be unrelated
    to the artist, especially on compilations."""
    try:
        from ytmusicapi import YTMusic

        data = YTMusic().get_playlist(playlist_id, limit=None)
        entries = [{"id": t.get("videoId"), "title": t.get("title"),
                    "duration": t.get("duration_seconds"),
                    "album": (t.get("album") or {}).get("name"),
                    "channel": (t.get("artists") or [{}])[0].get("name")}
                   for t in data.get("tracks") or [] if t]
        if entries and data.get("title"):
            return {"title": data["title"], "entries": entries}
    except Exception as exc:
        print(f"playlists: YouTube Music {type(exc).__name__}, versuche yt-dlp")
    return None


def _youtube_order(job) -> tuple[str, list[dict]] | None:
    """Source order via YouTube Music, with yt-dlp as a fallback."""
    m = re.search(r"[?&]list=([\w-]+)", job.query)
    if not m:
        return None
    url = f"https://www.youtube.com/playlist?list={m.group(1)}"
    cookies = None
    try:
        from .fetch import cookie_path, fetch_config

        cookies = cookie_path(fetch_config())
    except Exception:
        pass
    info = _music_info(m.group(1)) or _ytdlp_fetch(url, cookies)
    if info is None:
        return None
    positions = _download_positions(getattr(job, "log_path", ""), job.files,
                                    len(info.get("entries") or []))
    return _order_from_info(info, job.files, positions=positions)


def _spotify_oembed_name(url: str) -> str | None:
    """Public playlist name via Spotify's oEmbed endpoint (no auth).
    Story 2.7: without spotDL's m3u sidecar the only name on hand is the
    job id slug ('spotify-37i9d…') — this resolves the real title before
    the upload. Name only, no track list."""
    try:
        import requests

        r = requests.get(
            "https://open.spotify.com/oembed",
            params={"url": url}, timeout=20,
        )
        if r.status_code != 200:
            return None
        title = ((r.json() or {}).get("title") or "").strip()
        return title or None
    except Exception as e:
        print(f"playlists: Spotify-oEmbed namenlos ({str(e)[:120]}) "
              f"— Job-Label-Fallback")
        return None


SPOTIFY_ID_NAME_RE = re.compile(r"^spotify-[A-Za-z0-9_-]{8,}$")


def _job_label(job_id: str) -> str:
    """Human-ish name from 'fetch-20260921-123001-spotify-bestsongs'."""
    parts = job_id.split("-", 3)
    return (parts[3] if len(parts) > 3 else job_id).strip("-")


def prepare_mg(pl_dir: str) -> tuple[str, dict] | None:
    """Story 2.2: specs for a MusicGrabber playlist staging dir
    (Playlists/<Name>/ with 'Artist - Title' files and optionally MG's
    own m3u). Name and order come from the m3u when MG's 'Create M3U'
    is on; without it the tags in alphabetical order are the best
    available guess. Returns (name, spec) or None when the dir holds no
    audio."""
    from .scan import is_audio

    try:
        names = sorted(os.listdir(pl_dir))
    except OSError:
        return None
    audio = [
        os.path.join(pl_dir, n) for n in names
        if os.path.isfile(os.path.join(pl_dir, n)) and is_audio(n)
    ]
    if not audio:
        return None
    name = os.path.basename(os.path.normpath(pl_dir)) or "MG Playlist"
    entries = None
    for n in names:
        if n.lower().endswith((".m3u", ".m3u8")):
            entries = _parse_sidecar(os.path.join(pl_dir, n))
            if entries:
                break
    if not entries:
        entries = _tag_entries(audio)
    return name, {"name": name, "entries": entries}


def prepare(job) -> list[dict] | None:
    """Collect playlist specs for a fetch job before the import runs.

    Returns [{name, entries:[...]}] or None when the query was no playlist
    (or nothing usable was found). Call build() with the same result after
    the import chain; both never raise — a playlist problem must not be
    able to fail an import.
    """
    try:
        if job.kind == "youtube":
            from . import yt_playlist

            data = yt_playlist.read(job.job_dir)
            if data:
                available = {os.path.basename(f) for f in job.files}
                for entry in data["entries"]:
                    entry["library_only"] = entry["file"] not in available
                return [data]
            if getattr(job, "tool", "") == "yt_playlist":
                return None
        if not job.files and not (job.kind == "youtube" and is_playlist_query(job.query)):
            return None
        specs: list[dict] = []
        for name in sorted(os.listdir(job.job_dir)):
            if name.lower().endswith((".m3u", ".m3u8")):
                entries = _parse_sidecar(os.path.join(job.job_dir, name))
                if entries:
                    specs.append({
                        "name": os.path.splitext(name)[0],
                        "entries": entries,
                    })
        if not specs and not is_playlist_query(job.query):
            # no sidecar and no playlist link: an album/track job must not
            # spawn a Plex playlist (a sidecar alone IS the evidence —
            # spotDL writes it only for playlist links; this also lets
            # pre-marker staging folders resume, Story 2.7)
            return None
        if specs:
            # spotDL writes the sidecar after the FIRST download run;
            # tracks that only succeeded in a retry round are missing from
            # it — append them (own tags) so they still reach the playlist
            mentioned = {e["file"] for s in specs for e in s["entries"]}
            extras = [f for f in job.files
                      if os.path.basename(f) not in mentioned]
            if extras:
                specs[-1]["entries"].extend(_tag_entries(extras))
        else:
            # No sidecar (SomeDL): YouTube jobs get the TRUE playlist name
            # and order from yt-dlp metadata; Spotify jobs resolve at least
            # the true NAME via oEmbed (Story 2.7 — the job id slug would
            # upload as 'spotify-37i9d…'); without that, mtime is the
            # best guess (paced downloads finish in playlist order).
            name = None
            entries = None
            if job.kind == "youtube":
                got = _youtube_order(job)
                if got:
                    name, entries = got
            elif job.kind == "spotify":
                name = _spotify_oembed_name(job.query)
            if entries is None:
                def _mtime(f: str) -> float:
                    try:
                        return os.path.getmtime(f)
                    except OSError:
                        return 0.0
                by_time = sorted(job.files, key=lambda f: (_mtime(f), f))
                entries = _tag_entries(by_time)
            if not entries:
                return None
            specs = [{
                "name": name or _job_label(job.job_id),
                "entries": entries,
            }]
        return specs
    except Exception as e:
        print(f"playlists: prepare failed for {job.job_id}: "
              f"{type(e).__name__}: {e}")
        return None


# --------------------------------------------------------------------------
# item matching (new beets items vs. playlist entries)
# --------------------------------------------------------------------------

def _score(entry: dict, item: dict) -> int:
    """Similarity of a playlist entry to a library item (artist/title only —
    beets may have retagged, so 'Remastered 2011' suffixes must not kill a
    match)."""
    if "video_id" in entry:
        from . import yt_playlist as yt

        if not (yt.VIDEO.fullmatch(entry["video_id"])
                and yt.credits(entry, item.get("artist"), item.get("title"), item.get("album"))
                and yt.close_length(entry, item.get("length"))):
            return 0
        return 3 * yt.evidence(entry, item["path"])
    if entry.get("library_only"):
        return 5 if _same_credit(entry, item) else 0
    e_art = _norm(entry.get("artist"))
    e_tit = _norm(entry.get("title"))
    i_art = _norm(item.get("artist")) or _norm(item.get("albumartist"))
    i_tit = _norm(item.get("title"))
    if not e_tit or not i_tit:
        return 0
    score = 0
    if e_tit == i_tit:
        score += 3
    elif (len(e_tit) >= 6 and i_tit.startswith(e_tit)) or \
            (len(i_tit) >= 6 and e_tit.startswith(i_tit)):
        score += 2
    elif e_tit in i_tit or i_tit in e_tit:
        score += 1
    elif difflib.SequenceMatcher(None, e_tit, i_tit).ratio() >= 0.8:
        score += 1
    if score < 3:
        # Story 2.9: mid-title variants — the playlist source wrote extra
        # words INSIDE the title ('Winter (The Four Seasons) - Techno Mix'
        # vs the retagged '… (Extended Techno Mix)'). A long shared prefix
        # whose leftover tails are compatible (one ends with the other) is
        # the same recording (live match won 18.11.).
        pre = os.path.commonprefix([e_tit, i_tit])
        if len(pre) >= 12:
            e_tail, i_tail = e_tit[len(pre):], i_tit[len(pre):]
            if e_tail and i_tail and \
                    (e_tail.endswith(i_tail) or i_tail.endswith(e_tail)):
                score = 3
    if score < 3 and len(i_tit) >= 4 and \
            e_tit.startswith(i_tit) and e_tit[len(i_tit):].startswith("feat"):
        # Story 2.9: featuring credits — entry 'X (feat. Y)' vs the MB-
        # canonical item 'X' (live case 'Amor (feat. CERES)'). The core
        # title is identical, the rest is a credit, not another song.
        score = 3
    if not e_art or not i_art:
        return score
    if e_art == i_art:
        score += 2
    elif e_art in i_art or i_art in e_art or \
            difflib.SequenceMatcher(None, e_art, i_art).ratio() >= 0.8:
        score += 1
    return score


_PREFIX_LEN = 4


class _ItemIndex:
    """Candidate index for _match_entries (EPIC 14.6). _score can only reach
    the match threshold through (a) a shared title PREFIX — exact, prefix,
    common-prefix and feat rules all need the same first characters — or
    (b) an EXACT artist match — the substring/ratio rules score 1 and need
    the +2 artist bonus. Items by first title characters plus items by
    normalized artist therefore cover every item that could match: the
    greedy result is identical to the full scan (smoke_playlist_index
    differential test), at a fraction of its cost — 42k items cost ~10 s
    per permanently-unmatched entry on the Pi, every cycle."""

    def __init__(self, items: list[dict]):
        self.prefix: dict[str, list[int]] = {}
        self.artist: dict[str, list[int]] = {}
        for i, it in enumerate(items):
            tit = _norm(it.get("title"))
            if not tit:
                continue
            self.prefix.setdefault(tit[:_PREFIX_LEN], []).append(i)
            art = _norm(it.get("artist")) or _norm(it.get("albumartist"))
            if art:
                self.artist.setdefault(art, []).append(i)

    def candidates(self, entry: dict) -> list[int] | None:
        """Ascending item positions that can score >= 3 for entry; None
        means "nothing indexed can be excluded" (short title: scan all)."""
        tit = _norm(entry.get("title"))
        if not tit:
            return []
        if len(tit) < _PREFIX_LEN:
            return None
        hits = set(self.prefix.get(tit[:_PREFIX_LEN], ()))
        art = _norm(entry.get("artist"))
        if art:
            hits.update(self.artist.get(art, ()))
        return sorted(hits)


def _match_entries(entries: list[dict], items: list[dict],
                   index: _ItemIndex | None = None) -> None:
    """Fill entry['dest'] greedily in playlist order; each item is used at
    most once. Unmatched entries keep dest=None (still parked in review,
    failed download, ...). `index` reuses a _ItemIndex built for the same
    `items` list across calls (build() matches several playlists against
    the library); without one it is built here."""
    used: set[int] = set()
    if index is None:
        index = _ItemIndex(items)
    for entry in entries:
        cands = index.candidates(entry)
        if (entry.get("library_only") or "video_id" in entry) and not _norm(entry.get("title")):
            cands = None  # non-Latin titles are absent from the ASCII index
        if cands is None:
            cands = range(len(items))
        best_idx, best_score = -1, 0
        for i in cands:
            if i in used and "video_id" not in entry:
                continue
            s = _score(entry, items[i])
            if s > best_score:
                best_idx, best_score = i, s
        if best_idx >= 0 and best_score >= 3:
            entry["dest"] = items[best_idx]["path"]
            entry["item_id"] = items[best_idx]["id"]
            used.add(best_idx)
        else:
            entry["dest"] = None
            entry.pop("item_id", None)


# --------------------------------------------------------------------------
# beets access (id diff around the import chain)
# --------------------------------------------------------------------------

def _lib():
    from .engine import open_library

    return open_library()


def _file_token(path: str) -> str:
    """mtime_ns:size of one file ("-" when it does not exist)."""
    try:
        st = os.stat(path)
    except OSError:
        return "-"
    return f"{st.st_mtime_ns}:{st.st_size}"


def library_token() -> str | None:
    """State fingerprint of the beets DB FILE: "<mtime:size>|<wal>" — it
    changes with every committed write (importing an item is a write) and
    with nothing else, so callers can decide "library unchanged" WITHOUT
    loading it (the ingest planner paid a 12 s item load per watchlist for
    that answer, EPIC 14). A STRING on purpose: the token travels through
    the playlist-state JSON, and a tuple would come back as a list that
    never compares equal (bench finding 15.12.). None when the DB path is
    unknown; callers must read that as "unknown", never as "unchanged"."""
    try:
        bootstrap()
        from beets import config as beets_config

        path = beets_config["library"].as_filename()
        return f"{_file_token(path)}|{_file_token(path + '-wal')}"
    except Exception:
        return None


# item ids / library rows, each loaded once per DB state (key: the token)
_IDS: dict = {"token": None, "ids": None}
_ITEMS: dict = {"token": None, "items": None}


def _all_ids(lib) -> set[int]:
    """Item ids from ONE SQL statement (0.1 s for 42k rows). The ORM path
    `lib.items()` builds a full Item object per row — 12 s on the Pi for a
    single integer column; it stays as the fallback should the connection
    helper ever disappear from beets."""
    connect = getattr(lib, "_connection", None)
    if connect is not None:
        try:
            return {row[0] for row in connect().execute("select id from items")}
        except Exception as e:
            print(f"playlists: raw id query failed ({type(e).__name__}: "
                  f"{str(e)[:80]}) — ORM fallback")
    return {it.id for it in lib.items()}


def _library_items() -> list[dict]:
    """Every library row as a plain dict (id, path, title, artist,
    albumartist) — cached for the process until the DB file changes. The
    beets ORM load is the expensive part (42k Item objects = 12 s on the
    Pi), so it is shared by every caller in a run and only paid when
    something is actually matched; the per-file existence check stays
    with _items_since (a file can vanish at any time)."""
    tok = library_token()
    if (tok is not None and _ITEMS["token"] == tok
            and _ITEMS["items"] is not None):
        return _ITEMS["items"]
    items = [{"id": it.id, "path": os.fsdecode(it.path),
              "title": it.title or "", "artist": it.artist or "",
              "length": getattr(it, "length", 0), "album": getattr(it, "album", ""),
              "albumartist": it.albumartist or ""} for it in _lib().items()]
    _ITEMS["items"], _ITEMS["token"] = items, tok
    return items


def snapshot_ids() -> set[int] | None:
    """Item ids currently in the beets DB (None when beets is unusable).
    A fresh copy per call — cached per DB state like _library_items, but
    without ever loading the rows (EPIC 14: the ingest run takes this
    snapshot even when it imports nothing)."""
    try:
        bootstrap()
        tok = library_token()
        if tok is None or _IDS["token"] != tok or _IDS["ids"] is None:
            _IDS["ids"], _IDS["token"] = _all_ids(_lib()), tok
        return set(_IDS["ids"])
    except Exception as e:
        print(f"playlists: beets snapshot failed: {type(e).__name__}: {e}")
        return None


def _items_since(ids_before: set[int] | None) -> list[dict]:
    """Library items added after the snapshot: [{id, path, title, artist,
    albumartist}]. With ids_before=None the whole library is returned (used
    by rebuild to fill gaps after a later /asis). Items whose file is gone
    (stale rows with dead staging paths) never match: an m3u entry pointing
    at a missing file is worthless in Plex (KK-GOTCHA 16.11. — Titel-
    Fallback-Matches landeten auf toten Rows). The existence check runs
    per call on the cached rows, not once at load time."""
    out = []
    for it in _library_items():
        if ids_before is not None and it["id"] in ids_before:
            continue
        if not os.path.isfile(it["path"]):
            continue
        out.append(it)
    return out


# --------------------------------------------------------------------------
# state + m3u files
# --------------------------------------------------------------------------

def _playlists_state_dir() -> str:
    d = os.path.join(state_dir(), "playlists")
    os.makedirs(d, exist_ok=True)
    return d


def m3u_dir() -> str:
    """Where the Plex-readable .m3u files live. Default: a _playlists folder
    inside the music library root (PMS is guaranteed to read there; the bot
    and PMS run on the same host)."""
    cfg = (musik_config().get("plex") or {})
    d = (cfg.get("playlist_dir") or "").strip() \
        or os.path.join(library_root(), "_playlists")
    os.makedirs(d, exist_ok=True)
    return d


def _safe_filename(name: str) -> str:
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", (name or "").strip())
    s = re.sub(r"\s+", " ", s).strip(" .")
    return (s or "playlist")[:80]


def _state_path(pl_or_id) -> str:
    if isinstance(pl_or_id, dict):
        ident = pl_or_id.get("state_file") or pl_or_id["job_id"]
    else:
        ident = pl_or_id
    return os.path.join(_playlists_state_dir(), f"{ident}.json")


def _load_state(job_id: str) -> dict | None:
    p = _state_path(job_id)
    if os.path.isfile(p):
        try:
            with open(p, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None
    return None


def _save_state(pl: dict) -> None:
    pl["updated"] = time.time()
    p = _state_path(pl)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(pl, fh, indent=1, ensure_ascii=False)
    os.replace(tmp, p)


def write_m3u(pl: dict, path: str | None = None) -> str:
    """(Re)write the .m3u for a playlist state; returns its path.

    An explicit path (or a path carried over from a previous state in
    build()) wins over the name-derived one: Plex replaces a playlist by
    m3u FILE path, so a rename must keep writing the same file — a new
    filename would spawn a second playlist instead (Story 2.7,
    'Umbenennung idempotent')."""
    path = path or pl.get("m3u") \
        or os.path.join(m3u_dir(), _safe_filename(pl["name"]) + ".m3u")
    lines = ["#EXTM3U"]
    for t in pl["tracks"]:
        if not t.get("dest"):
            continue
        lines.append(f"#EXTINF:-1,{t.get('artist', '')} - {t.get('title', '')}")
        lines.append(t["dest"])
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    pl["m3u"] = path
    return path


# --------------------------------------------------------------------------
# public API (used by fetch/bot/cli)
# --------------------------------------------------------------------------

def build(job, specs: list[dict] | None, ids_before: set[int] | None) -> list[dict]:
    """After the import chain: map entries to final paths, write state+m3u.
    Returns the playlist states (also stored on job.playlists)."""
    if not specs:
        return []
    states: list[dict] = []
    try:
        new_items = _items_since(ids_before) if ids_before is not None else []
        # 1) freshly imported items (exact-ish), 2) the rest of the
        # library — a playlist track that was discarded as a duplicate
        # of an existing copy should reference that copy. Loaded + indexed
        # once for ALL specs (EPIC 14.6: per spec cost two full library
        # loads + an unindexed match per spec)
        lib_items = _items_since(None)
        new_index = _ItemIndex(new_items)
        lib_index = _ItemIndex(lib_items)
        for spec in specs:
            # one job usually yields one playlist; several sidecars get
            # one state file each (plain job_id would overwrite)
            sf = job.job_id if len(specs) == 1 else (
                f"{job.job_id}--{_safe_filename(spec['name'])}")
            # keep earlier matches (item_id) stable across rebuilds; keep
            # the m3u file path stable even across RENAMES — Plex replaces
            # a playlist by file path, a new filename would spawn a second
            # playlist (Story 2.7, 'Umbenennung idempotent')
            prev = None
            prev_m3u = None
            old = _load_state(sf)
            if old:
                if old.get("name") == spec["name"]:
                    prev = {t["file"]: t for t in old.get("tracks", [])}
                prev_m3u = old.get("m3u")
            tracks = []
            for e in spec["entries"]:
                t = dict(e)
                if "video_id" not in e and prev and prev.get(e["file"], {}).get("dest"):
                    t["dest"] = prev[e["file"]]["dest"]
                    t["item_id"] = prev[e["file"]].get("item_id")
                tracks.append(t)
            _match_entries([t for t in tracks if not t.get("dest")],
                           new_items, new_index)
            _match_entries([t for t in tracks if not t.get("dest")],
                           lib_items, lib_index)
            pl = {
                "job_id": job.job_id,
                "job_dir": job.job_dir,
                "state_file": sf,
                "name": spec["name"],
                "query": job.query,
                "created": time.time(),
                "tracks": tracks,
                # steady-state markers (13.5, token since 14.5) — the
                # watchlist planner skips the rebuild when the match count
                # AND the library state this build saw are unchanged
                "matched": sum(1 for t in tracks if t.get("dest")),
                "lib_token": library_token(),
            }
            if not pl["matched"] and any(t.get("library_only") or "video_id" in t for t in tracks):
                continue  # never replace an existing m3u with an empty file
            write_m3u(pl, prev_m3u)
            _save_state(pl)
            states.append(pl)
    except Exception as e:
        print(f"playlists: build failed for {job.job_id}: "
              f"{type(e).__name__}: {e}")
    return states


def summarize(pl: dict) -> str:
    total = len(pl.get("tracks", []))
    have = sum(1 for t in pl.get("tracks", []) if t.get("dest"))
    line = f"Playlist „{pl['name']}“: {have}/{total} Track(s) zugeordnet"
    if have < total:
        missing = [t.get("title") or t.get("file")
                   for t in pl.get("tracks", []) if not t.get("dest")]
        line += (" — fehlend: " + "; ".join(missing[:3])
                 + (" …" if len(missing) > 3 else ""))
    return line


def _resolve_upload_name(pl: dict) -> str | None:
    """True name for a state still carrying a 'spotify-<id>' label (old
    states built before the oEmbed fallback, or a leaked job-id slug).
    Story 2.7: resolve ONCE from the query, rename the state + m3u in
    place (same file path → Plex re-upload REPLACES, see write_m3u), so
    repeated uploads stay idempotent. None = nothing to fix."""
    name = pl.get("name") or ""
    if not SPOTIFY_ID_NAME_RE.match(name):
        return None
    if not (pl.get("query") or "").strip().lower().startswith(
            ("http://open.spotify.com", "https://open.spotify.com",
             "http://spotify.link", "https://spotify.link")):
        return None
    real = _spotify_oembed_name(pl["query"])
    if not real or real == name:
        return None
    pl["name"] = real
    if pl.get("m3u"):
        write_m3u(pl, pl["m3u"])
        _save_state(pl)
    return real


def upload(states: list[dict]) -> list[str]:
    """Upload playlist states to Plex (after a library refresh). Returns
    message lines; empty when Plex is not configured or nothing to do."""
    from . import plex as plex_mod

    msgs: list[str] = []
    for pl in states:
        if not pl.get("m3u"):
            continue
        verified = [t for t in pl.get("tracks", []) if "video_id" in t and t.get("dest")]
        if verified:
            from . import yt_playlist as yt
            if any(not yt.valid_file(t, t["dest"]) for t in verified):
                pl["upload_failed"] = True
                msgs.append("⚠️ Playlist zurückgestellt: Aufnahme stimmt nicht mit YouTube überein.")
                continue
            write_m3u(pl)
        title = pl.get("name")
        real = _resolve_upload_name(pl)
        if real:
            msgs.append(f"🎵 Playlist umbenannt: „{title}“ → „{real}“")
            title = real
        ok, note = plex_mod.upload_playlist(pl["m3u"], title=title)
        pl.pop("upload_failed", None)
        if ok:
            msgs.append(f"🎵 {note}")
            pl["plex"] = {"uploaded": time.time(), "message": note}
            _save_state(pl)
        elif note:  # configured but failed
            pl["upload_failed"] = True
            msgs.append(f"⚠️ {note}")
    return msgs


def state_for_job(job_id: str) -> list[dict]:
    """Playlist states belonging to one fetch job id (exact match or the
    multi-sidecar '<job_id>--<name>' variants). Used by the resume path
    (Story 2.7) to re-upload a playlist whose staging folder is gone."""
    job_id = (job_id or "").strip()
    if not job_id:
        return []
    out = []
    for pl in all_states():
        if pl.get("job_id") == job_id or \
                (pl.get("job_id") or "").startswith(f"{job_id}--"):
            out.append(pl)
    return out


def find_by_name(name: str) -> list[dict]:
    """Playlist states whose name (or m3u filename) matches, for the
    manual `musik plex --playlist` retry."""
    name_l = (name or "").strip().lower()
    out = []
    try:
        for f in sorted(os.listdir(_playlists_state_dir())):
            if not f.endswith(".json"):
                continue
            pl = _load_state(f[:-5])
            if pl and (pl.get("name", "").lower() == name_l or
                       _safe_filename(pl.get("name", "")).lower() == name_l):
                out.append(pl)
    except OSError:
        pass
    return out


def all_states() -> list[dict]:
    out = []
    try:
        for f in sorted(os.listdir(_playlists_state_dir())):
            if f.endswith(".json"):
                pl = _load_state(f[:-5])
                if pl:
                    out.append(pl)
    except OSError:
        pass
    return out


def rebuild(unit_paths: list[str]) -> list[dict]:
    """Re-resolve playlist entries whose tracks appeared later (typically a
    /asis import of parked review units). Returns the touched states; a
    state belongs to the job dir its unit paths live under."""
    roots = [state_mod.norm_key(p) for p in unit_paths if p]
    out: list[dict] = []
    try:
        for name in sorted(os.listdir(_playlists_state_dir())):
            if not name.endswith(".json"):
                continue
            pl = _load_state(name[:-5])
            if not pl:
                continue
            # unit paths live inside the job dir (old states carry only
            # the job id = basename under the incoming root)
            job_root = state_mod.norm_key(
                pl.get("job_dir")
                or os.path.join(incoming_dir(), pl.get("job_id", "")))
            if not any(state_mod.path_under(r, job_root)
                       for r in roots):
                continue
            if all(t.get("dest") for t in pl.get("tracks", [])):
                continue  # nothing to fill
            _match_entries(
                [t for t in pl["tracks"] if not t.get("dest")],
                _items_since(None),
            )
            write_m3u(pl)
            _save_state(pl)
            out.append(pl)
    except Exception as e:
        print(f"playlists: rebuild failed: {type(e).__name__}: {e}")
    return out


def repath() -> list[dict]:
    """Re-resolve playlist entries whose dest FILE vanished (Story 2.8):
    quality upgrades replace library files (singleton dedup 2.3/2.8,
    dedupe --apply, manual trash) and the old m3u paths age — entries
    keep artist/title, drop the dead dest and re-match against the
    library. Touched states get their m3u rewritten (same file path, so
    a Plex re-upload replaces). Returns the touched states; the caller
    uploads them after its Plex refresh. A track with no surviving
    library copy stays unmatched (m3u entry dropped until it returns)."""
    touched: list[dict] = []
    try:
        for pl in all_states():
            dead = [t for t in pl.get("tracks", [])
                    if t.get("dest") and not os.path.isfile(t["dest"])]
            if not dead:
                continue
            for t in dead:
                t.pop("item_id", None)
                t["dest"] = None
            _match_entries(dead, _items_since(None))
            write_m3u(pl)
            _save_state(pl)
            touched.append(pl)
            print(f"playlists: repath „{pl.get('name')}“: "
                  f"{len(dead)} veraltete Pfad-Einträge neu aufgelöst")
    except Exception as e:
        print(f"playlists: repath failed: {type(e).__name__}: {e}")
    return touched
