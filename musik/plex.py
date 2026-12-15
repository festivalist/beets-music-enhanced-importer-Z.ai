"""Plex Media Server integration: library refresh + playlist upload +
section audit (sections must not enclose the library, EPIC 14.7).

Config (config.yaml, under the `musik:` section):

    plex:
        url: http://plexpi:32400     # PMS base url
        token: XXX                   # X-Plex-Token
        section: Musik               # library name (optional; first music
                                     # section is used when omitted)
        playlists: true              # upload job playlists as m3u (default)
        playlist_attempts: 5         # upload retries while PMS scans tracks
        playlist_wait: 10            # seconds between retries
        # playlist_dir: D:\\plex-playlists  # default: <library>/_playlists

Everything here is best-effort: refresh/upload failures never fail an
import.
"""

import os
import time
import xml.etree.ElementTree as ET

import requests

from .paths import bootstrap, musik_config

TIMEOUT = 20
_CLIENT_ID = "musik-bot-import"


def _headers(cfg: dict) -> dict:
    # newer PMS builds (1.4x) reject API writes without a client identifier
    return {
        "X-Plex-Token": cfg["token"],
        "X-Plex-Client-Identifier": _CLIENT_ID,
    }


def _num(cfg: dict, key: str, default, cast):
    """Config knob with a numeric fallback — a malformed value disables
    the knob, not the whole integration."""
    try:
        return cast(cfg.get(key, default))
    except (TypeError, ValueError):
        return default


def plex_config() -> dict | None:
    """Configured plex section or None (integration disabled)."""
    cfg = (musik_config().get("plex") or {})
    url = (cfg.get("url") or "").strip().rstrip("/")
    token = (cfg.get("token") or "").strip()
    if not url or not token:
        return None
    return {
        "url": url,
        "token": token,
        "section": (cfg.get("section") or "").strip(),
        "playlists": cfg.get("playlists", True),
        "playlist_attempts": _num(cfg, "playlist_attempts", 5, int),
        "playlist_wait": _num(cfg, "playlist_wait", 10.0, float),
        # 13.1: defer the library scan while someone is listening — the
        # scan competes with the stream for the same disk/CPU (Pi)
        "scan_defer_max": _num(cfg, "scan_defer_max", 600.0, float),
        "scan_defer_poll": _num(cfg, "scan_defer_poll", 20.0, float),
    }


def _parse_sections(xml_text: str) -> list[dict]:
    """Every library section of a /library/sections answer:
    {id, title, type, locations}."""
    root = ET.fromstring(xml_text)
    out = []
    for d in root.iter("Directory"):
        # PMS builds differ: older carry a plain numeric `id`, newer put
        # the id in `key` — either as the section path
        # ("/library/sections/3") or as the bare number ("3")
        sid = (d.get("id") or "").strip()
        if not sid:
            sid = (d.get("key") or "").rstrip("/").rsplit("/", 1)[-1].strip()
        entry = {"id": sid, "title": d.get("title", ""),
                 "type": d.get("type", ""),
                 "locations": [loc.get("path", "") for loc in d.findall("Location")]}
        if not sid:
            entry["raw"] = " ".join(
                f"{k}={v}" for k, v in sorted(d.attrib.items()))[:200]
        out.append(entry)
    return out


def all_sections(cfg: dict, timeout: float = TIMEOUT) -> list[dict]:
    """All library sections the server exposes (read-only API call)."""
    r = requests.get(
        f"{cfg['url']}/library/sections",
        headers=_headers(cfg),
        timeout=timeout,
    )
    r.raise_for_status()
    return _parse_sections(r.text)


def _sections(cfg: dict) -> list[dict]:
    """Music libraries only — the refresh/upload targets."""
    return [s for s in all_sections(cfg) if s["type"] == "artist"]  # music libraries


def _same_dir(a: str, b: str) -> bool:
    """Same directory — by identity (device + inode), so symlinks AND
    bind mounts resolve; lexically when a path does not exist."""
    try:
        sa, sb = os.stat(a), os.stat(b)
    except OSError:
        return os.path.normcase(os.path.abspath(a)) == \
            os.path.normcase(os.path.abspath(b))
    return (sa.st_dev, sa.st_ino) == (sb.st_dev, sb.st_ino)


