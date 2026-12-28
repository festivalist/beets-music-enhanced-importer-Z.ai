"""Pre-scan: walk the library and classify it into import units.

A *unit* is the smallest thing musik tries to identify as a whole:
- `album`     — one directory of audio files (imported as a grouped album)
- `multidisc` — a directory whose subdirectories are all CD/Disc-N style
                (imported via the parent so beets collapses the discs)
- `loose`     — a single audio file imported as a singleton
- `playlist`  — audio files referenced by an m3u/m3u8 (singletons; the
                playlist file itself is never touched)

Heuristics only steer the import; every unit's identity is still decided
by the autotagger. Nothing is moved during a scan.
"""

import os
import re
import stat
import time
from collections import Counter

import mutagen

from . import state as state_mod

AUDIO_EXTS = {
    ".mp3", ".flac", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".wav",
    ".aiff", ".aif", ".ape", ".wma", ".wv", ".mpc", ".asf", ".m4b",
}
PLAYLIST_EXTS = {".m3u", ".m3u8"}

# Mirrors beets' own multi-disc collapsing patterns (plus 'lp' for
# double-vinyl rips like 'Artist - Album [US Vinyl 2LP]\LP1').
MULTIDISC_RE = re.compile(
    r"^(.*(?:dis[ck]|cd|cassette|digital\s+media|vinyl|lp)[\W_]*)\d$", re.I
)
VINYL_HINT_RE = re.compile(r"(?i)(side\s*[ab]|vinyl|[abcd][1-9]\b)")
ONETOONE_LONG_SECONDS = 1200  # a single file this long is likely a live dump

_junk_files: list[str] = []


def junk_files() -> list[str]:
    """Non-audio files recorded during the LAST classify() run
    (Story 6.3: das Modul-Global ist intern; Leser gehen über den
    Accessor)."""
    return list(_junk_files)


def is_audio(name: str) -> bool:
    return os.path.splitext(name)[1].lower() in AUDIO_EXTS


def openable(path: str) -> str:
    """Make paths absolute and let beets prefix long Windows paths, including UNC."""
    path = os.fsdecode(path)
    if os.name == "nt" and path.startswith("\\\\?\\"):
        return path  # extended paths are already absolute and must stay verbatim
    absolute = os.path.abspath(path)
    if os.name == "nt" and len(absolute.encode("utf-16-le", "surrogatepass")) > 240 * 2:
        from beets.util import syspath

        return syspath(absolute)
    return absolute


def audio_files_in(d: str) -> list[str]:
    try:
        names = os.listdir(d)
    except OSError:
        return []
    files = []
    for name in names:
        if not is_audio(name):
            continue
        path = os.path.join(d, name)
        try:
            if not stat.S_ISREG(os.stat(openable(path)).st_mode):
                continue
        except OSError:
            # Keep listed audio in the unit so the probe can retry or defer it.
            pass
        files.append(path)
    return sorted(files)


def is_hidden(name: str) -> bool:
    """Dot-prefixed directory names are invisible to the ingest: staging
    engines (MusicGrabber 4.4: .mg_staging, Syncthing: .stfolder) work in
    them, so half-finished downloads must never become units (Story 10.1)."""
    return name.startswith(".")


def subdirs_of(d: str) -> list[str]:
    try:
        names = os.listdir(d)
    except OSError:
        return []
    return sorted(
        os.path.join(d, n) for n in names
        if os.path.isdir(os.path.join(d, n)) and not is_hidden(n)
    )


def file_duration(path: str) -> float | None:
    try:
        m = mutagen.File(openable(path))
        if m is not None and m.info.length:
            return float(m.info.length)
    except Exception:
        pass
    return None


def _format_error(path: str) -> str:
    """Return a parser finding only. Mutagen can wrap OS errors several times."""
    try:
        return "unrecognized" if mutagen.File(openable(path)) is None else ""
    except mutagen.MutagenError as exc:
        causes = [exc]
        seen = set()
        while causes:
            err = causes.pop()
            if not isinstance(err, BaseException) or id(err) in seen:
                continue
            seen.add(id(err))
            if isinstance(err, OSError):
                raise err
            causes.extend((err.__cause__, err.__context__, *err.args))
        if type(exc) is mutagen.MutagenError:
            raise  # generic parser failure is insufficient evidence
        return f"{type(exc).__module__}.{type(exc).__name__}: {exc}"


