"""Library health check (`musik doctor`).

Report-only by default; writing happens only with --fix:
- dead DB rows (file gone) — removed with --fix
- orphan audio files under the library root that no DB row knows
- bitrot: FLAC decode-tested against their internal MD5 via flac.exe,
  other formats via fpcalc when chroma has no stored fingerprint;
  passes are cached by (mtime, size) and --quick skips unchanged files
- albums without art / genre counts (backfilled with --fix)
- items whose paths are near the Windows MAXPATH limit
- Plex sections that enclose the library root (report only — the
  enclosing section's scanner walks the whole music tree; EPIC 14.7)
- `.plexignore` patterns missing for the system folders inside the
  library root (story 5.4 — without them Plex indexes staging, quarantine
  and backups as library; written by the next ingest, or with --fix)
"""

import os
import shutil
import subprocess
import sys
import time

from . import state as state_mod
from .paths import BIN_DIR, FPCALC, PROJECT_DIR, reports_dir
from .scan import openable
from . import engine

FLAC_EXE = os.path.join(BIN_DIR, "flac.exe") if os.name == "nt" else (
    shutil.which("flac") or ""
)
LONG_PATH_LIMIT = 240
BEETS_ENV = {**os.environ, "BEETSDIR": PROJECT_DIR}


def _decode_test(exe: str, args: list[str], path: str) -> str | None:
    """Run a decode-tool on one file; None = ok, else a short error."""
    try:
        r = subprocess.run(
            [exe, *args, openable(path)],
            capture_output=True, text=True, errors="replace",
        )
    except OSError as e:
        return str(e)
    if r.returncode == 0:
        return None
    out = (r.stderr or r.stdout or "").strip().replace("\n", " ")
    return (out or f"exit code {r.returncode}")[:200]


def _cache_key(path: str) -> str:
    try:
        st = os.stat(openable(path))
        return f"{int(st.st_mtime)}:{st.st_size}"
    except OSError:
        return ""


def check_audio(items, ok_cache: dict, quick: bool) -> tuple[list[str], list[str], dict]:
    """Decode-test library files. Returns (corrupt, skipped_notes, new_cache)."""
    if not os.path.isfile(FLAC_EXE):
        print("note: bin\\flac.exe missing — re-run install.bat to enable "
              "FLAC bitrot checks")
    corrupt: list[str] = []
    notes: list[str] = []
    new_cache: dict = {}
    checked = skipped = 0
    for item in items:
        path = os.fsdecode(item.path)
        if not os.path.isfile(openable(path)):
            continue
        key = _cache_key(path)
        cached = ok_cache.get(os.path.normcase(path))
        if cached and key and cached == key and quick:
            new_cache[os.path.normcase(path)] = cached
            skipped += 1
            continue
        ext = os.path.splitext(path)[1].lower()
        err = None
        if ext == ".flac":
            if os.path.isfile(FLAC_EXE):
                err = _decode_test(FLAC_EXE, ["-t", "--totally-silent"], path)
            # without flac.exe: no FLAC coverage (note printed once)
        elif item.get("acoustid_fingerprint"):
            # decoded fine at import; only re-test when changed since the
            # last pass (mtime/size differ from the cache)
            if not (cached and key and cached == key) and os.path.isfile(FPCALC):
                err = _decode_test(FPCALC, [], path)
        elif os.path.isfile(FPCALC):
            # chroma stored no fingerprint -> never fully decoded anywhere
            err = _decode_test(FPCALC, [], path)
        else:
            notes.append(path)
        checked += 1
        if err:
            corrupt.append(f"{path} — {err}")
            print(f"  CORRUPT: {path} — {err}")
        else:
            if key:
                new_cache[os.path.normcase(path)] = key
        if checked % 250 == 0:
            print(f"  ... {checked} files decode-tested, {len(corrupt)} corrupt so far")
    if notes:
        print(f"note: {len(notes)} non-FLAC file(s) without fingerprint skipped "
              "(fpcalc missing)")
    print(f"audio decode test: {checked} tested, {skipped} skipped via cache "
          f"(--quick), {len(corrupt)} corrupt")
    return corrupt, notes, new_cache


