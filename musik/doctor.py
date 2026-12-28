"""Library health check (`musik doctor`).

Report-only by default; writing happens only with --fix:
- dead DB rows (file gone) — removed with --fix
- orphan audio files under the library root that no DB row knows
- FLAC decode tests and fingerprint samples for other formats
  with a positive cache keyed by file version and check method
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
from . import integrity

FLAC_EXE = os.path.join(BIN_DIR, "flac.exe")
AUDIO_TIMEOUT = 120
LONG_PATH_LIMIT = 240
BEETS_ENV = {**os.environ, "BEETSDIR": PROJECT_DIR}


def _audio_tool(bundled, name):
    if os.name == "nt" and os.path.isfile(bundled):
        return bundled
    return shutil.which(name)


def _decode_test(exe: str, args: list[str], path: str, *, fingerprint=False) -> str | None:
    """Return a diagnostic on rejection. Tool failures raise OSError."""
    try:
        r = subprocess.run(
            [exe, *args, openable(path)], timeout=AUDIO_TIMEOUT,
            capture_output=True, text=True, errors="replace",
        )
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError(f"timeout after {AUDIO_TIMEOUT}s") from exc
    if r.returncode == 0:
        if fingerprint and not any(line.startswith("FINGERPRINT=") and line[12:].strip()
                                   for line in r.stdout.splitlines()):
            raise OSError("no fingerprint returned")
        return None
    out = (r.stderr or r.stdout or "").strip().replace("\n", " ")
    return (out or f"exit code {r.returncode}")[:200]


def _cache_key(path: str, method: str) -> str:
    st = os.stat(openable(path))
    return f"{method}:{st.st_dev}:{st.st_ino}:{st.st_size}:{st.st_mtime_ns}:{st.st_ctime_ns}"


def check_audio(items, ok_cache: dict, quick: bool, *, stats=None) -> tuple[list[str], list[str], dict]:
    """Return failed checks, untested paths with reasons, and verified passes."""
    flac = _audio_tool(FLAC_EXE, "flac")
    fpcalc = _audio_tool(FPCALC, "fpcalc")
    corrupt, notes, new_cache = [], [], {}
    counts = {"flac": 0, "fpcalc": 0, "cached": 0}
    for item in items:
        path = os.fsdecode(item.path)
        name = os.path.normcase(path)
        is_flac = path.lower().endswith(".flac")
        tool, exe = ("flac", flac) if is_flac else ("fpcalc", fpcalc)
        method = "flac-test-v1" if is_flac else "fpcalc-sample-v1"
        try:
            key = _cache_key(path, method)
            if not exe:
                notes.append(f"{path} — {tool} missing")
                continue
            if quick and ok_cache.get(name) == key:
                new_cache[name] = key
                counts["cached"] += 1
                continue
            args = ["-t", "--totally-silent"] if is_flac else []
            err = _decode_test(exe, args, path, fingerprint=not is_flac)
            if key != _cache_key(path, method):
                notes.append(f"{path} — changed during {tool} check")
                continue
        except OSError as exc:
            notes.append(f"{path} — {tool}: {exc}")
            continue
        counts[tool] += 1
        if err:
            corrupt.append(f"{path} — {tool}: {err}")
            print(f"  FAILED: {corrupt[-1]}")
        else:
            new_cache[name] = key
        checked = counts["flac"] + counts["fpcalc"]
        if checked % 250 == 0:
            print(f"  ... {checked} audio checks, {len(corrupt)} failed so far")
    if stats is not None:
        stats.update(counts)
    print(f"audio: {counts['flac']} FLAC decode tests, {counts['fpcalc']} fingerprint samples, "
          f"{counts['cached']} cache hits, {len(notes)} untested, {len(corrupt)} failed")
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

    try:
        lib, identity = integrity.open_checked()
        items = list(lib.items())
        findings = integrity.inspect_items(lib, identity, items)
    except integrity.CHECK_ERRORS as exc:
        print(f"doctor: cannot verify library: {exc}")
        return 1
    albums = list(lib.albums())

    audio_items = items
    audio_note = ""
    if limit and limit < len(items):
        step = max(1, len(items) // limit)
        audio_items = items[::step][:limit]
        audio_note = f"audio checks limited to {len(audio_items)} of {len(items)} files (spot check)"

    dead = [(item.id, f"{findings.missing[item.id]}  ({item.artist} - {item.title})")
            for item in items if item.id in findings.missing]
    long_paths = [os.fsdecode(i.path) for i in items
                  if i.path and len(os.fsdecode(i.path)) > LONG_PATH_LIMIT]
    orphans, incoming = find_orphans(os.fsdecode(lib.directory), findings.present)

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
    audio_stats = {}
    corrupt, skip_notes, new_cache = check_audio(audio_items, ok_cache, quick, stats=audio_stats)

    # persist the pass-cache (only files seen healthy this run survive)
    st = state_mod.load()
    st.setdefault("meta", {})["doctor_ok"] = new_cache
    st.setdefault("meta", {})["doctor_last_run"] = time.time()
    state_mod.save(st)

    fixed: list[str] = []
    if fix:
        with integrity.repair(lib, identity, findings) as allowed:
            if allowed:
                if findings.removed:
                    fixed.append(f"removed {findings.removed} dead DB row(s)")
                if _backfills(missing_art, missing_genre, fixed):
                    plex_ignore = []
            else:
                fixed.append("repair blocked — see verification errors")

    for error in findings.errors[:10]:
        print("doctor: verification error:", error)
    plex_row, plex_listing = plex_section_lines(
        plex_findings, os.fsdecode(lib.directory))
    ignore_row, ignore_listing = plex_ignore_lines(plex_ignore)
    problems = (len(dead) + len(findings.errors) + len(orphans) + len(corrupt)
                + len(skip_notes) + len(missing_art) + len(missing_genre)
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
        f"| FLAC decode tests | {audio_stats['flac']} |",
        f"| fingerprint samples (partial audio only) | {audio_stats['fpcalc']} |",
        f"| cached audio checks | {audio_stats['cached']} |",
        f"| untested audio files | {len(skip_notes)} |",
        f"| failed audio checks | {len(corrupt)} |",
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
    listing("Verification errors", findings.errors)
    listing("Orphan audio files", orphans)
    if incoming:
        lines += ["", f"## Incoming files in staging — not yet imported "
                      f"({len(incoming)})", "",
                  "Run `musik scan --root \"<incoming-root>\"` + import to process these."]
        lines += [f"- `{e}`" for e in incoming[:15]]
        if len(incoming) > 15:
            lines.append(f"- ... and {len(incoming) - 15} more")
    listing("Failed audio checks", corrupt)
    listing("Untested audio files", skip_notes)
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
    return int(bool(dead or findings.errors))


def _backfills(missing_art, missing_genre, fixed):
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
    return bool(wrote)