def _encloses(child: str, parent: str) -> bool:
    """child is parent itself or lies inside it. Symlinks are resolved
    first — the library root is commonly a link to the disk path Plex
    lists, and walking up the LINK'S path would end in `/mnt` — then the
    ancestors are compared by directory identity, so bind mounts count."""
    p = os.path.realpath(child)
    parent = os.path.realpath(parent)
    while True:
        if _same_dir(p, parent):
            return True
        up = os.path.dirname(p)
        if up == p:
            return False
        p = up


def overlapping_sections(sections: list[dict],
                         library_root: str) -> list[dict]:
    """Sections whose location encloses the music library (EPIC 14.7, the
    Plex side of the performance audit). A non-music section over the
    library root makes ITS scanner walk the whole music tree on every
    scheduled scan and on every beets-DB write it sees — permanent CPU
    and log load (live case 15.12.: the movie library rooted at the whole
    disk). A music section above the library root also indexes the
    staging and trash trees. Returns [{section, type, location, reason}]
    — report only; the fix is a library edit in Plex Web, never something
    this tool does."""
    out = []
    for sec in sections:
        for loc in sec.get("locations") or []:
            if not loc or not _encloses(library_root, loc):
                continue
            finding = {"section": sec.get("title") or sec.get("id") or "?",
                       "type": sec.get("type") or "?", "location": loc}
            if sec.get("type") == "artist":
                if _same_dir(loc, library_root):
                    continue  # the library root IS the intended location
                finding["reason"] = ("music section above the library root — "
                                     "it also indexes _incoming and _trash")
            else:
                finding["reason"] = ("encloses the library — its scanner walks "
                                     "the whole music tree on every scan")
            out.append(finding)
    return out


def _resolve_section(cfg: dict) -> tuple[str, str] | None:
    """(section id, title) — by configured name, else the first music one."""
    sections = _sections(cfg)
    for sec in sections:
        if not sec["id"]:
            continue  # unresolvable -> cannot be refreshed
        if cfg["section"] and sec["title"].lower() == cfg["section"].lower():
            return sec["id"], sec["title"]
    if not cfg["section"]:
        for sec in sections:
            if sec["id"]:
                return sec["id"], sec["title"]
    return None


def _session_count(cfg: dict) -> int | None:
    """Active playback sessions, or None when the API is unavailable
    (fail-open: an unanswerable state must not block the scan forever)."""
    try:
        r = requests.get(
            f"{cfg['url']}/status/sessions",
            headers=_headers(cfg),
            timeout=TIMEOUT,
        )
        if r.status_code != 200:
            return None
        return int(ET.fromstring(r.text).get("size", "0") or 0)
    except (requests.RequestException, ET.ParseError, ValueError):
        return None


def _wait_for_playback_gap(cfg: dict) -> str:
    """Block until no playback session is active (poll), or until
    scan_defer_max is spent. Returns "" when a gap was found, else a
    skip message (the next ingest run re-triggers the scan)."""
    deadline = time.monotonic() + max(0.0, cfg["scan_defer_max"])
    sessions = 0
    while True:
        n = _session_count(cfg)
        if n is None or n == 0:
            return ""
        sessions = n
        if time.monotonic() >= deadline:
            break
        time.sleep(cfg["scan_defer_poll"])
    return (f"Plex-Scan übersprungen: {sessions} aktive Playback-Session(s) — "
            "Scan wird beim nächsten Ingest nachgeholt")


def refresh_library() -> tuple[bool, str]:
    """Ask Plex to rescan the music library. Returns (ok, message)."""
    bootstrap()
    cfg = plex_config()
    if not cfg:
        return False, ""  # not configured -> caller stays silent
    try:
        sec = _resolve_section(cfg)
        if not sec:
            parts = []
            for s in _sections(cfg):
                if s["id"]:
                    parts.append(f"{s['title']} (id {s['id']})")
                else:
                    parts.append(f"{s['title']} — ohne id! Attribute: {s.get('raw', '')}")
            return False, ("Plex: keine nutzbare Musik-Section gefunden "
                           f"(vorhanden: {'; '.join(parts) or 'none'})")
        skip = _wait_for_playback_gap(cfg)
        if skip:
            return True, skip  # bewusster Skip, kein Fehler
        r = requests.post(
            f"{cfg['url']}/library/sections/{sec[0]}/refresh",
            headers=_headers(cfg),
            timeout=TIMEOUT,
        )
        if r.status_code == 200:
            return True, f"Plex-Scan der Section „{sec[1]}“ (id {sec[0]}) angestoßen"
        body = (r.text or "").strip()[:150]
        return False, (f"Plex-Scan fehlgeschlagen (Section „{sec[1]}“ id={sec[0]}, "
                       f"HTTP {r.status_code}" + (f": {body}" if body else "") + ")")
    except (requests.RequestException, ET.ParseError, ValueError) as e:
        return False, f"Plex nicht erreichbar / unerwartete Antwort: {str(e)[:120]}"


