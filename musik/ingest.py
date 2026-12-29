"""`musik ingest`: import staged downloader output into the library.

The acquisition engines (MusicGrabber, PI-SETUP Phase 9) write ONLY into
staging areas — beets/musik stays the only writer of the real library.
This command runs the proven fetch import chain minus the download part
over one or more staging roots (config `musik: ingest: roots`; default:
the MusicGrabber staging only; typical addition: the Windows dropzone
`_incoming/windows`, see README "Musik vom Windows-PC"):

    per staging root: scan -> gap-aware pre-pass -> MusicBrainz import
         -> asis fallback -> cleanup -> art/genre backfill
    once per run:    playlist/watchlist build -> Plex refresh -> uploads

Invoked periodically by musik-ingest.timer (every 15 min) so the staging
areas stay transient and nothing enters the library unprocessed. MG's own
Playlists/<Name>/ staging dirs are consumed too (Story 2.2, planned per
root like interrupted fetch jobs). Only completed units are eligible
for source cleanup.
"""

import os
import time


def _outcome(root: str,
             only_new_vs: set | None = None) -> tuple[dict, list[tuple[str, str]]]:
    """Status counts + (artist, album) pairs of imported albums under root.
    only_new_vs: normcased Unit-Keys, die VOR diesem Lauf schon entschieden
    waren — deren Alben zählen nicht (Enrich-Gate, Story 9.7-Befund)."""
    from . import state as state_mod

    rk = state_mod.norm_key(root)
    counts: dict[str, int] = {}
    albums: list[tuple[str, str]] = []
    for key, u in sorted(state_mod.units(state_mod.load()).items()):
        k = state_mod.norm_key(key)
        if not state_mod.path_under(k, rk):
            continue
        counts[u.get("status", "?")] = counts.get(u.get("status", "?"), 0) + 1
        if u.get("status") in ("auto", "asis") and not u.get("singleton") \
                and (only_new_vs is None or k not in only_new_vs):
            # as-is units carry identity in `guessed`/`candidates`; auto
            # album units in file_results->chosen (same logic as the
            # fetch chain's _import_job).
            c = (u.get("chosen")
                 or ((u.get("file_results") or [{}])[0].get("chosen"))
                 or (u.get("candidates") or [{}])[0]
                 or {})
            g = u.get("guessed") or {}
            album = c.get("album") or g.get("album")
            if album:
                albums.append((c.get("artist") or g.get("artist") or "", album))
    return counts, albums


def _configured_roots() -> list[str]:
    """Ingest roots from config `musik: ingest: roots` (list of paths).

    Default when unset: the MusicGrabber staging root only — existing
    setups keep their exact behavior. Typical extension: a Windows
    dropzone next to it (README "Musik vom Windows-PC").
    """
    from .paths import incoming_dir

    try:
        from beets import config as beets_config

        roots = beets_config["musik"]["ingest"]["roots"].get()
    except Exception:
        roots = None
    if isinstance(roots, str):
        roots = [roots]
    if not roots:
        return [os.path.normpath(os.path.join(incoming_dir(), "musicgrabber"))]
    return [os.path.normpath(str(r).strip()) for r in roots if str(r).strip()]


def _activity(phase: str, detail: str = "") -> None:
    """Herzschlag für den Import-Monitor (Story 9.7): die aktuelle
    Phase atomar nach state/ingest-current.json schreiben — der Tab
    zeigt damit, womit der Ingest gerade beschäftigt ist. Best-Effort:
    ein fehlgeschlagenes Schreiben darf den Lauf nie brechen."""
    import json as _json

    from .paths import state_dir

    try:
        d = state_dir()
        os.makedirs(d, exist_ok=True)
        tmp = os.path.join(d, "ingest-current.tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            _json.dump({"phase": phase, "detail": detail,
                        "updated": time.time()}, fh, ensure_ascii=False)
        os.replace(tmp, os.path.join(d, "ingest-current.json"))
    except OSError:
        pass


