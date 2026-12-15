"""`musik ingest`: import staged downloader output into the library.

The acquisition engines (MusicGrabber, PI-SETUP Phase 9) write ONLY into
staging areas — beets/musik stays the only writer of the real library.
This command runs the proven fetch import chain minus the download part
over one or more staging roots (config `musik: ingest: roots`; default:
the MusicGrabber staging only; typical addition: the Windows dropzone
`_incoming/windows`, see README "Musik vom Windows-PC"):

    scan -> gap-aware pre-pass -> MusicBrainz import -> asis fallback
         -> cleanup -> art/genre backfill -> Plex refresh

Invoked periodically by musik-ingest.timer (every 15 min) so the staging
areas stay transient and nothing enters the library unprocessed. MG's own
Playlists/*.m3u are not yet consumed (ToDo 2.2); cleanup archives them
with the emptied folders.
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


def _prune_empty_children(root: str, keep: set[str] = ()) -> None:
    """Remove empty child dirs below root, deepest first so emptied
    husks cascade away in one pass. The root itself and every path in
    `keep` (the other configured roots — nested roots stay anchored,
    as in the pre-10.1 pruner) are never removed. Hidden dirs are
    neither entered nor removed: MusicGrabber 4.4 creates its
    .mg_staging job dir before the first file lands, and deleting one
    mid-job would fail the download (Story 10.1)."""
    from .scan import walk_visible

    protected = {os.path.normcase(os.path.abspath(root))}
    protected.update(os.path.normcase(os.path.abspath(k)) for k in keep)
    candidates = []
    for dirpath, _dirs, _filenames in walk_visible(root):
        if os.path.normcase(os.path.abspath(dirpath)) not in protected:
            candidates.append(dirpath)
    for dirpath in sorted(candidates, key=len, reverse=True):
        try:
            os.rmdir(dirpath)  # succeeds only when empty
        except OSError:
            pass


def _scene_packaging_junk(root: str) -> list[str]:
    """Scene-packaging files (.nfo/.sfv/.log/.m3u/.txt) below root,
    outside hidden directories — inside .mg_staging they belong to a
    running MusicGrabber job and must stay (Story 10.1)."""
    from .scan import is_audio, walk_visible

    junk = []
    for dirpath, _dirs, filenames in walk_visible(root):
        junk += [os.path.join(dirpath, f) for f in filenames
                 if not is_audio(f)
                 and f.lower().endswith(('.nfo', '.sfv', '.log', '.m3u', '.txt'))]
    return junk


def cmd_ingest(root: str | None = None) -> int:
    # Spooled Monitor-Aktionen zuerst (Story 9.6): hier läuft der ingest.lock
    # bereits (systemd-flock oder Bot-Executor) — der Ingest bleibt die
    # einzige schreibende Instanz und liefert die echten Ergebnisse in die
    # Job-Records, statt dass Aktionen an Dauerbetrieb abprallen.
    from . import spool as spool_mod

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
    rc = 0
    for r in roots:
        rc = _ingest_one(r) or rc
    # Imported units MOVE their files away — empty husk dirs would pile
    # up in the dropzone forever (keep_root protects them as MG layout
    # anchors). Prune empty CHILD dirs everywhere; the roots themselves
    # stay (SMB drop targets must exist between timer runs) and
    # ensure_staging_layout() below re-anchors the MusicGrabber root
    # (Albums/Playlists/Singles).
    root_set = {os.path.normcase(os.path.abspath(r)) for r in roots}
    for r in roots:
        _prune_empty_children(r, keep=root_set)
    # MG's downloader expects its layout anchors host-side (ENOENT
    # incident 2026-10-09); no-op for roots that are not MG staging
    from .musicgrabber import ensure_staging_layout
    ensure_staging_layout()
    _activity("idle")
    return rc


def _mg_playlist_plans(root: str) -> list[dict]:
    """Story 2.2: MusicGrabber playlist staging (Playlists/<Name>/) —
    the scanned units force singleton split (playlist tracks belong on
    their real albums / Singles, not as one VA album) and the playlist
    specs get prepared for the post-import build. [] on roots without a
    musicgrabber/Playlists subtree."""
    from types import SimpleNamespace

    from . import playlists as playlists_mod
    from . import state as state_mod
    from .playlists import _safe_filename

    orig_marker = os.path.normpath(
        os.path.join(root, "musicgrabber", "Playlists"))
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
            "spec": spec,
            "ids": playlists_mod.snapshot_ids(),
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


def _fetch_playlist_plans(root: str) -> list[dict]:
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
            "ids": playlists_mod.snapshot_ids(),
        })
        print(f"ingest: fetch playlist „{specs[-1]['name']}“ "
              f"({len(specs[-1]['entries'])} Einträge) vorgemerkt "
              f"({job.job_id})")
    return plans


def _watchlist_playlist_plans(root: str) -> list[dict]:
    """Story 2.9: playlist specs straight from MG's watchlist DB — the
    API provides name + the full tracked order for EVERY enabled
    watchlist, regardless of where the files landed (use_playlists_dir=0
    writes into Singles/<Artist>/ where the 2.2 machinery never looks;
    live case 'Techno Beats Mix' 18.11.) and independent of MG's own m3u
    regeneration timing. The watchlist spec therefore SUPERSEDES the 2.2
    plan for the same name (caller skips it). Steady-state cheap: a
    watchlist is only planned when its state is missing, incomplete
    (fewer tracks than the API lists — new downloads arrived) or has
    unmatched entries (heal). [] when MG is unreachable."""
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
    singles_root = os.path.join(
        os.path.normpath(root), "musicgrabber", "Singles")
    plans = []
    # 13.5: Bibliothek-Snapshot EINMAL pro Zyklus (46k Items — der Aufruf
    # pro Playlist kostete ~2 min × 6 = 12 min Planing pro Zyklus, auch
    # beim Steady-Skip)
    cur_items = playlists_mod.snapshot_ids()
    cur_lib = len(cur_items) if cur_items is not None else None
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
        tracks = tr.get("tracks", tr) if isinstance(tr, dict) else (tr or [])
        entries = []
        for t in tracks:
            artist = (t.get("artist") or "").strip()
            title = (t.get("title") or "").strip()
            if not title:
                continue
            entries.append({
                "file": f"{artist} - {title}",
                "artist": artist, "title": title,
            })
        if not entries:
            continue
        name = (pl.get("name") or "").strip() or "MG Watchlist"
        states = playlists_mod.state_for_job(f"mg-{_safe_filename(name)}")
        prev = states[0] if len(states) == 1 else None
        if prev is not None:
            ts = prev.get("tracks") or []
            unmatched = sum(1 for t in ts if not t.get("dest"))
            if len(ts) >= len(entries) and not unmatched:
                continue  # steady state: complete and fully matched
            # 13.5: permanently-unmatched entries made the old guard fire
            # every cycle (~970 re-matched tracks/15 min). Steady now also
            # when NOTHING changed: same entry files, same match count,
            # same library size. The heal path stays intact — any new
            # import bumps lib_items and re-arms the rebuild.
            if (len(ts) >= len(entries)
                    and prev.get("matched") == len(ts) - unmatched
                    and prev.get("lib_items") == cur_lib
                    and [t.get("file") for t in ts]
                    == [e["file"] for e in entries]):
                continue
        plans.append({
            "job": SimpleNamespace(
                job_id=f"mg-{_safe_filename(name)}",
                job_dir=singles_root,
                query="",
            ),
            "specs": [{"name": name, "entries": entries}],
            "ids": playlists_mod.snapshot_ids(),
        })
        print(f"ingest: watchlist playlist „{name}“ "
              f"({len(entries)} Einträge) vorgemerkt")
    return plans


def _should_plex_refresh(before, after) -> bool:
    """13.7: Plex-Scan nur, wenn der Lauf Items zugelegt hat (Id-Diff).
    Fail-open: unbeantwortbare Snapshots (beets-Probleme) scannen lieber
    einmal zu viel als gar nicht."""
    if before is None or after is None:
        return True
    return bool(after - before)


def _ingest_one(root: str) -> int:
    from . import asis as asis_mod
    from . import cleanup as cleanup_mod
    from . import engine
    from . import fetch as fetch_mod
    from . import plex as plex_mod
    from . import scan as scan_mod
    from .scan import collect_audio_tree

    if not os.path.isdir(root) or not collect_audio_tree(root):
        print(f"ingest: staging empty — nothing to do ({root})")
        return 0

    print(f"ingest: processing {root}")
    _activity("scan", root)
    scan_mod.cmd_scan(root)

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

    # Gap-aware pre-pass: album already in the library -> only missing
    # tracks stay; one-track units become singletons (Singles\ path).
    for note in fetch_mod.prepare_units(root):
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

    # Story 2.2: MusicGrabber playlist dirs — singleton split + specs
    mg_plans = _mg_playlist_plans(root)
    # Story 2.7: fetch staging dirs (interrupted bot jobs) — same contract
    fetch_plans = _fetch_playlist_plans(root)
    # Story 2.9: watchlist specs from MG's API supersede the 2.2 plans of
    # the same name (full tracked order, heals unmatched entries); the 2.2
    # plans stay for the singleton split and any non-watchlist dirs
    watchlist_plans = _watchlist_playlist_plans(root)
    wl_names = {p["specs"][0]["name"] for p in watchlist_plans}
    mg_plans = [p for p in mg_plans
                if p["spec"]["name"] not in wl_names]

    print("ingest: running import (musicbrainz chain)")
    _activity("import", root)
    # 13.7: Item-Id-Snapshot um den Import — der Plex-Scan am Ende läuft
    # nur, wenn wirklich etwas importiert wurde (der Refresh walkt sonst
    # die ganze Bibliothek, ohne dass ein File neu ist)
    from .playlists import snapshot_ids as _snapshot_ids
    ids_before = _snapshot_ids()
    engine.cmd_import(only=root)

    # include_pending: staging must never linger — everything decidable
    # gets decided, tag-complete rest import on their own tags.
    print("ingest: asis fallback for review/unmatched/pending units")
    _activity("asis", root)
    asis_mod.cmd_asis(only=root, include_pending=True)

    # Story 2.2 + 2.7 + 2.9: match the imported playlist tracks, write the m3u
    pl_states = []
    if mg_plans or fetch_plans or watchlist_plans:
        from . import playlists as playlists_mod

        for plan in mg_plans:
            pl_states.extend(playlists_mod.build(
                plan["job"], [plan["spec"]], plan["ids"]))
            print(f"ingest: {playlists_mod.summarize(pl_states[-1])}"
                  if pl_states else "ingest: playlist build leer")
        for plan in fetch_plans:
            pl_states.extend(playlists_mod.build(
                plan["job"], plan["specs"], plan["ids"]))
            print(f"ingest: {playlists_mod.summarize(pl_states[-1])}"
                  if pl_states else "ingest: playlist build leer")
        for plan in watchlist_plans:
            states = playlists_mod.build(
                plan["job"], plan["specs"], plan["ids"])
            # brand-new watchlist, nothing imported yet: no empty playlist
            # upload — the state stays and heals as tracks arrive
            states = [s for s in states
                      if any(t.get("dest") for t in s.get("tracks", []))]
            pl_states.extend(states)
            print(f"ingest: {playlists_mod.summarize(pl_states[-1])}"
                  if pl_states else "ingest: playlist build leer")

    if os.path.isdir(root):
        # keep_root: the staging root is a docker bind-mount source —
        # deleting it makes docker recreate it as root and crash the
        # MusicGrabber container (PermissionError for the PUID user).
        cleanup_mod.cmd_cleanup(root=root, keep_root=True)
    os.makedirs(root, exist_ok=True)

    # Scene packaging sweep: .nfo/.sfv/.log/.m3u/.txt are import-
    # irrelevant junk (the tags carry everything) — cleanup skips dirs
    # that still hold audio (review/pending units), so their packaging
    # would linger forever and block the husk prune (live 2026-10-11:
    # 32 nfo husks after a 454-file drop). Cover images stay — they can
    # still serve as art sources.
    junk = _scene_packaging_junk(root)
    if junk:
        from . import trash as trash_mod
        trash_mod.trash_files(junk, 'source-cleanup',
                              detail='scene packaging (ingest sweep)')
        print(f"ingest: archived {len(junk)} packaging file(s) from staging")

    counts, albums = _outcome(root, only_new_vs=pre_decided)
    if albums:
        print("ingest: enriching art/genre for imported albums")
        _activity("enrich", f"{len(albums)} Album/-e")
        fetch_mod.enrich_albums(albums)

    print("ingest outcome:", ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    ids_after = _snapshot_ids()
    if _should_plex_refresh(ids_before, ids_after):
        ok, msg = plex_mod.refresh_library()
        if ok and msg:
            print("ingest:", msg)
    else:
        print("ingest: nichts importiert — Plex-Scan übersprungen (13.7)")
    if pl_states:
        from . import playlists as playlists_mod

        for line in playlists_mod.upload(pl_states):
            print("ingest:", line)
    # Story 2.8: quality replacements age playlist m3u paths (the old
    # library file is trashed when a better copy wins). Re-resolve aged
    # entries and re-upload the touched playlists — upload replaces by
    # file path, so this is idempotent.
    from . import playlists as playlists_mod

    for line in playlists_mod.upload(playlists_mod.repath()):
        print("ingest:", line)
    return 0
