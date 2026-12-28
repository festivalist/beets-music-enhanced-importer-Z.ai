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

Story 5.6: Plex learns about every library change. Everything that may
change the library runs through `run_with_sync` — the CLI's dispatch as
well as every bot job (the Import-Monitor's actions import in-process,
without the CLI) — and ends in `sync_library(token_before)`: a scan is
requested only when the beets DB actually changed or one is still
pending, and a scan that could not be requested (playback active,
request failed, command died) is kept in
`<state_dir>/plex-refresh-pending` until a later run gets it through.
"""

import hashlib
import marshal
import os
import sqlite3
import sys
import time
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from urllib.parse import unquote

import requests

from .paths import bootstrap, library_root, musik_config, state_dir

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
                 "refreshing": d.get("refreshing"),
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


def _wait_for_playback_gap(cfg: dict, max_wait: float | None = None) -> str:
    """Block until no playback session is active (poll), or until the wait
    budget is spent (`max_wait` seconds, default: scan_defer_max).
    Returns "" when a gap was found, else a skip message. max_wait=0 only
    looks once — for a scan nothing is waiting for."""
    budget = max(0.0, cfg["scan_defer_max"] if max_wait is None else max_wait)
    deadline = time.monotonic() + budget
    sessions = 0
    said = False
    while True:
        n = _session_count(cfg)
        if n is None or n == 0:
            return ""
        sessions = n
        if time.monotonic() >= deadline:
            break
        if not said:
            # 5.6: a wait of minutes must be visible — and say how to end it
            print(f"Plex-Scan: {n} aktive Wiedergabe — warte bis zu {budget:.0f} s "
                  "auf eine Lücke (Ctrl+C beendet das Warten, der Scan bleibt vermerkt)")
            said = True
        time.sleep(cfg["scan_defer_poll"])
    return (f"Plex-Scan übersprungen: {sessions} aktive Playback-Session(s) — "
            "wird beim nächsten musik-Lauf nachgeholt")


def refresh_library(max_wait: float | None = None) -> tuple[bool, str]:
    """Ask Plex to rescan the music library. Returns (ok, message).

    `max_wait` caps the wait for a playback gap (default: scan_defer_max);
    0 = look once and skip at once when someone is listening.

    Story 5.6: every attempt is remembered for the beets-DB token it
    covered (`sync_library` never asks twice for one state) and a scan
    that did NOT happen — skipped during playback, request failed,
    server unreachable, wait ended with Ctrl+C — goes into the pending
    marker, so a later run catches up instead of leaving it to the
    server's own plan scan."""
    bootstrap()
    cfg = plex_config()
    if not cfg:
        return False, ""  # not configured -> caller stays silent
    try:
        sec = _resolve_section(cfg)
        if not sec:
            # not written to the pending marker: a configuration problem,
            # not a scan this run failed to request
            _remember_attempt()
            parts = []
            for s in _sections(cfg):
                if s["id"]:
                    parts.append(f"{s['title']} (id {s['id']})")
                else:
                    parts.append(f"{s['title']} — ohne id! Attribute: {s.get('raw', '')}")
            return False, ("Plex: keine nutzbare Musik-Section gefunden "
                           f"(vorhanden: {'; '.join(parts) or 'none'})")
        skip = _wait_for_playback_gap(cfg, max_wait)
        if skip:
            ok, note = True, skip  # bewusster Skip, kein Fehler
        else:
            r = requests.post(
                f"{cfg['url']}/library/sections/{sec[0]}/refresh",
                headers=_headers(cfg),
                timeout=TIMEOUT,
            )
            if r.status_code == 200:
                _remember_attempt()
                _clear_pending()
                return True, f"Plex-Scan der Section „{sec[1]}“ (id {sec[0]}) angestoßen"
            body = (r.text or "").strip()[:150]
            ok = False
            note = (f"Plex-Scan fehlgeschlagen (Section „{sec[1]}“ id={sec[0]}, "
                    f"HTTP {r.status_code}" + (f": {body}" if body else "") + ")")
    except KeyboardInterrupt:
        # Ctrl+C in the playback wait: record it, then let the user out
        _remember_attempt()
        _set_pending("Plex-Scan ausstehend: Warten auf eine Wiedergabe-Lücke "
                     "abgebrochen")
        raise
    except (requests.RequestException, ET.ParseError, ValueError) as e:
        ok = False
        note = f"Plex nicht erreichbar / unerwartete Antwort: {str(e)[:120]}"
    _remember_attempt()
    _set_pending(note)
    return ok, note