def cmd_ingest(root: str | None = None) -> int:
    """One ingest run — timer, CLI, bot or upgrade batch (the caller holds
    the ingest.lock). Story 5.6: a run that dies after changing the DB
    leaves the pending scan, no matter who called it."""
    from . import plex as plex_mod

    # 5.6: the run's "did the DB change at all" fingerprint, taken before
    # anything in this run touches the DB (the spool drains first and may
    # import). Imports and pure removals (cleanup, upgrade leftovers) are
    # decided on it, and a scan still pending from an earlier run is
    # caught up.
    with plex_mod.watch_library():
        tok_before = plex_mod._db_token()
        try:
            return _ingest_run(root, tok_before)
        except BaseException:
            plex_mod.defer_sync(tok_before)
            raise


def _ingest_run(root: str | None, tok_before: str | None) -> int:
    # Spooled Monitor-Aktionen zuerst (Story 9.6): hier läuft der ingest.lock
    # bereits (CLI oder Bot-Executor) — der Ingest bleibt die
    # einzige schreibende Instanz und liefert die echten Ergebnisse in die
    # Job-Records, statt dass Aktionen an Dauerbetrieb abprallen.
    from . import spool as spool_mod
    from .playlists import snapshot_ids

    # 14.5: ONE library snapshot for the whole run, taken before anything
    # in this run touches the DB (the spool drains first and may import).
    # It is the "new items" diff for every playlist plan.
    ids_before = snapshot_ids()
    spool_mod.drain_and_execute(log=print)
    _activity("start")
    if root:
        # ad-hoc single root: explicit path, never auto-created
        roots = [os.path.normpath(root)]
    else:
        roots = _configured_roots()
        # configured roots are part of the pipeline contract — they must
        # exist so SMB drops and timers always find them (the Windows
        # dropzone materializes with the first timer run)
        for r in roots:
            os.makedirs(r, exist_ok=True)

    plans: list[dict] = []
    failed: list[tuple[str, BaseException]] = []
    for r in roots:
        try:
            plans += _ingest_one(r, ids_before)
        except Exception as e:
            # 14.5: the per-run tail below (playlist build, Plex refresh,
            # uploads) belongs to the roots that SUCCEEDED too — their
            # staging specs are consumed. Remember the failure, run the
            # tail, then fail the run exactly as loudly as before.
            import traceback
            traceback.print_exc()
            failed.append((r, e))
    # Only cleanup may remove source files or empty directories. A second
    # unconditional prune here would bypass its DB and unit checks (12.5).
    # MG's downloader expects its layout anchors host-side (ENOENT
    # incident 2026-10-09); no-op for roots that are not MG staging
    from .musicgrabber import ensure_staging_layout
    ensure_staging_layout()
    # story 5.4: the music section must not index the staging/quarantine
    # folders inside the library root — self-healing like the layout
    # anchors above, a file read once the .plexignore carries every pattern
    from .plex import ensure_plexignore
    ensure_plexignore()

    # Story 2.2 + 2.7 + 2.9: match the playlist tracks, write the m3u.
    # 14.5: ONCE per run. The watchlists are root-independent (the MG API
    # lists every enabled watchlist regardless of where the files landed),
    # yet this chain used to run per staging root — two roots rebuilt all
    # playlists twice per cycle.
    _activity("playlists")
    # Even an unchanged watchlist owns its name. A local sidecar must
    # never overwrite its saved order while the planner skips the build.
    wl_names: set[str] = set()
    watchlist_plans = _watchlist_playlist_plans(_mg_root(roots), ids_before, wl_names)
    from . import plex as plex_mod
    from . import playlists as playlists_mod

    run = playlists_mod.MatchRun()
    pl_states = _build_plans(
        [p for p in plans if p["specs"][0]["name"] not in wl_names], run=run)
    pl_states += _build_plans(watchlist_plans, drop_empty=True, run=run)

    # 13.7 + 5.6: ONE decision for the whole run — Plex is asked when the
    # DB changed (imports, removals) or a scan from an earlier run is
    # still pending; a steady-state run stays silent and costs nothing.
    ok, msg = plex_mod.sync_library(tok_before)
    if msg:
        print("ingest:", msg)
    elif not plex_mod._changed_since(tok_before):
        print("ingest: nichts importiert — Plex-Scan übersprungen (13.7)")
    # Repath can supersede a build or a retry in this same run. Send only
    # the final version per M3U, after the scan decision (2.8/2.14).
    final = {pl["m3u"]: pl for pl in pl_states + playlists_mod.repath(run=run)
             if pl.get("m3u")}
    uploads = [pl for pl in final.values() if any(t.get("dest") for t in pl["tracks"])
               and not playlists_mod.retry_exhausted(pl)]
    for line in playlists_mod.upload(uploads):
        print("ingest:", line)
    if not root and not failed:
        from . import tip_playlist
        tip_playlist.sync_after_ingest()
    _activity("idle")
    if failed:
        raise failed[0][1]
    return 0


