"""Import engine: turn scanned units into a tagged, organized library.

Real mode drives one beets ImportSession per unit (album or singleton),
deciding automatically where confidence is high and recording everything
else for review. Dry-run mode performs the exact same lookups and
decisions but never touches the database or files.
"""

import os
import time
from contextlib import closing, contextmanager

from . import state as state_mod
from . import trash as trash_mod
from .paths import musik_config
from .scan import is_audio
from .session import (
    Decider,
    MusikSession,
    NetworkErrorRecorder,
    aggregate_unit_status,
)

netrec = NetworkErrorRecorder()

_BEETS_READY = False


def setup_beets() -> None:
    """Load beets config + plugins once per process."""
    global _BEETS_READY
    if _BEETS_READY:
        return
    from beets import plugins as beets_plugins

    netrec.install()
    beets_plugins.load_plugins()
    # Non-autotag sessions bypass import_task_choice. For regular imports
    # wait for the decision so matching still sees the unmodified source.
    years = beets_plugins.BeetsPlugin("musik_asis_year")
    years.register_listener("import_task_created", fill_empty_original_years)
    years.register_listener("import_task_choice", fill_empty_original_years)
    years.register_listener("import_task_files", write_import_dates)
    _BEETS_READY = True


def library_paths() -> tuple[str, str]:
    """Effective DB and music directory, without opening or migrating the DB."""
    from beets import config as beets_config

    return (beets_config["library"].as_filename(),
            beets_config["directory"].as_filename())


def open_library(*, db_path=None):
    """Open the beets library DB + directory — the ONE library factory
    (Story 6.3: zuvor 14 baugleiche Konstruktionen in 10 Modulen). Callers
    that must not pay the plugin load can call setup_beets() themselves;
    open_library is idempotent in that regard."""
    setup_beets()
    from beets.library import Library

    configured, directory = library_paths()
    return Library(db_path or configured, directory)


@contextmanager
def library_snapshot(*, temp_dir=None):
    """Keep beets startup migrations off the original DB, including WAL data."""
    import sqlite3
    import tempfile
    from pathlib import Path

    setup_beets()
    database, _ = library_paths()
    uri = Path(database).absolute().as_uri() + "?mode=ro"
    with tempfile.TemporaryDirectory(prefix="musik-dry-", dir=temp_dir) as folder:
        copy = os.path.join(folder, "library.db")
        with closing(sqlite3.connect(uri, uri=True)) as src, closing(sqlite3.connect(copy)) as dst:
            src.backup(dst)
        lib = open_library(db_path=copy)
        try:
            yield lib
        finally:
            lib._close()