# --------------------------------------------------------------------------
# story 5.6: Plex learns about every library change
# --------------------------------------------------------------------------

# DB token the last scan attempt (requested, skipped or failed) was made
# for — `_NEVER` before the first one and at the start of every command
# (`run_with_sync`). It keeps a command that refreshed itself (asis, bot,
# an explicit `musik plex`) from being asked again by the end-of-command
# hook, and a run from waiting for a playback gap twice. The bot's own
# refresh calls stay explicit: they carry the message the bot reports.
_NEVER = object()
_LAST_ATTEMPT: dict = {"token": _NEVER}


def _pending_file() -> str:
    return os.path.join(state_dir(), "plex-refresh-pending")


def _set_pending(note: str) -> None:
    try:
        os.makedirs(state_dir(), exist_ok=True)
        with open(_pending_file(), "w", encoding="utf-8") as fh:
            fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {note}\n")
    except OSError as e:
        # only this marker gets the scan that did not happen into a later
        # run — losing it silently would hand the change to the plan scan
        print(f"Warnung: Ausstehender Plex-Scan konnte nicht vermerkt werden ({e})",
              file=sys.stderr)


def _clear_pending() -> None:
    try:
        os.remove(_pending_file())
    except FileNotFoundError:
        pass
    except OSError as e:
        print(f"Warnung: Plex-Vermerk konnte nicht entfernt werden ({e})",
              file=sys.stderr)


def has_pending_refresh() -> bool:
    """A scan that was skipped or failed and has not been requested since."""
    return os.path.isfile(_pending_file())


_observer = ContextVar("plex_observer", default=None)


class _LibraryObserver:
    """Cache one Plex-visible snapshot per SQLite version within a command."""

    def __init__(self, conn):
        self.conn = conn
        self.version = self.token = None

    def read(self):
        # TRUNCATE checkpoints also advance data_version. Use it only to
        # invalidate the cache, never as evidence that music changed.
        version = self.conn.execute("PRAGMA data_version").fetchone()[0]
        if version != self.version:
            digest = hashlib.blake2b(digest_size=16)
            # Include same-path replacements, tag edits and flexible fields.
            # One short snapshot for all tables, no ORM or retained rows.
            self.conn.execute("BEGIN")
            try:
                for table in ("items", "albums", "item_attributes", "album_attributes"):
                    digest.update(table.encode())
                    for row in self.conn.execute(f"SELECT * FROM {table} ORDER BY rowid"):
                        digest.update(marshal.dumps(row, 2))
            finally:
                self.conn.rollback()
            self.token = digest.hexdigest()
            self.version = version
        return self.token


@contextmanager
def watch_library():
    """Share one data_version counter across the command and nested ingest.

    A WAL can appear on the first SELECT and disappear at last close.
    No transaction stays open while the command or Plex runs.
    """
    if _observer.get() is not None or plex_config() is None:
        yield
        return
    _LAST_ATTEMPT["token"] = _NEVER
    try:
        bootstrap()
        from beets import config
        path = Path(config["library"].as_filename())
        conn = sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True,
                               isolation_level=None, timeout=1)
    except Exception:
        # A first import may still have to create the DB. Use file tokens.
        conn = None
    handle = _observer.set(_LibraryObserver(conn))
    try:
        yield
    finally:
        _observer.reset(handle)
        if conn is not None:
            conn.close()


def _db_token() -> str | None:
    observer = _observer.get()
    if observer is not None and observer.conn is not None:
        try:
            return observer.read()
        except sqlite3.Error:
            return None
    from .playlists import library_token
    return library_token()


def _remember_attempt() -> None:
    """This process tried a scan for the DB state that exists right now."""
    _LAST_ATTEMPT["token"] = _db_token()


def _changed_since(before: str | None) -> bool:
    """Did the beets DB change since `before`? An unknown token on either
    side counts as changed — fail open like the 13.7 gate: rather one
    scan too many than a change Plex never learns about."""
    after = _db_token()
    return not (after is not None and before is not None and after == before)


def sync_library(before: str | None, wait: bool = True) -> tuple[bool, str]:
    """Story 5.6 — end-of-run hook of everything that may change the
    library: ask for a scan when the beets DB changed since `before`, or
    when an earlier scan is still pending — and never twice for one DB
    state within a command. A change made in THIS run may wait for a
    playback gap (13.1, as before) unless `wait` is False (the user hit
    Ctrl+C); catching up an older scan never waits — an idle timer run
    must not sit on the ingest lock while someone is watching."""
    if plex_config() is None:
        return False, ""
    changed = _changed_since(before)
    attempted = _LAST_ATTEMPT["token"] == _db_token()
    if attempted or not (changed or has_pending_refresh()):
        return False, ""
    return refresh_library(max_wait=None if (changed and wait) else 0.0)