def find_orphans(directory: str, db_paths: set[str]) -> tuple[list[str], list[str]]:
    """Audio files the DB doesn't know, split into true orphans and
    files sitting in a staging drop zone (incoming, not yet imported).

    Drop zones (story 5.2): the configured incoming root
    (`paths.incoming_path()` — everything under it, e.g.
    `_incoming/windows`, `_incoming/musicgrabber`) plus the legacy
    `<library>/unsorted`. Derived from config, never hardcoded —
    otherwise the doctor counts staging files as orphans.
    """
    from .scan import is_audio
    from .paths import incoming_path

    trash = os.path.normcase(os.path.join(directory, "_trash") + os.sep)
    zones = [os.path.normcase(incoming_path()) + os.sep,
             os.path.normcase(os.path.join(directory, "unsorted")) + os.sep]
    orphans: list[str] = []
    incoming: list[str] = []
    for dirpath, dirnames, filenames in os.walk(directory):
        norm = os.path.normcase(dirpath + os.sep)
        if norm.startswith(trash):
            dirnames[:] = []
            continue
        bucket = incoming if any(norm.startswith(z) for z in zones) else orphans
        for name in filenames:
            if not is_audio(name):
                continue
            full = os.path.normcase(os.path.abspath(os.path.join(dirpath, name)))
            if full not in db_paths:
                bucket.append(os.path.join(dirpath, name))
    return orphans, incoming


def _backfill(what: str, args: list[str]) -> str | None:
    """Run a beets CLI backfill (fetchart/lastgenre) in a fresh process."""
    print(f"backfill: beets {' '.join(args)} ...")
    try:
        r = subprocess.run(
            [sys.executable, "-m", "beets", *args],
            env=BEETS_ENV, capture_output=True, text=True,
            errors="replace", timeout=3600,
        )
    except subprocess.TimeoutExpired:
        return f"{what} backfill timed out"
    if r.returncode != 0:
        return f"{what} backfill failed: {(r.stderr or r.stdout or '')[:300]}"
    return None


PLEX_AUDIT_TIMEOUT = 5  # doctor --quick is the batch integrity gate


def plex_section_findings(library_root: str) -> list[dict] | None:
    """Plex sections that enclose the library (EPIC 14.7). None when Plex
    is not configured or does not answer — a report-only check must never
    turn an unreachable server into a doctor failure, nor into a 20 s wait
    in the batch integrity gate."""
    from . import plex as plex_mod

    try:
        cfg = plex_mod.plex_config()
        if not cfg:
            return None
        return plex_mod.overlapping_sections(
            plex_mod.all_sections(cfg, timeout=PLEX_AUDIT_TIMEOUT),
            library_root)
    except Exception:
        return None


def plex_section_lines(findings: list[dict] | None,
                       library_root: str) -> tuple[str, list[str]]:
    """Report parts for the section audit: the summary table row and the
    listing with the manual fix (empty when there is nothing to list)."""
    if findings is None:
        return ("| plex sections enclosing the library "
                "| n/a (plex not configured or unreachable) |", [])
    row = f"| plex sections enclosing the library | {len(findings)} |"
    if not findings:
        return row, []
    listing = ["", f"## Plex sections enclosing the library ({len(findings)})",
               "", f"The music library lives in `{library_root}`. Each of these "
               "sections scans the whole tree on every scheduled run and on "
               "every write to `beets-library.db` it sees — permanent CPU and "
               "log load, and its scans never finish:", ""]
    for f in findings:
        listing.append(f"- `{f['section']}` ({f['type']}): `{f['location']}` — "
                       f"{f['reason']}")
    listing += ["", "Fix (manual, Plex Web → Settings → Libraries → edit the "
                "library → Folders): bound the section to its own folder. "
                "See PI-SETUP.md 5.7d."]
    return row, listing


def plex_ignore_findings() -> list[str] | None:
    """Patterns missing from the library's .plexignore (story 5.4): the
    music section stands on the library root and, without the file,
    indexes the staging, quarantine and backup folders inside it. None
    when Plex is not configured. A file read — nothing that can make
    `doctor --quick` wait."""
    from . import plex as plex_mod

    if plex_mod.plex_config() is None:
        return None
    return plex_mod.plexignore_missing()