def compact_date(year, month=0, day=0):
    """Split YYYYMMDD only when the calendar and any existing fields agree."""
    from datetime import date

    if not year or not 10000000 <= year <= 99999999:
        return None
    try:
        value = date(year // 10000, year // 100 % 100, year % 100)
    except ValueError:
        return None
    if (month and month != value.month) or (day and day != value.day):
        return None
    return value


def write_import_dates(session, task) -> None:
    """As-is bypasses beets' tag writer. Only edit changed dates after filing."""
    from mediafile import MediaFile

    if not getattr(task, "_musik_dates", None) or not session.config["write"].get(bool):
        return
    imported = {id(it) for it in task.imported_items()}
    for item, changes in task._musik_dates:
        if id(item) not in imported or not item.id:
            continue
        if os.path.islink(item.path) or os.stat(item.path).st_nlink > 1:
            continue
        audio = MediaFile(os.fsdecode(item.path))
        for field, value in changes.items():
            setattr(audio, field, value)
        audio.save()
        item.mtime = item.current_mtime()
        item.store()


def fill_empty_original_years(session, task) -> None:
    """Set the fallback only on incoming as-is items, before beets adds
    their rows and computes destinations. Never scan or move held items."""
    from beets.importer.actions import Action

    if not isinstance(session, MusikSession):
        return
    if session.config["autotag"] and task.choice_flag != Action.ASIS:
        return
    for item in task.items:
        if item.id:
            continue
        changes = {}
        for prefix in ("", "original_"):
            value = compact_date(item[prefix + "year"], item[prefix + "month"],
                                 item[prefix + "day"])
            if value:
                item[prefix + "year"] = value.year
                item[prefix + "month"] = value.month
                item[prefix + "day"] = value.day
                changes[prefix + "date"] = value
        if changes:
            if not hasattr(task, "_musik_dates"):
                task._musik_dates = []
            task._musik_dates.append((item, changes))
        if not item.original_year and item.year and 0 < item.year <= 9999:
            item.original_year = item.year


def first_mbid(value: str) -> str:
    """beets speichert Mehrfach-IDs semikolongetrennt; der erste Eintrag
    ist der primäre Credit (Story 6.3: eine Quelle statt dreier Split-
    Ketten in bot/releases/similar)."""
    return (value or "").strip().split(";")[0].strip()


def preflight() -> dict:
    """Check MusicBrainz reachability and the Discogs token.

    Returns {'musicbrainz': bool, 'discogs': bool, 'notes': [...]}.
    """
    setup_beets()
    from beets import plugins as beets_plugins

    out = {"musicbrainz": False, "discogs": False, "notes": []}

    import requests

    try:
        r = requests.get(
            "https://musicbrainz.org/ws/2/release",
            params={"query": "artist:ramones", "fmt": "json", "limit": 1},
            headers={"User-Agent": "musik/0.1 (beets-based tagger)"},
            timeout=15,
        )
        out["musicbrainz"] = r.status_code == 200
        if not out["musicbrainz"]:
            out["notes"].append(f"MusicBrainz answered HTTP {r.status_code}")
    except Exception as exc:
        out["notes"].append(f"MusicBrainz unreachable: {exc}")

    discogs = next(
        (
            p
            for p in beets_plugins.find_plugins()
            if getattr(p, "data_source", "").lower() == "discogs"
        ),
        None,
    )
    if discogs is None:
        out["notes"].append(
            "Discogs plugin not loaded (auth from discogs_token.json failed?)"
        )
    else:
        try:
            _ = discogs.discogs_client.search("ramones", type="release")[0]
            out["discogs"] = True
        except Exception as exc:
            out["notes"].append(f"Discogs token check failed: {exc}")

    beatport = next(
        (
            p
            for p in beets_plugins.find_plugins()
            if getattr(p, "data_source", "") == "Beatport"
        ),
        None,
    )
    if beatport is not None:
        out["beatport"] = False
        try:
            from . import beatport as beatport_mod

            # An expired access token would push the plugin into its
            # interactive fallback; refresh it before anything loads it.
            beatport_mod.ensure_fresh_token(log=beatport._log)

            import json as _json

            from beetsplug.beatport4.client import Beatport4Client
            from beetsplug.beatport4.models import BeatportOAuthToken

            token = None
            try:
                with open(beatport._tokenfile(), encoding="utf-8") as fh:
                    token = BeatportOAuthToken.from_api_response(
                        _json.load(fh)
                    )
            except Exception:
                token = None
            client = Beatport4Client(
                log=beatport._log,
                client_id=beatport.config["client_id"].get(),
                username=beatport.config["username"].get(),
                password=beatport.config["password"].get(),
                beatport_token=token,
            )
            client.get_my_account()
            out["beatport"] = True
        except Exception as exc:
            out["notes"].append(f"Beatport auth check failed: {exc}")

    return out


def build_decider(unit: dict | None = None, forced: dict | None = None,
                  lib=None) -> Decider:
    cfg = musik_config()
    forced = forced or {}
    return Decider(
        netrec,
        float(cfg["auto_accept_distance"]),
        int(cfg["review_candidates"]),
        forced_album_id=forced.get("album_id"),
        forced_track_id=forced.get("track_id"),
        override_artist=forced.get("artist"),
        override_album=forced.get("album"),
        unit=unit,
        lib=lib,
    )


def trash_unreadable(unit: dict, context: str) -> int:
    """Only archive confirmed, unchanged defects from the scan."""
    from .scan import defer_read, verify_exclusions

    bad = unit.get("unreadable_files") or []
    if not bad or not verify_exclusions(unit):
        return 0
    try:
        moved = trash_mod.trash_files(
            bad, "corrupt", f"audio format error ({context}: {unit['path']})",
            expected=unit["corrupt_evidence"],
        )
        if len(moved) != len(bad):
            raise OSError("incomplete quarantine")
    except OSError as exc:
        defer_read(unit, unit["path"], str(exc))
        return 0
    trash_mod.prune_empty_dirs(bad, unit["import_path"])
    return len(bad)


def run_unit_dry(unit: dict, decider: Decider) -> dict:
    """Lookups + decisions only; nothing is written anywhere."""
    setup_beets()
    from beets.autotag import tag_album, tag_item
    from beets.importer.tasks import ImportTask, SingletonImportTask
    from beets.library import Item

    if unit.get("singleton") or unit.get("split_into_singletons"):
        results = []
        for f in unit["files"]:
            task = SingletonImportTask(None, Item.from_path(os.fsencode(f)))
            task.lookup_candidates([])
            action, record = decider.decide_item(task)
            record["paths"] = [f]
            record["action"] = action
            results.append(record)
    else:
        items = [Item.from_path(os.fsencode(f)) for f in unit["files"]]
        task = ImportTask(None, [os.fsencode(unit["import_path"])], items)
        task.lookup_candidates([])
        action, record = decider.decide_album(task)
        record["paths"] = [unit["import_path"]]
        record["action"] = action
        results = [record]

    status, reason = aggregate_unit_status(unit, results)
    return {"status": status, "reason": reason, "results": results}


def run_unit_real(lib, unit: dict, decider: Decider) -> dict:
    """Full pipeline for one unit: decide, apply, move, write, fetch art."""
    from .scan import verify_exclusions

    if not verify_exclusions(unit):
        return {"status": "error", "reason": unit["reason"], "results": []}
    setup_beets()
    singletons = bool(unit.get("singleton") or unit.get("split_into_singletons"))
    session = MusikSession(lib, decider, [unit["import_path"]], singletons)
    try:
        session.run()
    finally:
        pass

    # Corrupt files the scan excluded never import; archive them now so
    # their folder can empty out and cleanup can remove it.
    trash_unreadable(unit, "import")
    if unit.get("read_errors"):
        return {"status": "error", "reason": unit["reason"], "results": session.results}

    # New files that lost a duplicate comparison go to _trash.
    if session.duplicate_losers:
        detail = f"lost duplicate comparison ({unit['path']})"
        session.archive_duplicates(unit, detail)

    if session.deferred_duplicate:
        return {"status": "review", "reason": session.deferred_duplicate,
                "results": session.results}

    # Unmapped local tracks (extra files vs the matched release) are
    # archived so the library stays complete and auditable.
    if session.extra_files:
        detail = f"unmapped track, matched release for {unit['path']}"
        present = [f for f in session.extra_files if os.path.isfile(f)]
        trash_mod.trash_files(present, "unmapped-track", detail)
        trash_mod.prune_empty_dirs(present, unit["import_path"])

    status, reason = aggregate_unit_status(unit, session.results)
    outcome = {"status": status, "reason": reason, "results": session.results}
    if session.extra_files:
        outcome["unmapped_files"] = list(session.extra_files)

    # A guard-ignored unit (e.g. VA compilation redundant, Story 10.5)
    # never imports; archive its audio so the dropzone self-cleans and
    # cleanup can remove the folder.
    if status == "ignored":
        present = [
            os.fsdecode(f) for f in (unit.get("files") or [])
            if os.path.isfile(os.fsdecode(f))
        ]
        if present:
            trash_mod.trash_files(
                present, "va-redundant",
                f"VA compilation redundant ({unit['path']})",
            )
            trash_mod.prune_empty_dirs(present, unit["import_path"])
    return outcome


def _protocol_lines(unit: dict, results: list[dict]) -> tuple[list[str], str]:
    """Per-file protocol lines + a one-line summary for an imported unit."""
    source = (unit.get("chosen") or {}).get("source") or "MusicBrainz"
    lines: list[str] = []
    direct = enhanced = unmapped = 0
    for r in results:
        for e in r.get("file_map") or []:
            if e.get("kind") == "unmapped":
                unmapped += 1
                lines.append(f"  [unmapped]  {e.get('file')} -> _trash\\unmapped-track")
                continue
            title = e.get("title") or "?"
            lines.append(f"  [{e.get('kind', '?'):<8}] {e.get('file')} -> '{title}'")
            if e.get("kind") == "direct":
                direct += 1
            else:
                enhanced += 1
    if unit.get("status") == "asis" and not lines:
        for f in unit.get("files", []):
            lines.append(f"  [as-is   ] {os.path.basename(f)} (own tags)")
        summary = (
            f"{len(unit.get('files', []))} file(s) imported with their own tags "
            "(no suitable MusicBrainz match)"
        )
        return lines, summary
    total = direct + enhanced
    summary = (
        f"{total} file(s): {direct} direct {source} match(es), "
        f"{enhanced} enhanced-acceptance"
        + (f", {unmapped} unmapped -> _trash" if unmapped else "")
    )
    return lines, summary


def release_kind(unit: dict, outcome: dict | None = None) -> str:
    """Album / ep / single / compilation / mix for the session summary.
    Matched releases report their own albumtype; own-tag imports use a
    track-count heuristic."""
    if "onefile-live" in (unit.get("hints") or []):
        return "mix"
    at = None
    for r in (outcome or {}).get("results", []):
        # albumtype lives inside the chosen-candidate record (chosen_info)
        at = (r.get("chosen") or {}).get("albumtype") or at
    if at in ("album", "ep", "single", "compilation"):
        return at
    n = unit.get("n_files", 0)
    if n <= 1:
        return "single"
    if n <= 6:
        return "ep"
    return "album"


def _decision_type(unit: dict, outcome: dict) -> str:
    """direct / enhanced / own-tags / undecided / failed / duplicate."""
    status = unit.get("status")
    if status in ("auto", "review-apply"):
        fm = (outcome.get("results") or [{}])[0].get("file_map") or []
        kinds = {e.get("kind") for e in fm}
        return "enhanced" if "enhanced" in kinds else "direct"
    if status == "asis":
        return "own-tags"
    if status in ("review", "unmatched"):
        return "undecided"
    if status == "network":
        return "deferred"
    if status == "duplicate":
        return "duplicate"
    return "failed"


def merge_result(unit: dict, outcome: dict) -> None:
    unit["status"] = outcome["status"]
    unit["reason"] = outcome.get("reason", "")
    unit["updated"] = time.time()
    unit["decision_kind"] = release_kind(unit, outcome)
    unit["decision_type"] = _decision_type(unit, outcome)
    if outcome.get("unmapped_files"):
        unit["unmapped_files"] = outcome["unmapped_files"]
    if unit.get("singleton") or unit.get("split_into_singletons"):
        unit["file_results"] = [
            {
                k: r.get(k)
                for k in ("paths", "status", "reason", "chosen", "candidates", "guessed")
            }
            for r in outcome.get("results", [])
        ]
    else:
        if not outcome.get("results") or unit.get("read_errors"):
            return  # preserve the unit-level error instead of a partial result
        r = outcome["results"][0]
        unit["chosen"] = r.get("chosen")
        unit["candidates"] = r.get("candidates")
        unit["guessed"] = r.get("guessed")
        unit["reason"] = r.get("reason", "")


def _select(state: dict, statuses: list[str] | None, limit: int | None,
            only: str | None, excludes: list[str] | None = None) -> list[dict]:
    excl = [state_mod.norm_key(e) for e in (excludes or []) if e]
    sel = []
    want = state_mod.norm_key(only) if only else None
    for u in state_mod.units(state).values():
        if u.get("read_errors") or u.get("source") == "upgrade":
            continue  # only the owning batch may submit this file for as-is
        upath = state_mod.norm_key(u["path"])
        if want:
            ipath = state_mod.norm_key(u.get("import_path") or u["path"])
            # Exact unit match, or any unit underneath a given folder.
            if want not in (upath, ipath) and not state_mod.path_under(
                upath, want
            ):
                continue
        if any(state_mod.path_under(upath, e) for e in excl):
            continue
        if statuses and u.get("status") not in statuses:
            continue
        sel.append(u)
    sel.sort(key=lambda u: u["path"])
    if limit:
        sel = sel[:limit]
    return sel


def _unit_label(u: dict) -> str:
    chosen = u.get("chosen") or {}
    if chosen.get("artist") or chosen.get("album"):
        return f"{chosen.get('artist', '?')} - {chosen.get('album') or chosen.get('track_title', '?')}"
    return os.path.basename(u["import_path"])


_METADATA_SOURCES = {"musicbrainz", "discogs", "beatport4", "deezer", "spotify"}


def restrict_sources(allowed: list[str] | None) -> None:
    """Limit the metadata source plugins beets loads.

    Must run before setup_beets(). Sources not named in `allowed` are
    dropped from the plugin list; enrichment plugins (chroma, fetchart,
    lastgenre, ...) always stay. Used for singleton passes where discogs
    would write release-level album data into singles. `allowed=[]`
    removes ALL metadata sources (asis imports need none); `None` keeps
    everything.
    """
    if allowed is None:
        return
    from beets import config as beets_config

    allowed_set = {a.strip().lower() for a in allowed if a.strip()}
    plugins = list(beets_config["plugins"].as_str_seq())
    kept = [
        p for p in plugins
        if p.lower() not in _METADATA_SOURCES or p.lower() in allowed_set
    ]
    beets_config["plugins"] = kept


def cmd_import(dry_run: bool = False, statuses: list[str] | None = None,
               limit: int | None = None, only: str | None = None,
               excludes: list[str] | None = None,
               sources: list[str] | None = None,
               rounds: int | None = None, quiet: bool = False) -> int:
    restrict_sources(sources)
    setup_beets()
    cfg = musik_config()
    rounds = rounds if rounds is not None else int(cfg["retry_rounds"])
    cooldown = float(cfg["retry_cooldown_seconds"])

    st = state_mod.load()
    selected = _select(st, statuses or ["pending"], limit, only, excludes)
    if not selected:
        print("nothing to import for the given filters")
        return 0

    pf = preflight()
    pf_line = (
        f"preflight: musicbrainz={'ok' if pf['musicbrainz'] else 'FAIL'}"
        f" discogs={'ok' if pf['discogs'] else 'FAIL'}"
    )
    if "beatport" in pf:
        pf_line += f" beatport={'ok' if pf['beatport'] else 'FAIL'}"
    print(pf_line)
    for n in pf["notes"]:
        print("  note:", n)
    if dry_run:
        print(f"DRY RUN: {len(selected)} units (no files or DB touched)")

    lib = None
    if not dry_run:
        lib = open_library()

    done = 0
    for i, unit in enumerate(selected, 1):
        if unit.get("status") in ("auto", "duplicate", "ignored"):
            continue
        netrec.clear()
        decider = build_decider(unit, lib=lib)
        label = _unit_label(unit)
        try:
            if dry_run:
                outcome = run_unit_dry(unit, decider)
                # Dry run: record previews to state without final statuses.
                unit["dryrun"] = {
                    "status": outcome["status"],
                    "reason": outcome.get("reason", ""),
                }
                first = (outcome.get("results") or [{}])[0]
                unit["chosen"] = first.get("chosen")
                unit["candidates"] = first.get("candidates") or unit.get("candidates")
                state_mod.set_status(unit, unit.get("status", "pending"),
                                     f"dry-run: {outcome['status']}")
            else:
                if unit.get("meta_files"):
                    from .scan import enrich_from_meta_files

                    n = enrich_from_meta_files(unit)
                    if n:
                        print(f"[{i}/{len(selected)}] nfo      {label}: "
                              f"{n} file(s) completed from .nfo/.txt tracklist")
                outcome = run_unit_real(lib, unit, decider)
                merge_result(unit, outcome)
                state_mod.set_status(unit, outcome["status"],
                                     outcome.get("reason", ""))
        except KeyboardInterrupt:
            state_mod.save(st)
            print("\ninterrupted — state saved; rerun the same command to resume")
            return 130
        except Exception as exc:
            import traceback

            traceback.print_exc()
            state_mod.set_status(unit, "error", f"{type(exc).__name__}: {exc}")
            print(f"[{i}/{len(selected)}] ERROR  {unit['import_path']}: {exc}")

        state_mod.save(st)
        done += 1
        if not quiet:
            print(
                f"[{i}/{len(selected)}] {unit['status']:<10} {label}"
                + (f"  ({unit['reason'][:90]})" if unit.get("reason") and unit["status"] not in ("auto",) else "")
            )
            if unit["status"] in ("auto", "asis", "review-apply"):
                lines, summary = _protocol_lines(unit, outcome.get("results", []))
                if lines:
                    for line in lines:
                        print(line)
                    print(f"  -- {summary}")
                    unit["protocol"] = {"summary": summary, "lines": lines}

    # Retry rounds for units whose lookups failed (rate limit / network).
    if not dry_run and rounds > 0:
        for attempt in range(1, rounds + 1):
            # Keep the original limit, root, exclusions and status selection.
            pending = [u for u in selected if u.get("status") == "network"]
            if not pending:
                break
            print(f"retry round {attempt}/{rounds}: {len(pending)} network-deferred units, cooling down {cooldown:.0f}s")
            time.sleep(cooldown)
            for unit in pending:
                netrec.clear()
                decider = build_decider(unit, lib=lib)
                try:
                    outcome = run_unit_real(lib, unit, decider)
                    merge_result(unit, outcome)
                    state_mod.set_status(unit, outcome["status"],
                                         outcome.get("reason", ""))
                except Exception as exc:
                    state_mod.set_status(unit, "error", f"{type(exc).__name__}: {exc}")
                state_mod.save(st)
                print(f"  retry {unit['status']:<10} {_unit_label(unit)}")

    from . import review as review_mod
    from . import report as report_mod

    if dry_run:
        report_mod.write_dryrun_report(st)
    else:
        review_mod.write_review_csv(st)
        review_mod.write_unidentified_csv(st)
        report_mod.write_import_report(st)

    c = state_mod.counts(st)
    print("status counts:", ", ".join(f"{k}={v}" for k, v in sorted(c.items())))
    return 0


def cmd_retry(rounds: int | None = None, include_unmatched: bool = False,
              sources: list[str] | None = None) -> int:
    statuses = ["network"] + (["unmatched"] if include_unmatched else [])
    return cmd_import(statuses=statuses, rounds=rounds or 0, sources=sources)