def defer_sync(before: str | None) -> bool:
    """A command that changed the DB is exiting with an error or on
    Ctrl+C: the next run must still tell Plex. Only records the pending
    scan — no request and no waiting on the way out. True when a scan is
    now pending; False when nothing changed or this process already got
    a scan through (or recorded its failure) for exactly this DB state."""
    if plex_config() is None or not _changed_since(before):
        return False
    if _LAST_ATTEMPT["token"] == _db_token():
        return False
    _set_pending("Plex-Scan ausstehend: ein Befehl endete nach einer "
                 "DB-Änderung mit Fehler oder Abbruch")
    return True


def run_with_sync(fn, *args, skip_wait=None, **kwargs):
    """Story 5.6 — the one completion of everything that may change the
    library: the CLI dispatch and every bot job run through here. Returns
    what `fn` returns; afterwards the library is synced as `sync_library`
    describes. One wrapped run is one command: it starts with a fresh
    attempt memory, so a scan an earlier command left pending is caught
    up. `fn` dying after a DB change leaves the pending scan instead of
    a request. Best-effort — the result or the exception of `fn` is
    never replaced. `skip_wait(result)` (default: never) tells the hook
    not to wait for a playback gap; the CLI does after Ctrl+C."""
    if plex_config() is None:
        return fn(*args, **kwargs)
    with watch_library():
        return _run_and_sync(fn, args, kwargs, skip_wait)


def _run_and_sync(fn, args, kwargs, skip_wait):
    before = _db_token()
    try:
        result = fn(*args, **kwargs)
    except SystemExit:
        raise  # argparse: --help or a usage error — nothing ran
    except BaseException:
        defer_sync(before)
        raise
    wait = not (skip_wait and skip_wait(result))
    try:
        _ok, note = sync_library(before, wait=wait)
    except Exception as e:  # best-effort: a finished command keeps its result
        note = f"Plex-Sync fehlgeschlagen: {type(e).__name__}: {e}"
    except BaseException:
        defer_sync(before)
        raise
    if note:
        print(note)
    return result


# --------------------------------------------------------------------------
# .plexignore (story 5.4): the library root is not all library
# --------------------------------------------------------------------------

PLEXIGNORE_FILE = ".plexignore"
PLEXIGNORE_HEADER = (
    "# Angelegt von musik (Story 5.4): Ordner unter dem Bibliotheks-Root,\n"
    "# die keine Bibliothek sind - Staging, Quarantane, Tool-Backups.\n"
    "# Eigene Zeilen bleiben erhalten; musik ergaenzt nur fehlende Muster.\n"
)


def _inside_library(folder: str) -> str | None:
    """`folder` relative to the library root (slash style) when it lies
    inside it — else None: a staging or quarantine folder on another
    disk is nothing the music section ever sees, and the root itself
    must never become a pattern (it would ignore the whole library).
    Compared as configured first (a quarantine folder that is a link to
    another disk still sits in the tree Plex walks), then resolved —
    the library root is commonly a link to the disk path."""
    for base, target in ((library_root(), folder),
                         (os.path.realpath(library_root()), os.path.realpath(folder))):
        try:
            rel = os.path.relpath(target, base)
        except ValueError:
            continue  # Windows: another drive has no relative path at all
        if rel not in (".", "..") and not rel.startswith(".." + os.sep):
            return rel.replace(os.sep, "/")
    return None


def plexignore_patterns() -> list[str]:
    """`<folder>/*` for every system folder inside the library root.
    Plex reads a pattern with a slash relative to the folder holding the
    file, so `_trash/*` is the CONTENT of the top-level `_trash` — it can
    never hit an artist folder of that name deeper in the tree."""
    from .backup import backup_path
    from .paths import incoming_path, trash_path

    out: list[str] = []
    for folder in (trash_path(), incoming_path(), backup_path()):
        rel = _inside_library(folder)
        if rel and f"{rel}/*" not in out:
            out.append(f"{rel}/*")
    return out


def plexignore_path() -> str:
    return os.path.join(library_root(), PLEXIGNORE_FILE)


def plexignore_exists() -> bool:
    return os.path.isfile(plexignore_path())


def _read_ignore() -> str | None:
    """The library's .plexignore as text, None when there is none.
    Unknown bytes and line endings survive: the file is the owner's as
    much as ours and is written back byte for byte where we only add."""
    try:
        with open(plexignore_path(), encoding="utf-8", errors="surrogateescape",
                  newline="") as fh:
            return fh.read()
    except OSError:
        return None