# --------------------------------------------------------------------------
# playlist upload (m3u -> server-side playlist, shows up in Plexamp)
# --------------------------------------------------------------------------

def _find_uploaded_playlist(cfg: dict, m3u_path: str) -> dict | None:
    """The playlist PMS created from our m3u. Imported playlists carry the
    source file path in their guid (same trick python-plexapi uses); slash
    style may differ between PMS platforms, so both sides are normalized."""
    r = requests.get(
        f"{cfg['url']}/playlists",
        headers=_headers(cfg),
        params={"playlistType": "audio"},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    suffix = os.path.abspath(m3u_path).replace("\\", "/").lower()
    for pl in ET.fromstring(r.text).iter("Playlist"):
        guid = (pl.get("guid") or "").replace("\\", "/").lower()
        if guid.endswith(suffix):
            return {
                "id": pl.get("ratingKey", ""),
                "title": pl.get("title", ""),
                "leaf_count": int(pl.get("leafCount", "0") or 0),
            }
    return None


def _rename_playlist(cfg: dict, playlist_id: str, title: str) -> bool:
    r = requests.put(
        f"{cfg['url']}/playlists/{playlist_id}",
        headers=_headers(cfg),
        params={"title": title},
        timeout=TIMEOUT,
    )
    return r.status_code == 200


def upload_playlist(m3u_path: str, title: str | None = None) -> tuple[bool, str]:
    """Import an m3u file server-side (POST /playlists/upload — the same
    endpoint python-plexapi's m3ufilepath uses).

    PMS matches entries by file path against the scanned library, so this
    runs after a library refresh and retries while the scan catches up: a
    re-upload of the same file REPLACES the playlist (idempotent). The
    playlist is renamed to `title` (without that, its name would be the
    m3u filename). Returns (ok, message).
    """
    bootstrap()
    cfg = plex_config()
    if not cfg or not cfg.get("playlists", True):
        return False, ""  # not configured / disabled -> caller stays silent
    m3u_path = os.path.abspath(m3u_path)
    if not os.path.isfile(m3u_path):
        return False, f"Plex-Playlist: Datei fehlt: {m3u_path}"
    name = title or os.path.splitext(os.path.basename(m3u_path))[0]
    try:
        sec = _resolve_section(cfg)
        if not sec:
            return False, "Plex-Playlist: keine nutzbare Musik-Section gefunden"
        last_err = ""
        for attempt in range(max(1, cfg["playlist_attempts"])):
            if attempt:
                time.sleep(cfg["playlist_wait"])
            r = requests.post(
                f"{cfg['url']}/playlists/upload",
                headers=_headers(cfg),
                params={"sectionID": sec[0], "path": m3u_path},
                timeout=TIMEOUT,
            )
            if r.status_code != 200:
                body = (r.text or "").strip()[:150]
                last_err = (f"HTTP {r.status_code}"
                            + (f": {body}" if body else ""))
                continue
            pl = _find_uploaded_playlist(cfg, m3u_path)
            if pl is None:
                last_err = "Playlist wurde nicht erzeugt"
                continue
            if pl["leaf_count"] > 0:
                if name and pl["title"] != name:
                    _rename_playlist(cfg, pl["id"], name)
                return True, (f"Plex-Playlist „{name}“: {pl['leaf_count']}"
                              f" Track(s) in Plexamp verfügbar")
            # tracks not scanned yet — replacing on the next round
            last_err = "0 Tracks (Plex hat die neuen Dateien noch nicht gescannt)"
        hint = " — später erneut: musik plex --playlist " \
               f"\"{os.path.splitext(os.path.basename(m3u_path))[0]}\""
        return False, f"Plex-Playlist-Import fehlgeschlagen ({last_err}){hint}"
    except requests.RequestException as e:
        return False, f"Plex nicht erreichbar: {str(e)[:120]}"
    except (ET.ParseError, ValueError) as e:
        return False, f"Plex-Playlist: unerwartete Server-Antwort: {e}"