def readable_file(path: str) -> bool:
    """Boolean gate for callers that only need positive evidence."""
    try:
        return not _format_error(path)
    except Exception:
        return False


def corrupt_evidence(path: str) -> dict | None:
    """Only a stable, fully readable file can have a confirmed format defect."""
    from . import trash_journal as journal

    name = openable(path)
    before = journal.file_version(name)
    finding = _format_error(path)
    if not finding:
        return None
    checksum = journal.digest(name)
    if before != journal.file_version(name):
        raise OSError("file changed while reading")
    return {"version": before, "sha256": checksum, "finding": finding}


def defer_read(unit: dict, path: str, reason: str) -> None:
    unit.setdefault("read_errors", {})[path] = reason
    if path in (unit.get("unreadable_files") or ()):
        unit["unreadable_files"].remove(path)
        unit.get("corrupt_evidence", {}).pop(path, None)
    state_mod.set_status(unit, "error", f"rescan required: {path} ({reason})")


def verify_exclusions(unit: dict) -> bool:
    """Recheck before import and before quarantine, including legacy state."""
    if unit.get("read_errors"):
        return False
    for path in tuple(unit.get("unreadable_files") or ()):
        previous = (unit.get("corrupt_evidence") or {}).get(path)
        try:
            current = corrupt_evidence(path)
        except Exception as exc:
            defer_read(unit, path, f"{type(exc).__name__}: {exc}")
            return False
        if not current or previous != current:
            defer_read(unit, path, "readable again" if not current else "changed or unverified file")
            return False
    return True


def tag_of(path: str, field: str) -> str:
    try:
        m = mutagen.File(openable(path), easy=True)
        if m is None:
            return ""
        vals = m.get(field) or []
        return str(vals[0]).strip() if vals else ""
    except Exception:
        return ""


def norm_name(value: str) -> str:
    """Normalize an artist/title for identity comparison: lowercase,
    parenthesized qualifiers dropped, punctuation collapsed to spaces."""
    value = (value or "").lower()
    value = re.sub(r"\(.*?\)|\[.*?\]", " ", value)
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


_TRACKNUM_PREFIX_RE = re.compile(r"^\s*\d{1,3}[\s.\-_]+\s*")


def parse_track_filename(path: str) -> tuple[str, str] | None:
    """Split 'NN. Part A - Part B.ext' into its two name parts.

    Track dumps use both 'Artist - Title' and 'Title - Artist'; the
    orientation is decided per unit (majority vote against the tags,
    see session.plan_va_normalize), not here. None when the name carries
    no ' - ' separator or one side is empty."""
    stem = os.path.splitext(os.path.basename(path))[0].replace("_", " ")
    stem = _TRACKNUM_PREFIX_RE.sub("", stem).strip()
    if " - " not in stem:
        return None
    a, b = stem.split(" - ", 1)
    a, b = a.strip(" .-_"), b.strip(" .-_")
    if not a or not b:
        return None
    return a, b


def artist_values(files: list[str]) -> list[str]:
    """Per-file albumartist tags (falling back to artist), lowercased."""
    out = []
    for f in files:
        a = tag_of(f, "albumartist") or tag_of(f, "artist")
        out.append(a.lower().strip())
    return out


# --- Own-tags identity gates (Story 6.4: hierher aus asis — session und
# asis brauchen beide die Datei-Ebene, nicht die Entscheidungs-Ebene) ------

# Story 10.3: an artist tag holding one of these is NOT an identity —
# units whose per-track artists all resolve to this never import on own
# tags (they went through the auto path as artist=Unknown in the 10.2
# live run) and fall through to review instead.
_UNKNOWN_ARTISTS = {"", "unknown", "unknown artist"}


def artist_present(value: str) -> bool:
    return (value or "").strip().lower() not in _UNKNOWN_ARTISTS