def plexignore_missing() -> list[str]:
    """Patterns the library's .plexignore does not carry yet — all of
    them when there is no file. Empty when Plex is not configured:
    nothing reads the file then."""
    if plex_config() is None:
        return []
    have = {ln.strip() for ln in (_read_ignore() or "").splitlines()}
    return [p for p in plexignore_patterns() if p not in have]


def ensure_plexignore() -> list[str]:
    """Layout step (ingest run, `doctor --fix`): add the patterns that
    are missing to `<library>/.plexignore`. Idempotent, and a line the
    owner wrote stays. Returns the patterns it wrote."""
    missing = plexignore_missing()
    if not missing:
        return []
    text = _read_ignore()
    if text and text.strip():
        nl = "\r\n" if "\r\n" in text else "\n"   # the owner's line ending
        text = text.rstrip("\r\n") + nl
    else:
        text, nl = PLEXIGNORE_HEADER, "\n"          # no file, or an empty one
    tmp = plexignore_path() + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8", errors="surrogateescape",
                  newline="") as fh:
            fh.write(text + nl.join(missing) + nl)
        os.replace(tmp, plexignore_path())
    except OSError as e:
        print(f"Plex: .plexignore konnte nicht geschrieben werden ({e})")
        try:
            os.remove(tmp)
        except OSError:
            pass
        return []
    # What Plex may list just changed without any DB write — the 5.6 gate
    # would not notice. Record the scan as pending: the run's hook then
    # asks for it without waiting (someone may be listening) and keeps
    # asking on every later run until it went through.
    _set_pending(f"Plex-Scan ausstehend: .plexignore ergänzt um "
                 f"{', '.join(missing)}")
    return missing


# --------------------------------------------------------------------------
# playlist upload (m3u -> server-side playlist, shows up in Plexamp)
# --------------------------------------------------------------------------

def _find_uploaded_playlist(cfg: dict, m3u_path: str, *, unique_title=None) -> dict | None:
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
    suffix = os.path.normcase(os.path.abspath(m3u_path)).replace("\\", "/")
    found = None
    for pl in ET.fromstring(r.text).iter("Playlist"):
        guid = os.path.normcase(pl.get("guid") or "").replace("\\", "/")
        if guid.endswith(suffix) or unquote(guid).endswith(suffix):
            if found:
                raise ValueError("multiple playlists for one M3U")
            found = {
                "id": pl.get("ratingKey", ""),
                "title": pl.get("title", ""),
                "leaf_count": int(pl.get("leafCount", "0") or 0),
            }
        elif unique_title and (pl.get("title") or "").casefold() == unique_title.casefold():
            raise ValueError("playlist title belongs to a different source")
    return found


def _playlist_parts(cfg: dict, playlist_id: str) -> list[set[str]]:
    """Keep track boundaries and order, including tracks with multiple parts."""
    r = requests.get(f"{cfg['url']}/playlists/{playlist_id}/items",
                     headers=_headers(cfg), timeout=TIMEOUT)
    r.raise_for_status()
    return [{p.get("file") for p in t.iter("Part") if p.get("file")}
            for t in ET.fromstring(r.text).iter("Track")]


def _indexed_path(cfg: dict, section: str, path: str) -> bool:
    r = requests.get(f"{cfg['url']}/library/sections/{section}/all",
                     params={"type": 10, "file=": path}, headers=_headers(cfg), timeout=TIMEOUT)
    r.raise_for_status()
    return any(part.get("file") == path for part in ET.fromstring(r.text).iter("Part"))


def _rename_playlist(cfg: dict, playlist_id: str, title: str) -> bool:
    r = requests.put(
        f"{cfg['url']}/playlists/{playlist_id}",
        headers=_headers(cfg),
        params={"title": title},
        timeout=TIMEOUT,
    )
    return r.status_code == 200


def _export_paths(m3u_path: str) -> list[str]:
    with open(m3u_path, encoding="utf-8-sig") as fh:
        return [line.rstrip("\r\n") for line in fh
                if line.strip() and not line.startswith("#")]


def _delivery_error(cfg, pl, expected):
    if not pl or not pl["id"]:
        return "keine eindeutige Playlist-ID"
    if pl["leaf_count"] != len(expected):
        return f"{pl['leaf_count']}/{len(expected)} Tracks übernommen"
    parts = _playlist_parts(cfg, pl["id"])
    if len(parts) != len(expected):
        return (f"Zustellung ungeklärt: Plex meldet {pl['leaf_count']} Titel, "
                f"liefert aber {len(parts)} Track(s)")

    def key(path):
        return os.path.normcase(os.path.normpath(path))

    for pos, (files, path) in enumerate(zip(parts, expected), 1):
        if not any(key(part) == key(path) for part in files):
            return f"Pfade oder Reihenfolge nicht bestätigt (Position {pos})"
    return ""