def _mg_staging_root(root: str) -> str | None:
    """Resolve the selected root only, never a sibling dropzone."""
    root = os.path.normpath(root)
    if os.path.basename(root).lower() == "musicgrabber":
        return root
    child = os.path.join(root, "musicgrabber")
    return child if os.path.isdir(child) else None


def _mg_root(roots: list[str]) -> str:
    """The staging root that carries MusicGrabber's layout (a `musicgrabber`
    root, or a parent with a `musicgrabber/` child); without one among the
    roots (ad-hoc `musik ingest --root`) the default MG staging root. The
    watchlist playlists are planned against it once per run; its path is
    also their states' job_dir, which lets rebuild() heal them when a
    review unit from this staging gets as-is'd (rebuild keys on "unit
    paths live under job_dir")."""
    for r in roots:
        if _mg_staging_root(r) is not None:
            return r
    from .paths import incoming_dir

    default = os.path.join(incoming_dir(), "musicgrabber")
    return default if os.path.isdir(default) else roots[0]


def _build_plans(plans: list[dict], drop_empty: bool = False, *, run=None) -> list[dict]:
    """Story 2.2 + 2.7 + 2.9: map the planned entries to library paths,
    write state + m3u, print one summary per playlist. Returns the
    playlist states for the upload. drop_empty: a brand-new watchlist with
    nothing imported yet gets no empty playlist upload — its state stays
    and heals as tracks arrive."""
    from . import playlists as playlists_mod

    run = run or playlists_mod.MatchRun()
    states: list[dict] = []
    for plan in plans:
        if "retry" in plan:
            pl = plan["retry"]
            try:
                # Restore a lost or stale M3U from the saved mapping.
                playlists_mod.write_m3u(pl)
            except OSError as e:
                print(f"ingest: Playlist {pl['name']} bleibt offen ({e})")
                continue
            got = [pl]
        else:
            got = playlists_mod.build(plan["job"], plan["specs"], plan["ids"], run=run)
        for s in got:
            print("ingest: " + playlists_mod.summarize(s))
        if drop_empty:
            got = [s for s in got
                   if any(t.get("dest") for t in s.get("tracks", []))]
        if not got:
            print("ingest: playlist build leer")
        states += got
    return states


def _mg_playlist_plans(root: str, ids=None) -> list[dict]:
    """Story 2.2: MusicGrabber playlist staging (Playlists/<Name>/) —
    the scanned units force singleton split (playlist tracks belong on
    their real albums / Singles, not as one VA album) and the playlist
    specs get prepared for the post-import build. Accept the MG staging
    directory or its parent. `ids`: the run's pre-import item-id
    snapshot (14.5 — one library load per run instead of one per plan)."""
    from types import SimpleNamespace

    from . import playlists as playlists_mod
    from . import state as state_mod
    from .playlists import _safe_filename

    staging = _mg_staging_root(os.path.abspath(root))
    if staging is None:
        return []
    orig_marker = os.path.join(staging, "Playlists")
    norm_marker = os.path.normcase(orig_marker)
    if not os.path.isdir(orig_marker):
        return []
    st = state_mod.load()
    changed = False
    dirs: dict[str, str] = {}
    for key, u in state_mod.units(st).items():
        k = state_mod.norm_key(key)
        if not k.startswith(norm_marker + os.sep):
            continue
        if not (u.get("singleton") or u.get("split_into_singletons")):
            u["split_into_singletons"] = True
            u.setdefault("hints", []).append("mg-playlist")
            changed = True
        rel = k[len(norm_marker) + 1:]
        ndir = norm_marker + os.sep + rel.split(os.sep)[0]
        # normcase only lowercases (same length) — the original-case dir
        # path can be cut from the raw key at the same offsets
        dirs.setdefault(ndir, orig_marker + os.sep
                        + key[len(orig_marker) + 1:].split(os.sep)[0])
    if changed:
        state_mod.save(st)
    plans = []
    for ndir, pl_dir in sorted(dirs.items()):
        prep = playlists_mod.prepare_mg(pl_dir)
        if prep is None:
            continue
        name, spec = prep
        plans.append({
            "job": SimpleNamespace(
                job_id=f"mg-{_safe_filename(name)}",
                job_dir=pl_dir,
                query="",
            ),
            "specs": [spec],
            "ids": ids,
        })
        print(f"ingest: MG playlist „{name}“ "
              f"({len(spec['entries'])} Einträge) vorgemerkt")
    return plans