def plex_ignore_lines(missing: list[str] | None) -> tuple[str, list[str]]:
    """Report parts for the .plexignore check: the summary table row and
    the listing with the fix (empty when nothing is missing)."""
    if missing is None:
        return ("| plex ignore file (.plexignore) | n/a (plex not configured) |", [])
    row = f"| plex ignore file (.plexignore) | {len(missing)} pattern(s) missing |"
    if not missing:
        return row, []
    from . import plex as plex_mod

    state = (f"`.plexignore` in the library root does not carry: "
             + ", ".join(f"`{p}`" for p in missing)
             if plex_mod.plexignore_exists() else
             "there is no `.plexignore` in the library root (missing: "
             + ", ".join(f"`{p}`" for p in missing) + ")")
    listing = ["", f"## Plex indexes the library's system folders "
               f"({len(missing)} pattern(s) missing)", "",
               state + ". Without them the music section lists the staging, "
               "quarantine and backup folders as if they were library "
               "(live 15.12.2026: about a third of what Plexamp listed was "
               "trashed or staged).", "",
               "Fix: the next `musik ingest` run writes the missing "
               "patterns; `musik doctor --fix` does it now."]
    return row, listing


def _fix_plexignore() -> list[str]:
    """--fix: write the missing .plexignore patterns (story 5.4)."""
    from . import plex as plex_mod

    try:
        return plex_mod.ensure_plexignore()
    except Exception as e:  # a repair must never stop the report
        print(f"Plex: .plexignore could not be written ({e})")
        return []