def check_playlist(m3u_path: str) -> tuple[bool, str]:
    """Compare the exported file with PMS via GET only, without retrying an upload."""
    bootstrap()
    cfg = plex_config()
    if not cfg:
        return False, "Plex nicht konfiguriert"
    try:
        expected = _export_paths(m3u_path)
        if not expected or any(not os.path.isfile(path) for path in expected):
            return False, "M3U leer oder Ziel fehlt"
        pl = _find_uploaded_playlist(cfg, m3u_path)
        error = _delivery_error(cfg, pl, expected)
        if error:
            return False, error
        return True, f"Plex-ID {pl['id']}: {len(expected)} Pfade in M3U-Reihenfolge bestätigt"
    except (requests.RequestException, ET.ParseError, OSError, ValueError) as exc:
        return False, f"Zustellung ungeklärt ({type(exc).__name__})"


class UnconfirmedPlaylist(str):
    """PMS accepted the upload but could not confirm the ordered paths."""


def _scan_finished(cfg: dict, section: str) -> bool:
    """Wait only for an observed active music scan, never for unknown state."""
    deadline = time.monotonic() + 60
    try:
        for poll in range(13):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            sections = all_sections(cfg, timeout=min(5, remaining))
            state = next((s.get("refreshing") for s in sections
                          if s["id"] == section and s["type"] == "artist"), None)
            if state == "0":
                return poll > 0 and time.monotonic() <= deadline
            if state != "1" or poll == 12:
                break
            time.sleep(min(5, max(0, deadline - time.monotonic())))
    except (requests.RequestException, ET.ParseError, ValueError):
        pass  # Keep the original upload error visible.
    return False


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
        expected = _export_paths(m3u_path)
        if not expected:
            return False, "Plex-Playlist: keine exportierten Einträge"
        sec = _resolve_section(cfg)
        if not sec:
            return False, "Plex-Playlist: keine nutzbare Musik-Section gefunden"
        last_err = ""
        attempts = max(1, cfg["playlist_attempts"])
        unconfirmed = False
        scan_candidate = False
        for attempt in range(attempts + 1):
            if attempt == attempts:
                if not scan_candidate or not _scan_finished(cfg, sec[0]):
                    break
                if _export_paths(m3u_path) != expected:
                    return False, "Plex-Playlist: M3U während des Scans geändert"
            elif attempt:
                time.sleep(cfg["playlist_wait"])
            if attempt:
                # Targets checked by playlists.upload may vanish during the wait.
                if any(not os.path.isfile(path) for path in expected):
                    return False, "Plex-Playlist: Ziel fehlt, Upload zurückgestellt"
            unconfirmed = scan_candidate = False
            r = requests.post(
                f"{cfg['url']}/playlists/upload",
                headers=_headers(cfg),
                params={"sectionID": sec[0], "path": m3u_path},
                timeout=TIMEOUT,
            )
            if r.status_code != 200:
                scan_candidate = r.status_code == 500
                body = (r.text or "").strip()[:150]
                last_err = (f"HTTP {r.status_code}"
                            + (f": {body}" if body else ""))
                continue
            pl = _find_uploaded_playlist(cfg, m3u_path)
            last_err = _delivery_error(cfg, pl, expected)
            if last_err:
                unconfirmed = scan_candidate = True
                continue
            if name and pl["title"] != name and not _rename_playlist(cfg, pl["id"], name):
                last_err = "Umbenennung fehlgeschlagen"
                continue
            return True, (f"Plex-Playlist „{name}“: {len(expected)}"
                          f" Track(s) in Plexamp verfügbar")
        hint = " — später erneut: musik plex --playlist " \
               f"\"{os.path.splitext(os.path.basename(m3u_path))[0]}\""
        message = f"Plex-Playlist-Import fehlgeschlagen ({last_err}){hint}"
        return False, UnconfirmedPlaylist(message) if unconfirmed else message
    except requests.RequestException as e:
        return False, f"Plex nicht erreichbar: {str(e)[:120]}"
    except (ET.ParseError, ValueError) as e:
        return False, f"Plex-Playlist: unerwartete Server-Antwort: {e}"
    except OSError as e:
        return False, f"Plex-Playlist: M3U nicht lesbar: {e}"