def _fetch_playlist_dirs(root: str) -> list[str]:
    """Staging folders of interrupted (or still running) fetch jobs below
    root: the root itself when it IS a fetch dir (ad-hoc
    `musik ingest --root <library>/_incoming/fetch-…`), plus direct
    `fetch-*` children (the bot/CLI create them there; Story 2.7)."""
    from .scan import is_audio

    candidates: list[str] = []
    base = os.path.basename(os.path.normpath(root))
    if base.startswith("fetch-"):
        candidates.append(os.path.normpath(root))
    try:
        for name in sorted(os.listdir(root)):
            if name.startswith("fetch-") and \
                    os.path.isdir(os.path.join(root, name)):
                candidates.append(os.path.join(root, name))
    except OSError:
        return []
    out = []
    for d in candidates:
        try:
            entries = os.listdir(d)
        except OSError:
            continue
        if any(is_audio(n) for n in entries) or \
                any(n.lower().endswith((".m3u", ".m3u8")) for n in entries):
            out.append(d)
    return out


def _fetch_playlist_plans(root: str, ids=None) -> list[dict]:
    """Story 2.7: playlist specs for fetch staging dirs under root —
    the recovery path for a bot job the restart killed mid-chain (11.6):
    the timer imports the audio anyway, and with these plans it also
    rebuilds + uploads the playlist instead of only bringing AUDIO.
    Same prepare/build contract as the bot chain; job context (query,
    kind) comes from the staging folder itself (fetch.job_from_dir)."""
    from . import fetch as fetch_mod
    from . import playlists as playlists_mod

    plans = []
    for d in _fetch_playlist_dirs(root):
        job = fetch_mod.job_from_dir(d)
        specs = playlists_mod.prepare(job)
        if not specs:
            continue
        plans.append({
            "job": job,
            "specs": specs,
            "ids": ids,
        })
        print(f"ingest: fetch playlist „{specs[-1]['name']}“ "
              f"({len(specs[-1]['entries'])} Einträge) vorgemerkt "
              f"({job.job_id})")
    return plans


def _watch_recordings(root, plans):
    """Keep single-track decisions scoped to the original playlist and filename."""
    from . import state
    from .playlists import _norm

    pending = {}
    for plan in plans:
        if plan.get("retry"):
            continue
        for spec in plan["specs"]:
            for entry in spec["entries"]:
                if entry.get("source_id"):
                    key = (spec["name"], _norm(entry["file"]))
                    pending.setdefault(key, []).append(entry)
    if not pending:
        return
    directory = os.path.abspath(os.path.join(root, "Playlists"))
    evidence = {}
    for unit in state.units(state.load()).values():
        for result in unit.get("file_results") or []:
            chosen = result.get("chosen") or {}
            files = result.get("paths") or []
            if (len(files) != 1 or result.get("status") not in ("auto", "duplicate")
                    or chosen.get("source") != "MusicBrainz" or not chosen.get("id")
                    or not chosen.get("track_title")):
                continue
            folder, filename = os.path.split(os.path.abspath(files[0]))
            if os.path.dirname(folder) != directory:
                continue
            key = (os.path.basename(folder), _norm(os.path.splitext(filename)[0]))
            if key in pending:
                evidence.setdefault(key, set()).add(chosen["id"])
    for key, ids in evidence.items():
        if len(ids) == 1 and len({e["source_id"] for e in pending[key]}) == 1:
            for entry in pending[key]:
                entry["import_recording"] = next(iter(ids))