def cmd_doctor(fix: bool = False, quick: bool = False, limit: int | None = None) -> int:
    from .fetch import tool_versions

    tools = tool_versions()
    for name, ver in tools.items():
        print(f"fetch tool {name}: {ver if ver else 'MISSING'}")

    lib = engine.open_library()
    items = list(lib.items())
    albums = list(lib.albums())

    audio_items = items
    audio_note = ""
    if limit and limit < len(items):
        step = max(1, len(items) // limit)
        audio_items = items[::step][:limit]
        audio_note = f"decode test limited to {len(audio_items)} of {len(items)} files (spot check)"

    dead: list[tuple[int, str]] = []  # (item id, printable path)
    long_paths: list[str] = []
    db_paths: set[str] = set()
    for item in items:
        path = os.fsdecode(item.path)
        if len(path) > LONG_PATH_LIMIT:
            long_paths.append(path)
        # openable(): >260-char paths exist (beets syspaths them); without
        # the prefix a healthy file would read as dead and --fix would
        # remove its DB row.
        if os.path.isfile(openable(path)):
            db_paths.add(os.path.normcase(os.path.abspath(path)))
        else:
            dead.append((item.id, f"{path}  ({item.artist} - {item.title})"))

    orphans, incoming = find_orphans(os.fsdecode(lib.directory), db_paths)

    # EPIC 14.7: config finding on the Plex side — a section over the
    # library root makes its scanner walk the music tree constantly
    plex_findings = plex_section_findings(os.fsdecode(lib.directory))
    # story 5.4: without .plexignore the music section indexes the
    # staging/quarantine/backup folders inside the library root
    plex_ignore = plex_ignore_findings()

    missing_art = [a for a in albums
                   if not a.artpath or not os.path.isfile(openable(os.fsdecode(a.artpath)))]
    missing_genre = [a for a in albums if not getattr(a, "genres", None)]

    ok_cache = (state_mod.load().get("meta") or {}).get("doctor_ok") or {}
    corrupt, skip_notes, new_cache = check_audio(audio_items, ok_cache, quick)

    # persist the pass-cache (only files seen healthy this run survive)
    st = state_mod.load()
    st.setdefault("meta", {})["doctor_ok"] = new_cache
    st.setdefault("meta", {})["doctor_last_run"] = time.time()
    state_mod.save(st)

    fixed: list[str] = []
    if fix:
        for iid, _ in dead:
            item = lib.get_item(iid)
            if item is not None:
                item.remove(delete=False)
        if dead:
            fixed.append(f"removed {len(dead)} dead DB row(s)")
        err = _backfill("fetchart", ["fetchart", "artpath:"]) if missing_art else None
        if err:
            fixed.append(err)
        elif missing_art:
            fixed.append(f"fetchart backfill run for {len(missing_art)} album(s)")
        # no -f: without it lastgenre only fills albums that have NO genre
        # (with -f it force-overwrites and WIPES genres when last.fm has
        # no page for an album — burned us once, see tools/restore_genres…)
        # `genres:` not `genre:` — beets 2.14 renamed the column
        # (NUL-separated list); the old query aborted the backfill with
        # "field is deprecated" (Befund 16.12.)
        err = _backfill("lastgenre", ["lastgenre", "genres:"]) if missing_genre else None
        if err:
            fixed.append(err)
        elif missing_genre:
            fixed.append(f"lastgenre backfill run for {len(missing_genre)} album(s)")
        wrote = _fix_plexignore()
        if wrote:
            fixed.append(f".plexignore: added {', '.join(wrote)}")
            plex_ignore = []

    plex_row, plex_listing = plex_section_lines(
        plex_findings, os.fsdecode(lib.directory))
    ignore_row, ignore_listing = plex_ignore_lines(plex_ignore)
    problems = (len(dead) + len(orphans) + len(corrupt)
                + len(missing_art) + len(missing_genre)
                + len(plex_findings or []) + len(plex_ignore or []))
    lines = [
        "# Doctor report",
        "",
        f"Run: {time.strftime('%Y-%m-%d %H:%M:%S')}"
        f"{' (quick)' if quick else ''}{' (fix)' if fix else ''}",
        "",
        "| check | result |", "|---|---|",
        f"| items / albums | {len(items)} / {len(albums)} |",
        plex_row,
        ignore_row,
        f"| dead DB rows (file gone) | {len(dead)} |",
        f"| orphan audio files (no DB row) | {len(orphans)} |",
        f"| incoming files in staging (not yet imported) | {len(incoming)} |",
        f"| corrupt files (decode test) | {len(corrupt)} |",
        f"| albums missing art | {len(missing_art)} |",
        f"| albums missing genre | {len(missing_genre)} |",
        f"| items over {LONG_PATH_LIMIT} chars | {len(long_paths)} |",
    ]
    for name, ver in tools.items():
        lines.append(f"| fetch tool {name} | {ver if ver else 'MISSING (musik fetch disabled — re-run install)'} |")
    if audio_note:
        lines.append(f"| {audio_note} | - |")
    if fix:
        lines += ["", "## Fix actions", ""]
        lines += [f"- {f}" for f in fixed] or ["- nothing needed fixing"]

    def listing(title: str, entries: list, cap: int = 50) -> None:
        nonlocal lines
        if not entries:
            return
        lines += ["", f"## {title} ({len(entries)})", ""]
        lines += [f"- `{e}`" for e in entries[:cap]]
        if len(entries) > cap:
            lines.append(f"- ... and {len(entries) - cap} more")

    listing("Dead DB rows", dead)
    listing("Orphan audio files", orphans)
    if incoming:
        lines += ["", f"## Incoming files in staging — not yet imported "
                      f"({len(incoming)})", "",
                  "Run `musik scan --root \"<incoming-root>\"` + import to process these."]
        lines += [f"- `{e}`" for e in incoming[:15]]
        if len(incoming) > 15:
            lines.append(f"- ... and {len(incoming) - 15} more")
    listing("Corrupt files", corrupt)
    listing("Albums missing art", [f"{a.albumartist} - {a.album}" for a in missing_art])
    listing("Albums missing genre", [f"{a.albumartist} - {a.album}" for a in missing_genre])
    listing(f"Paths over {LONG_PATH_LIMIT} chars", long_paths)
    lines += plex_listing
    lines += ignore_listing

    path = os.path.join(reports_dir(), "doctor-report.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")

    print(f"\ndoctor: {problems} issue(s) found"
          f"{'' if fix else ' (report only — use --fix to repair)'}")
    print("doctor report:", path)
    return 0