def from_fetch(unit: dict) -> bool:
    """Downloader staging unit (bot fetch jobs, MusicGrabber output).

    Per-track tags come from the streaming catalog (fetch jobs) or
    MusicGrabber's own AcoustID/MusicBrainz tagging and are authoritative
    per file; the album tag intentionally differs between tracks (a best-of
    playlist spans many releases; MG's Singles/ tree holds one release per
    track). Beets groups these by album tag on import, landing every track
    in its own release's folder. The staging folder name is job metadata,
    never release identity.
    """
    p = os.path.basename(unit.get("path") or "")
    if p.startswith("fetch-"):
        return True
    parts = os.path.normpath(unit.get("path") or "").split(os.sep)
    return "musicgrabber" in parts


def tags_complete(unit: dict) -> tuple[bool, str]:
    """Every file needs artist/album/title; album must be consistent.

    Singleton units (chart dumps etc.) and fetch-staging units (playlists,
    multi-release downloads) carry a different release album tag per track
    by design — there the album tag is neither compared across files nor
    strictly required per file (matches the singleton behavior).
    """
    if not unit.get("files"):
        return False, "no files"
    per_track = bool(
        unit.get("singleton") or unit.get("split_into_singletons")
        or from_fetch(unit)
    )
    album = None
    for f in unit["files"]:
        if not os.path.isfile(openable(f)):
            return False, f"missing file {os.path.basename(f)}"
        artist = tag_of(f, "albumartist") or tag_of(f, "artist")
        title = tag_of(f, "title")
        fa = tag_of(f, "album")
        if not artist_present(artist) or not title or (not fa and not per_track):
            return False, (
                f"incomplete tags in {os.path.basename(f)} "
                f"(artist={artist!r}, album={fa!r}, title={title!r})"
            )
        if album is None:
            album = fa.lower() if fa else ""
        elif not per_track and fa and fa.lower() != album:
            return False, "inconsistent album tags across files"
    return True, ""