def _watchlist_playlist_plans(root: str, ids=None,
                              active_names: set[str] | None = None) -> list[dict]:
    """Story 2.9: playlist specs straight from MG's watchlist DB — the
    API provides name + the full tracked order for EVERY enabled
    watchlist, regardless of where the files landed (use_playlists_dir=0
    writes into Singles/<Artist>/ where the 2.2 machinery never looks;
    live case 'Techno Beats Mix' 18.11.) and independent of MG's own m3u
    regeneration timing. The watchlist spec therefore SUPERSEDES the 2.2
    plan for the same name (caller skips it). Compare the ordered source
    before skipping a build. A pending delivery alone reuses the saved
    mapping without loading the library.
    [] when MG is unreachable. `root` is the MusicGrabber staging root
    (doubles as the states' job_dir), `ids` the run's pre-import
    snapshot."""
    from types import SimpleNamespace

    from . import musicgrabber as mg
    from . import playlists as playlists_mod
    from .playlists import _safe_filename

    if not mg.available():
        return []
    try:
        data = mg._api("GET", "/api/watched-playlists")
    except Exception as e:
        print(f"ingest: watchlist specs nicht lesbar ({str(e)[:100]})")
        return []
    plans = []
    for pl in (data.get("playlists") or []):
        if not pl.get("enabled"):
            continue
        try:
            tr = mg._api(
                "GET", f"/api/watched-playlists/{pl['id']}/tracks")
        except Exception as e:
            print(f"ingest: watchlist {pl.get('name')} tracks nicht "
                  f"lesbar ({str(e)[:80]})")
            continue
        tracks = tr.get("tracks") if isinstance(tr, dict) else tr
        if not isinstance(tracks, list):
            continue
        entries = []
        for t in tracks:
            if t.get("removed_at") and pl.get("sync_mode") == "mirror":
                continue
            artist = (t.get("artist") or "").strip()
            title = (t.get("title") or "").strip()
            if not title:
                continue
            entries.append({
                "file": f"{artist} - {title}",
                "artist": artist, "title": title,
            })
            if t.get("removed_at"):
                entries[-1]["departed"] = True
            for field in ("spotify_track_id", "spotify_id", "track_id", "uri", "track_hash", "id"):
                if t.get(field) is not None and t[field] != "":
                    entries[-1]["source_id"] = f"{field}:{t[field]}"
                    break
        if tracks and not entries and not (pl.get("sync_mode") == "mirror"
                                           and all(t.get("removed_at") for t in tracks)):
            continue
        name = (pl.get("name") or "").strip() or "MG Watchlist"
        if active_names is not None:
            active_names.add(name)
        states = playlists_mod.state_for_job(f"mg-{_safe_filename(name)}")
        prev = states[0] if len(states) == 1 else None
        if not entries and not prev:
            continue
        if prev is not None:
            ts = prev.get("tracks") or []
            same = (prev.get("mapping_version") == playlists_mod.MAPPING_VERSION
                    and [bool(t.get("departed")) for t in ts]
                    == [bool(t.get("departed")) for t in entries]
                    and [playlists_mod.source_key(t) for t in ts]
                    == [playlists_mod.source_key(e) for e in entries])
            unmatched = sum(1 for t in ts if not t.get("dest"))
            # 13.5/14.5: fully matched lists need no DB lookup. For gaps
            # only a known, unchanged token can suppress a new match.
            steady = same and not unmatched
            if same and unmatched and prev.get("matched") == len(ts) - unmatched:
                tok = playlists_mod.library_token()
                steady = tok is not None and prev.get("lib_token") == tok
            if steady:
                if playlists_mod.needs_upload(prev):
                    from .plex import plex_config
                    cfg = plex_config()
                    if cfg and cfg.get("playlists", True):
                        plans.append({"specs": [{"name": name, "entries": entries}],
                                      "retry": prev})
                continue
        plans.append({
            "job": SimpleNamespace(
                job_id=f"mg-{_safe_filename(name)}",
                job_dir=os.path.normpath(root),
                query="",
            ),
            "specs": [{"name": name, "entries": entries, "watchlist": True}],
            "ids": ids,
        })
        print(f"ingest: watchlist playlist „{name}“ "
              f"({len(entries)} Einträge) vorgemerkt")
    _watch_recordings(root, plans)
    return plans


def _ingest_one(root: str, ids_before=None) -> list[dict]:
    """Import chain over ONE staging root. Returns the root's playlist
    plans (Stories 2.2 + 2.7) — prepared before the import (staging files
    still exist) and built by the caller once per run with the run's
    shared pre-import snapshot `ids_before`."""
    from . import asis as asis_mod
    from . import cleanup as cleanup_mod
    from . import engine
    from . import fetch as fetch_mod
    from . import scan as scan_mod
    from .scan import collect_audio_tree

    if not os.path.isdir(root):
        return []
    cleanup_mod.source_boundaries(root)
    from .upgrades import delivery_marker
    from .paths import incoming_path
    from .guard import _is_under, _norm

    marker = delivery_marker()
    if os.path.lexists(marker):
        singles = _norm(os.path.join(incoming_path(), "musicgrabber", "Singles"))
        if _is_under(singles, _norm(root)) or _is_under(_norm(root), singles):
            raise RuntimeError(f"Ungeklärte MG-Upgrade-Lieferung: {marker}")
    if not collect_audio_tree(root):
        print(f"ingest: staging empty — nothing to do ({root})")
        return []

    print(f"ingest: processing {root}")
    _activity("scan", root)
    from .outcomes import check_rc
    check_rc("Scan", scan_mod.cmd_scan(root))

    # The staging root persists (keep_root) and MusicGrabber reuses
    # Singles/<Artist>/ — so a decided unit can RECEIVE NEW FILES later.
    # Reopen decided units only when files are actually ON DISK (stale
    # state rows keep their historical, long-moved file lists — those
    # must stay decided). In staging, present files are by definition
    # unprocessed; gap-fill discards re-downloads of known tracks.
    from . import state as state_mod
    from .scan import openable
    rk = state_mod.norm_key(root)
    st = state_mod.load()
    reopened = 0
    for key, u in state_mod.units(st).items():
        k = state_mod.norm_key(key)
        if not state_mod.path_under(k, rk):
            continue
        if u.get("status") not in ("asis", "auto", "duplicate", "review-apply"):
            continue
        present = [f for f in (u.get("files") or [])
                   if os.path.isfile(openable(f))]
        if present:
            u["files"] = present
            u["n_files"] = len(present)
            state_mod.set_status(u, "pending",
                                 "reopened: new files arrived in staging folder")
            reopened += 1
    if reopened:
        state_mod.save(st)
        print(f"ingest: reopened {reopened} decided unit(s) with new files")

    # Snapshot playlist order and apply MG's singleton split before the
    # album pre-pass can move even one track (including interrupted fetches).
    mg_plans = _mg_playlist_plans(root, ids_before)
    fetch_plans = _fetch_playlist_plans(root, ids_before)
    playlist_dirs = [p["job"].job_dir for p in fetch_plans]
    for note in fetch_mod.prepare_units(root, playlist_dirs=playlist_dirs):
        print(f"ingest: {note}")

    # Enrich-Gate (Befund 2026-10-20): _outcome listete historisch ALLE
    # auto/asis-Units des Roots — bei 1000+ Alben lief der Enrich (~1000
    # beets-Subprozess-Paare) jeden Zyklus über 1 h, OHNE dass dieser Lauf
    # etwas importiert hatte (Dauerbetrieb; der Lock blockierte Bot,
    # Monitor-Aktionen und Waiter). Nur Units, die DIESEN Lauf entscheiden,
    # werden angereichert.
    pre_decided = {
        state_mod.norm_key(k)
        for k, u in state_mod.units(state_mod.load()).items()
        if u.get("status") in ("auto", "asis")
        and state_mod.path_under(k, rk)
    }

    print("ingest: running import (musicbrainz chain)")
    _activity("import", root)
    check_rc("Import", engine.cmd_import(only=root))

    # include_pending: staging must never linger — everything decidable
    # gets decided, tag-complete rest import on their own tags.
    print("ingest: asis fallback for review/unmatched/pending units")
    _activity("asis", root)
    check_rc("As-is", asis_mod.cmd_asis(only=root, include_pending=True, automatic=True))

    if os.path.isdir(root):
        # keep_root: the staging root is a docker bind-mount source —
        # deleting it makes docker recreate it as root and crash the
        # MusicGrabber container (PermissionError for the PUID user).
        cleanup_mod.cmd_cleanup(root=root, keep_root=True)
    os.makedirs(root, exist_ok=True)

    counts, albums = _outcome(root, only_new_vs=pre_decided)
    if albums:
        print("ingest: enriching art/genre for imported albums")
        _activity("enrich", f"{len(albums)} Album/-e")
        fetch_mod.enrich_albums(albums)

    print("ingest outcome:", ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    # Plex refresh + playlist build/upload: once per run, in cmd_ingest
    return mg_plans + fetch_plans