def enrich_from_meta_files(unit: dict) -> int:
    """Fill missing artist/title tags from the release's .nfo/.txt.

    Scene rips ship .nfo files whose tracklist ('01. Artist - Title (4:23)')
    is authoritative when the sources don't know the release and the
    files' own tags are thin. Only EMPTY fields are filled; tracks are
    matched by track number (tag, else leading filename number).
    Returns the number of files touched.
    """
    metas = [m for m in (unit.get("meta_files") or [])
             if os.path.isfile(openable(m))]
    if not metas:
        return 0
    entries: dict[int, dict] = {}
    for mf in metas:
        try:
            with open(mf, "rb") as fh:
                raw = fh.read()
        except OSError:
            continue
        text = None
        for enc in ("utf-8", "cp437", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if not text:
            continue
        for line in text.splitlines():
            m = re.match(r"^\s{0,6}(\d{1,2})[\.\)\-]\s+(\S.*?)\s*$", line)
            if not m:
                continue
            num = int(m.group(1))
            rest = re.sub(r"\s*[\(\[][0-9:]{3,5}[\)\]]?\s*$", "", m.group(2))
            if num not in entries and rest:
                if " - " in rest:
                    artist, title = rest.split(" - ", 1)
                    entries[num] = {"artist": artist.strip(), "title": title.strip()}
                else:
                    entries[num] = {"artist": "", "title": rest.strip()}
    if not entries:
        return 0

    def track_no(f: str) -> int | None:
        m = re.match(r"^(\d{1,2})", tag_of(f, "track"))
        if m:
            return int(m.group(1))
        m = re.match(r"^(\d{1,2})[\s\.\-_]", os.path.basename(f))
        return int(m.group(1)) if m else None

    touched = 0
    for f in unit.get("files") or []:
        need_artist = not tag_of(f, "artist") and not tag_of(f, "albumartist")
        need_title = not tag_of(f, "title")
        if not (need_artist or need_title):
            continue
        num = track_no(f)
        entry = entries.get(num or -1)
        if not entry:
            continue
        m = mutagen.File(openable(f), easy=True)
        if m is None:
            continue
        changed = False
        if need_artist and entry["artist"]:
            m["artist"] = entry["artist"]
            if not tag_of(f, "albumartist"):
                m["albumartist"] = entry["artist"]
            changed = True
        if need_title and entry["title"]:
            m["title"] = entry["title"]
            changed = True
        if changed:
            m.save()
            touched += 1
    return touched


def token_seq(text: str) -> list[str]:
    """Ordered token sequence (lowercase, non-alphanumeric trennt) —
    Grundlage der kontiguierlichen Subsequenz-Checks. Eine Quelle für
    asis.repair_from_folder (Story 10.9) und session (Story 10.7-
    Korroboration)."""
    return [t for t in re.split(r"[^a-z0-9]+", (text or "").lower()) if t]


def token_seq_in(hay_text: str, needle: str) -> bool:
    """True, wenn needle als kontinuierliche Tokenfolge in hay_text
    liegt (Story 10.7: Ordner korroboriert Artist/Album-Kandidaten)."""
    hay = token_seq(hay_text)
    n = token_seq(needle)
    if not n or len(n) > len(hay):
        return False
    return any(hay[i:i + len(n)] == n
               for i in range(len(hay) - len(n) + 1))


def should_split(files: list[str], kind: str) -> bool:
    """True when a directory very likely holds tracks from many artists.

    Conservative: a collapsed multi-disc dir is never split; untagged
    folders stay album units (a wrong album guess lands in review, but a
    wrongly split album would scatter to Singles). A CONSISTENT non-empty
    album tag across files marks a real VA compilation (Ministry of Sound
    style) — those import as one album so the sources can match the
    release; only chart dumps with missing/varying album tags split.
    """
    if kind in ("multidisc", "loose", "playlist"):
        return False
    n = len(files)
    if n < 4:
        return False
    tags = artist_values(files)
    tagged = [t for t in tags if t]
    if len(tagged) < 0.6 * n:
        return False  # mostly untagged -> try as album, review decides
    album_tags = {
        tag_of(f, "album").strip().lower()
        for f in files if os.path.isfile(f)
    }
    album_tags.discard("")
    if len(album_tags) == 1:
        return False  # one shared album title: a compilation, not a dump
    distinct = len(set(tagged))
    top_share = Counter(tagged).most_common(1)[0][1] / len(tagged)
    return distinct >= 3 and top_share < 0.5


def singleton_root() -> str:
    """First literal component of the configured singleton path template.

    '' when the template starts with a variable (no fixed root name).
    """
    try:
        from beets import config as beets_config

        template = str(beets_config["paths"]["singleton"].get() or "")
    except Exception:
        return ""
    first = re.split(r"[\\/]", template.strip(), maxsplit=1)[0].strip()
    if not first or "$" in first or "%" in first:
        return ""
    return first


def apply_singles_tree_rule(unit: dict) -> None:
    """Force-split units inside the library's own singles tree.

    The singleton layout (Singles/<Artist>/<file>) puts several distinct
    releases in ONE directory by construction — should_split's multi-
    artist heuristics can never fire there (single artist), yet the unit
    is not an album. A consistent shared album tag still marks a real
    album that merely sits under that name; it stays whole.
    """
    root = singleton_root()
    if not root:
        return
    parts = os.path.normpath(unit.get("path") or "").split(os.sep)
    if root not in parts:
        return
    albums = {
        (tag_of(f, "album") or "").strip().lower()
        for f in unit.get("files") or []
        if os.path.isfile(f)
    }
    albums.discard("")
    if len(albums) == 1:
        return
    if not unit.get("split_into_singletons"):
        unit["split_into_singletons"] = True
        unit["hints"] = list(unit.get("hints") or []) + ["singles-tree"]


YEAR_RE = re.compile(r"\((\d{4})\)")
BARE_YEAR_RE = re.compile(r"(?<![0-9])((?:19|20)\d{2})(?![0-9])")

# Scene-name noise: catalog numbers in parens, media keywords, bare years,
# and pure numbers — the tail of 'Artist-Album-(CAT)-WEB-2026-GROUP'.


def _scene_noise(tok: str) -> bool:
    t = tok.strip()
    if not t:
        return True
    if t[0] in "([" and t[-1] in ")]":
        return True  # catalog number, media note
    tl = t.lower()
    if re.fullmatch(r"(?:19|20)\d{2}", tl):
        return True
    if re.fullmatch(r"\d{1,2}", tl):
        return True
    if tl in {
        "web", "single", "ep", "lp", "cdep", "cds", "cd", "vls", "sat",
        "promo", "vinyl", "dvd", "cable", "7inch", "12inch", "7", "12",
        "remixes", "deluxe", "limited", "edition", "reissue", "int",
        "front", "back",
    }:
        return True
    return False


def _clean_scene_album(album_part: str) -> str:
    """'Arriba-(TIPSY083)-SINGLE-WEB-2026-iDC' -> 'Arriba'."""
    toks = [t for t in album_part.replace("_", " ").split("-") if t.strip()]
    keep = []
    for t in toks:
        if _scene_noise(t):
            break
        keep.append(t.strip())
    return " ".join(keep).strip()


def guess_year(path: str) -> int | None:
    base = os.path.basename(os.path.normpath(path))
    m = YEAR_RE.search(base)
    if m:
        return int(m.group(1))
    m = BARE_YEAR_RE.search(base)
    return int(m.group(1)) if m else None


def parse_folder_guess(path: str) -> dict:
    """Extract 'Artist - Album' from a folder name.

    Handles two shapes:
    - '0701. Slint - Spiderland (1991)' — plain display names
    - scene dumps: '1783-Severe-(SL009)-WEB-2026-PTC',
      '2HOT2PLAY__Armin_Hermann_-_Arriba-(TIPSY083)-SINGLE-WEB-2026-iDC'
      (underscores read as spaces, media/catalog tail stripped)
    """
    base = os.path.basename(os.path.normpath(path))
    # '1958 - GREATEST HITS • Doris Day - Greatest Hits [US Vinyl Mono LP]'
    # (checked on the raw name: the numeric-prefix strip below would eat
    # the year and break the anchor)
    m = re.match(
        r"^\s*(\d{4})\s*-\s*.*?\u2022\s*(.+?)\s*[-\u2013\u2014]\s*(.+?)\s*"
        r"(?:\[[^\]]*\])?\s*$",
        base,
    )
    if m:
        return {"artist": m.group(2).strip(), "album": m.group(3).strip()}
    base = YEAR_RE.sub("", base)
    base = re.sub(r"^\s*\d+[\.\s]+", "", base).strip()
    base = base.lstrip("-").strip()  # numeric strip ate '1993 ', left '- MOS'
    if " - " in base:
        artist, album = base.split(" - ", 1)
        return {"artist": artist.strip().replace("_", " ").strip(),
                "album": _clean_scene_album(album)}
    flat = base.replace("_", " ")
    toks = [t for t in flat.split("-") if t.strip()]
    if len(toks) >= 2:
        album_toks = []
        for t in toks[1:]:
            if _scene_noise(t):
                break
            album_toks.append(t.strip())
        if album_toks:
            return {"artist": toks[0].strip(), "album": " ".join(album_toks)}
    return {"artist": "", "album": base.strip()}


def make_unit(path: str, import_path: str, files: list[str], kind: str,
              source: str = "scan") -> dict:
    good: list[str] = []
    bad = {}
    errors = {}
    for filename in files:
        f = os.path.normpath(filename)
        try:
            evidence = corrupt_evidence(f)
        except Exception as exc:
            errors[f] = f"{type(exc).__name__}: {exc}"
            continue
        if evidence:
            bad[f] = evidence
        else:
            good.append(f)
    files = good
    durs = [file_duration(f) for f in files]
    total = sum(d for d in durs if d)
    hints = []
    n = len(files)
    if n == 1 and total >= ONETOONE_LONG_SECONDS:
        hints.append("onefile-live")
    if 1 < n <= 4 and (
        any(VINYL_HINT_RE.search(os.path.basename(f)) for f in files)
        or (durs and total / max(n, 1) >= 480)
    ):
        hints.append("vinyl")
    from .yt_playlist import MANIFEST

    split_hint = (os.path.basename(path).startswith("fetch-")
                  and os.path.isfile(os.path.join(path, MANIFEST))) or should_split(files, kind)
    if split_hint:
        hints.append("multi-artist-dir")
    if files and max(len(f) for f in files) > 240:
        # source already near MAXPATH; the move destination will be at least
        # as deep — beets' move can silently fail on these
        hints.append("long-path")
    seen = sorted(set(artist_values(files)) - {""})[:10]
    try:
        names = os.listdir(import_path)
    except OSError:
        names = []
    meta_files = [
        os.path.normpath(os.path.join(import_path, n))
        for n in sorted(names)
        if os.path.splitext(n)[1].lower() in (".nfo", ".txt")
        and os.path.isfile(os.path.join(import_path, n))
    ][:3]
    unit = {
        "path": os.path.normpath(path),
        "import_path": os.path.normpath(import_path),
        "files": [os.path.normpath(f) for f in files],
        "n_files": n,
        "total_duration": round(total, 1) if total else None,
        "kind": kind,
        "source": source,
        "singleton": kind in ("loose", "playlist"),
        "split_into_singletons": split_hint,
        "hints": hints,
        "artists_seen": seen,
        "year_guess": guess_year(import_path),
        "guessed": parse_folder_guess(import_path),
        "unreadable_files": list(bad),
        "corrupt_evidence": bad,
        "read_errors": errors,
        "meta_files": meta_files,
        "status": "pending" if n else "ignored",
        "reason": "" if n else (
            "all audio files unreadable (corrupt)" if bad
            else "no audio files found (cue-only rip?)"
        ),
    }
    if errors:
        defer_read(unit, *next(iter(errors.items())))
    return unit


def parse_playlist(pfile: str, root: str) -> tuple[list[str], list[str]]:
    """Return (existing targets, missing entries) referenced by a playlist."""
    found, missing = [], []
    try:
        with open(pfile, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return [], []
    base = os.path.dirname(pfile)
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        target = os.path.normpath(
            os.path.join(base, line) if not os.path.isabs(line) else line
        )
        if (os.path.isfile(target) and is_audio(target)
                and not any(p.startswith(".upgrade-") for p in os.path.realpath(target).split(os.sep))):
            found.append(target)
        else:
            missing.append(line)
    return found, missing


def classify(root: str) -> tuple[list[dict], list[str]]:
    """Walk `root` and produce units. Returns (units, notes)."""
    root = os.path.abspath(root)
    notes: list[str] = []
    units: list[dict] = []
    _junk_files.clear()

    def visit(d: str) -> None:
        files = audio_files_in(d)
        subdirs = subdirs_of(d)
        note_side_files(d, units, notes)

        if files:
            unit = make_unit(d, d, files, "album")
            apply_singles_tree_rule(unit)
            units.append(unit)
            # Nested audio dirs (bonus discs inside an album dir) get
            # their own units.
            for s in subdirs:
                visit(s)
            return

        if subdirs:
            # Only audio-holding subdirs count for the multi-disc check:
            # an 'Artwork' sibling must not block an LP1/LP2 collapse.
            audio_subs = [s for s in subdirs if audio_files_in(s)]
            matched = [MULTIDISC_RE.match(os.path.basename(s)) for s in audio_subs]
            if (
                audio_subs
                and all(matched)
                and len({m.group(1).lower() for m in matched}) == 1
            ):
                # One multi-disc album: import the parent so beets collapses.
                nested = []
                for s in audio_subs:
                    nested.extend(collect_audio_tree(s))
                units.append(make_unit(d, d, nested, "multidisc"))
                return
            for s in subdirs:
                visit(s)
            return

        # Nothing audio-related here beyond what note_side_files recorded.
        return

    visit(root)

    # Every file must belong to exactly one unit: playlist singletons win
    # over album grouping for their referenced files.
    playlist_files = {
        os.path.normcase(f)
        for u in units if u["kind"] == "playlist"
        for f in u["files"]
    }
    if playlist_files:
        for u in units:
            if u["kind"] == "playlist":
                continue
            remaining = [
                f for f in u["files"]
                if os.path.normcase(f) not in playlist_files
            ]
            if len(remaining) != len(u["files"]):
                if remaining:
                    u["files"] = remaining
                    u["n_files"] = len(remaining)
                else:
                    u["dropped"] = True
        units = [u for u in units if not u.get("dropped")]

    # Root itself may hold loose audio files (handled by visit via files branch).
    long_path_units = [u for u in units if "long-path" in (u.get("hints") or [])]
    if long_path_units:
        notes.append(
            f"{len(long_path_units)} unit(s) flagged long-path: source paths over "
            "240 chars — the move to the library may fail silently; check "
            "reports and shorten if an import errors"
        )
    return units, notes


def note_side_files(d: str, units: list[dict], notes: list[str]) -> None:
    """Record playlists (as playlist units) and junk files in directory d.

    A playlist referencing files in its OWN directory is release
    packaging (scene .m3u next to the tracks) and is ignored — the
    directory forms an album unit. Only references to files elsewhere
    become playlist singletons (genuine mixtapes).
    """
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return
    for name in names:
        full = os.path.join(d, name)
        if not os.path.isfile(full):
            continue
        ext = os.path.splitext(name)[1].lower()
        if ext in PLAYLIST_EXTS:
            targets, missing = parse_playlist(full, d)
            for t in targets:
                if os.path.dirname(t) == d:
                    continue
                units.append(
                    make_unit(t, t, [t], "playlist", source=f"playlist:{full}")
                )
            if missing:
                notes.append(f"playlist {full}: {len(missing)} entries missing")
        elif ext and ext not in AUDIO_EXTS and name.lower() not in (
            "desktop.ini", "thumbs.db",
        ):
            _junk_files.append(full)


def walk_visible(d: str):
    """Scan audio with hidden directories pruned (Story 10.1).
    Cleanup shares is_hidden and also checks source ownership."""
    for cur, dirs, files in os.walk(d):
        dirs[:] = [n for n in dirs if not is_hidden(n)]
        yield cur, dirs, files


def collect_audio_tree(d: str) -> list[str]:
    out = []
    for _cur, _dirs, files in walk_visible(d):
        out.extend(os.path.join(_cur, f) for f in files if is_audio(f))
    return sorted(out)


_DECISION_FIELDS = ("decision_kind", "decision_type", "file_results",
                    "chosen", "candidates", "guessed", "unmapped_files")


def merge_unit(existing: dict, key: str, u: dict) -> str:
    """Merge a freshly classified unit into the state (Story 11.4).

    A decision belongs to the file set the scan saw at decision time —
    not to the folder forever. When the file set of an already-decided
    unit changes (re-download into a decided folder; live case
    2026-11-13: a fresh single landed in an `ignored` unit and could
    never be decided), the unit re-opens as `pending` so the decider
    decides the NEW set. An unchanged file set keeps everything the
    engine learned. Returns "kept" | "reopened" | "added".
    """
    if key not in existing:
        existing[key] = u
        return "added"
    old = existing[key]
    if u.get("read_errors") or old.get("read_errors"):
        # A partial scan must never inherit a decision, and a clean rescan
        # must unblock even when the list of good files stayed the same.
        for field in _DECISION_FIELDS:
            old.pop(field, None)
        old.update(u)
        old["updated"] = time.time()
        return "reopened" if not u.get("read_errors") else "kept"
    old_files = {os.path.normcase(f) for f in old.get("files") or []}
    new_files = {os.path.normcase(f) for f in u.get("files") or []}
    changed = old_files != new_files
    # Refresh scan facts, keep everything the engine learned.
    for k in ("files", "n_files", "total_duration", "hints",
              "artists_seen", "import_path", "kind", "source",
              "singleton", "split_into_singletons", "year_guess",
              "guessed", "unreadable_files", "corrupt_evidence", "read_errors", "meta_files"):
        if k in u:
            old[k] = u[k]
    # A newly-detected dead unit (e.g. cue-only rip) that never
    # went through an import gets retired.
    if u.get("status") == "ignored" and old.get("status") == "pending":
        old["status"] = "ignored"
        old["reason"] = u.get("reason", "")
    if changed and old.get("status") not in (None, "pending"):
        old["status"] = "pending"
        old["reason"] = "re-opened: unit file set changed since decision"
        old["updated"] = time.time()
        for k in _DECISION_FIELDS:
            old.pop(k, None)
        return "reopened"
    old.setdefault("status", "pending")
    return "kept"


def cmd_scan(root: str) -> int:
    from . import report as report_mod

    new_units, notes = classify(root)

    st = state_mod.load()
    existing = state_mod.units(st)

    # Drop stale pending/ignored units under the scanned root that the
    # new classification no longer produces (e.g. after a rule change)
    # and whose files are covered by new units or gone from disk.
    root_key = state_mod.norm_key(root)
    new_keys = {state_mod.norm_key(u["path"]) for u in new_units}
    covered = {
        state_mod.norm_key(f)
        for u in new_units for f in u.get("files", [])
    }
    removed = 0
    for k in list(existing.keys()):
        u = existing[k]
        if not state_mod.path_under(k, root_key):
            continue
        if u.get("status") not in ("pending", "ignored"):
            continue
        if k in new_keys:
            continue
        # Superseded: its files are now owned by new units — or gone.
        superseded = any(
            state_mod.norm_key(f) in covered for f in u.get("files", [])
        )
        gone = u.get("files") and not all(
            os.path.isfile(openable(f)) for f in u["files"]
        )
        if superseded or gone:
            del existing[k]
            removed += 1

    # Units waiting for a decision (review/unmatched/network) keep their
    # files by design — but once EVERY file is gone from disk they can
    # never be decided and only pollute queues, CSVs and reports. Retire
    # them to `ignored` (visible + reversible; the pending/ignored cleanup
    # above drops the row on a later scan once nothing is left to learn).
    retired = 0
    for k in list(existing.keys()):
        u = existing[k]
        if not state_mod.path_under(k, root_key):
            continue
        # Story 6.9: error-Units gehören dazu — ohne Dateien ist ihr Retry
        # sinnlos (nichts zu importieren) und sie lärmern für immer als
        # error im Monitor (Live-Fall: 1001-Albums-Unit, deren Dateien der
        # Mega-Zyklus importiert hatte, während der alte IndexError-Status
        # stehen blieb).
        if u.get("read_errors") or u.get("status") not in ("review", "unmatched", "network", "error"):
            continue
        files = u.get("files") or []
        if files and not any(os.path.isfile(openable(f)) for f in files):
            u["status"] = "ignored"
            u["reason"] = "retired: source files no longer exist"
            retired += 1

    kept, added, reopened = 0, 0, 0
    for u in new_units:
        key = state_mod.norm_key(u["path"])
        outcome = merge_unit(existing, key, u)
        if outcome == "kept":
            kept += 1
        elif outcome == "reopened":
            reopened += 1
        else:
            added += 1

    st.setdefault("meta", {})["last_scan"] = {
        "root": os.path.normpath(root),
        "notes": notes,
        "junk_count": len(_junk_files),
    }
    state_mod.save(st)

    report_mod.write_scan_report(st, notes)
    c = state_mod.counts(st)
    print(f"scan: {added} new units, {kept} known, {removed} stale removed"
          + (f", {reopened} re-opened (file set changed)" if reopened else "")
          + (f", {retired} gone-file unit(s) retired to ignored" if retired else "")
          + f" (root: {root})")
    print("unit status counts:", ", ".join(f"{k}={v}" for k, v in sorted(c.items())))
    for n in notes:
        print("note:", n)
    if _junk_files:
        print(f"non-audio files recorded: {len(_junk_files)} (see scan report)")
    corrupt = sum(
        1 for u in existing.values() for f in (u.get("unreadable_files") or [])
        if os.path.isfile(f)
    )
    if corrupt:
        print(f"corrupt audio files excluded from units: {corrupt} "
              "(archived to _trash/corrupt after their unit's import)")
    blocked = sum(bool(u.get("read_errors")) for u in new_units)
    if blocked:
        print(f"units deferred after read errors: {blocked} (retry on next scan)")
    return 0
