"""Thin HTTP client for the local MusicGrabber instance (bot routing).

MusicGrabber (PI-SETUP Phase 9) is the second acquisition engine. The
Telegram bot sends free-text searches here first — multi-source search
with MusicBrainz duration checking and quality tiers — while Spotify/
YouTube links keep using the spotDL/SomeDL chain. When MusicGrabber cannot
deliver (unavailable, no results, failed job), the bot falls back to the
old chain. No auth headers: the instance deliberately runs no-login
(setting API_KEY locks the UI out — 2026-10-08 lesson) and the bot talks
to it on localhost.
"""

import os
from pathlib import Path, PurePosixPath
import re
import tempfile
import time

import requests

from .paths import incoming_dir, musik_config

DEFAULTS = {
    "url": "http://127.0.0.1:38274",
    "enabled": True,
    "job_timeout": 600.0,  # single-track budget; playlists go via links
    # whole-album budget: one bulk import = N per-track jobs (~20 s/track
    # live-measured; 18 tracks took ~5.5 min)
    "album_job_timeout": 3600.0,
    # bot offers "whole album instead?" buttons after a free-text track
    "album_offer": True,
}
_API_TIMEOUT = (5, 30)  # (connect, read)


class MGUnavailable(Exception):
    """Container/network down or API error — caller should fall back."""


class MGNoResults(Exception):
    """Search returned nothing usable."""


class MGJobFailed(Exception):
    """Download job failed or did not finish in time."""


class MGJobTimeout(MGJobFailed):
    """The job may still be writing to staging."""


def mg_config() -> dict:
    cfg = dict(DEFAULTS)
    cfg.update(musik_config().get("musicgrabber") or {})
    return cfg


def _api(method: str, path: str, json_body: dict | None = None,
         timeout=None) -> dict:
    url = mg_config()["url"].rstrip("/") + path
    try:
        r = requests.request(method, url, json=json_body,
                             timeout=timeout or _API_TIMEOUT)
    except requests.RequestException as e:
        raise MGUnavailable(str(e)[:120]) from e
    if r.status_code >= 400:
        body = (r.text or "").strip()[:150]
        raise MGUnavailable(f"HTTP {r.status_code}" + (f": {body}" if body else ""))
    try:
        return r.json()
    except ValueError as e:
        raise MGUnavailable(f"non-JSON response from {path}") from e


def available() -> bool:
    try:
        _api("GET", "/api/settings", timeout=(3, 8))
        return True
    except MGUnavailable:
        return False


def ensure_staging_layout() -> None:
    """(Re)create MusicGrabber's staging layout anchors (Singles/, Albums/,
    Playlists/) from the host side before queueing downloads. MG writes
    into these without mkdir -p (live 2026-10-09: after our cleanup emptied
    the staging, EVERY track job died with ENOENT '/music/Singles'), and
    container-side recreation comes back root-owned (2026-10-08
    crash-loop) — host-side, owned by the service user, is the safe
    direction. Empty dirs are invisible to scan/cleanup-with-keep_root.
    No-op where the MG staging root does not exist (Windows dev box)."""
    root = os.path.join(incoming_dir(), "musicgrabber")
    if not os.path.isdir(root):
        return
    for sub in ("Singles", "Albums", "Playlists"):
        try:
            os.makedirs(os.path.join(root, sub), exist_ok=True)
        except OSError as e:
            print(f"musicgrabber: cannot ensure staging layout ({e})")


def _dur_secs(text) -> int | None:
    if isinstance(text, (int, float)):
        return int(text) if text > 0 else None
    m = re.match(r"^(\d+):(\d{1,2})$", (text or "").strip())
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def _tokens(text: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9]+", (text or "").lower()) if t}


def search(query: str, limit: int = 10, *, source: str = "all") -> tuple[str, list[dict]]:
    """Returns (search_token, normalized results) in MG's own ranking.
    The search_token enables MusicGrabber's completeness check when the
    chosen result is passed to download()."""
    d = _api("POST", "/api/search",
             {"query": query, "limit": limit, "source": source},
             timeout=(5, 60))
    out = []
    for r in d.get("results") or []:
        artist = r.get("artist") or r.get("channel") or ""
        title = r.get("title") or ""
        # YouTube titles often repeat the channel ("The Fratellis - The
        # Fratellis - Chelsea Dagger") — strip a matching artist prefix.
        if artist and title.lower().startswith(artist.lower() + " - "):
            title = title[len(artist) + 3:].strip() or title
        out.append({
            "video_id": r.get("video_id"),
            "title": title,
            "artist": artist,
            "source": r.get("source") or "",
            # jiosaavn downloads REQUIRE the direct source_url (live-probed
            # 2026-10-08: POST /api/download answers 400 without it)
            "source_url": r.get("source_url") or "",
            "quality": r.get("quality") or "",
            "quality_tier": r.get("quality_tier") or 0,
            "relevance": r.get("relevance_score") or 0,
            "duration_secs": _dur_secs(r.get("duration")),
            "is_playlist": bool(r.get("is_playlist")),
        })
    return d.get("search_token") or "", out


# Titles of karaoke/tribute releases name the ORIGINAL artist — a
# title-based guard cannot tell them apart (live case: "Paris Music -
# Chelsea Dagger (Originally Performed By The Fratellis) [Full Vocal
# Version]", 320 kbps AAC, ranked above the official video).
_COVER_TITLE_RE = re.compile(
    r"originally performed|performed by|tribute|karaoke|in the style of|"
    r"made famous|cover version|\bcover\b|instrumental version|full vocal version",
    re.I,
)


def ranked_results(query: str, results: list[dict]) -> list[dict]:
    """Filtered and ranked candidate list, best first — the ordering
    behind pick_result. The bot walks it when the top candidate dies at
    MusicGrabber's quality/duration gate (live 2026-10-10: jiosaavn's
    "Do Wrong Right" copy was 97 kbps — MG rightly rejected it, but the
    next source would have delivered)."""
    out = [
        r for r in results
        if r["video_id"] and not r["is_playlist"]
        and not _COVER_TITLE_RE.search(r["title"])
    ]
    if not out:
        return []
    artist_part = query.split(" - ")[0] if " - " in query else query
    want = _tokens(artist_part)
    if want:
        matching = [r for r in out if want <= _tokens(r["artist"])]
        if matching:
            out = matching
    return sorted(out, key=lambda r: (r["relevance"], r["quality_tier"]),
                  reverse=True)


def pick_result(query: str, results: list[dict]) -> dict | None:
    """Pick the result to download. Rank 1 alone is not trustworthy: MG
    sometimes puts a high-quality cover/namesake above the real recording.
    Prefer results whose ARTIST/CHANNEL carries the query's artist tokens
    (never the title — covers name the original artist there) and drop
    cover-style titles outright; among those, keep MG's own ranking
    (relevance, quality tier). Global rule, no per-artist special cases;
    users searching a bare title get rank 1 among non-cover results.
    """
    ranked = ranked_results(query, results)
    return ranked[0] if ranked else None


def download(result: dict, search_token: str = "", *, album_track=None, tip_track=None):
    """Queue a single-track download; returns the MusicGrabber job id
    (a string in current MG builds — live-probed 2026-10-08)."""
    body = {
        "video_id": result["video_id"],
        "title": result["title"],
        "source": result["source"],
        "download_type": "single",
    }
    if result.get("source_url"):
        body["source_url"] = result["source_url"]
    if search_token:
        body["search_token"] = search_token
    if result.get("duration_secs"):
        body["selected_duration_secs"] = result["duration_secs"]
    if tip_track:
        body.update(artist=tip_track.artist, title=tip_track.title, convert_audio=False)
        if tip_track.album:
            body.update(album_artist=tip_track.artist, album_name=tip_track.album,
                        album_track_title=tip_track.title, album_track_number=tip_track.number,
                        album_track_total=tip_track.total)
    if album_track:
        # Same manual album routing as MG's search.js. Never change the
        # server-wide bitrate setting for a single job.
        edition, track = album_track
        body.update(artist=track.artist, convert_audio=False,
                    album_release_mbid=edition.release,
                    album_artist=edition.artist, album_name=edition.title,
                    album_track_title=track.title,
                    album_track_number=track.position,
                    album_track_total=sum(t.disc == track.disc for t in edition.tracks),
                    album_disc_number=track.disc,
                    album_disc_total=edition.tracks[-1].disc)
    d = _api("POST", "/api/download", body, timeout=(5, 60))
    for key in ("id", "job_id"):
        v = d.get(key)
        if v:
            return v
    raise MGJobFailed(f"download response without job id: {str(d)[:120]}")


def wait_for_job(job_id, timeout: float | None = None,
                 progress=None) -> dict:
    """Poll the job until it completes; returns the final job dict.
    `progress(stage, job)` fires on stage changes (rate-limited by the
    caller). Raises MGJobFailed on failed/error status or timeout."""
    deadline = time.monotonic() + (timeout or float(mg_config()["job_timeout"]))
    while True:
        job = _api("GET", f"/api/jobs/{job_id}")
        if progress:
            progress(job.get("progress_stage"), job)
        status = (job.get("status") or "").lower()
        if status == "completed":
            return job
        if status in ("failed", "error", "cancelled", "canceled"):
            raise MGJobFailed((job.get("error") or status)[:200])
        if time.monotonic() >= deadline:
            raise MGJobTimeout(
                f"job {job_id} not finished within "
                f"{int(timeout or mg_config()['job_timeout'])}s (status: {status})")
        time.sleep(5)


def reserve_file(job, job_id, existing, pick, section, prefix, incoming, *, before_move=None):
    """Reserve only the completed job's new file, outside normal ingest."""
    from . import scan

    path = PurePosixPath(job.get("file_path") or "")
    if (not job_id or str(job.get("id")) != str(job_id)
            or job.get("file_deleted") in (1, "1")
            or (job.get("video_id") and job["video_id"] != pick["video_id"])
            or (job.get("source") and job["source"] != pick["source"])
            or not path.is_relative_to(PurePosixPath("/music") / section)
            or not scan.is_audio(str(path))
            or any(p.startswith(".") for p in path.parts)
            or "\\" in str(path) or ":" in str(path)):
        return None
    root = Path(incoming).resolve()
    local = root / "musicgrabber" / path.relative_to("/music")
    if local in existing or local.resolve() != local or not local.is_file():
        return None
    before = local.stat()
    if before.st_nlink != 1:
        return None
    folder = Path(tempfile.mkdtemp(prefix=prefix, dir=root))
    if before_move:
        before_move(local, folder / local.name)
    reserved = local.rename(folder / local.name)
    if not os.path.samestat(before, reserved.stat()) or reserved.resolve() != reserved:
        raise OSError(f"MG delivery changed during reservation: {reserved}")
    return str(reserved)


def resolve_release_group(release_group_mbid: str) -> dict:
    """Release-group MBID → representative release, exactly what
    download_album wants: {artist, album_title, release_mbid, year,
    track_count}. MG picks the pressing (its own release-choice rules),
    so the bot never has to. Raises MGUnavailable on HTTP errors."""
    return _api("POST", "/api/albums/resolve-release-group",
                {"release_group_mbid": release_group_mbid},
                timeout=(5, 60))


def download_album(artist: str, album_title: str, release_mbid: str) -> dict:
    """Queue a full-album download: MG fetches the MusicBrainz tracklist and
    runs a per-track bulk import into the staging tree
    Albums/<Artist>/<Album>/ (.albuminfo sidecar, gap-aware — tracks already
    in ITS staging dir are not re-queued). Returns the creation payload
    ({import_id, track_count, queued_count, existing_count, ...})."""
    d = _api("POST", "/api/albums/download",
             {"artist": artist, "album_title": album_title,
              "release_mbid": release_mbid},
             timeout=(5, 120))
    if not d.get("import_id"):
        raise MGJobFailed(f"album download without import_id: {str(d)[:120]}")
    return d


def import_status(import_id) -> dict:
    """One-shot bulk-import status snapshot (for /status live progress)."""
    return _api("GET", f"/api/bulk-import/{import_id}/status",
                timeout=(5, 30))


def wait_for_import(import_id, timeout: float | None = None,
                    progress=None) -> dict:
    """Poll the bulk import until every track job has settled; returns the
    final status dict ({status, total_tracks, searched, completed, failed,
    tracks[], complete, ...}). `progress(status)` fires per poll (caller
    rate-limits its own messages). Even 0/N can settle normally. These
    counts describe downloads only. The caller verifies library coverage
    independently. An import-level failure takes precedence over complete."""
    deadline = time.monotonic() + (timeout or float(mg_config()["album_job_timeout"]))
    while True:
        d = import_status(import_id)
        if progress:
            progress(d)
        status = (d.get("status") or "").lower()
        if status in ("error", "failed", "cancelled", "canceled"):
            raise MGJobFailed((d.get("error") or status)[:200])
        if d.get("complete"):
            return d
        if time.monotonic() >= deadline:
            raise MGJobFailed(
                f"album import {import_id} not finished within "
                f"{int(timeout or mg_config()['album_job_timeout'])}s "
                f"(status: {status})")
        time.sleep(10)


def minimum_kbps() -> int:
    try:
        data = _api("GET", "/api/settings", timeout=(3, 5))
        value = int(data.get("settings", data)["min_audio_bitrate"])
        if value >= 0:
            return value
    except (MGUnavailable, KeyError, TypeError, ValueError, AttributeError):
        pass
    print("tips: MG minimum unavailable, checking against 192 kbit/s")
    return 192


def claimed_kbps(quality) -> int:
    match = re.search(r"(\d{2,4})\s*kbps", str(quality or ""), re.I)
    return int(match.group(1)) if match else 0


def verify_delivered_quality(pick: dict, since_ts: float) -> str | None:
    """Story 10.3: MG sources carry a quality badge ('320 kbps'), but the
    delivered file is sometimes far worse (live: a '320 kbps AAC' claim
    that arrived as 128 kbps MP3). Compares the actual bitrate of the
    newest staging file written since `since_ts` against the claim.
    Returns a warning line, or None when fine / unverifiable (no badge,
    no new file, unreadable) — advisory only, the import proceeds."""
    claimed = claimed_kbps(pick.get("quality"))
    if not claimed:
        return None
    from .paths import incoming_dir
    from .scan import is_audio

    root = os.path.join(incoming_dir(), "musicgrabber")
    if not os.path.isdir(root):
        return None
    best = None
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            if not is_audio(name):
                continue
            p = os.path.join(dirpath, name)
            try:
                st = os.stat(p)
            except OSError:
                continue
            if st.st_mtime < since_ts:
                continue
            if best is None or st.st_mtime > best[1]:
                best = (p, st.st_mtime)
    if best is None:
        return None
    from . import quality as quality_mod

    _tier, _bits, _rate, bitrate = quality_mod.score(best[0])
    if not bitrate:
        return None
    actual = int(bitrate / 1000)
    if actual >= claimed * 0.8:
        return None
    return (f"⚠️ Qualität weicht ab: {pick.get('source')} behauptet "
            f"{claimed} kbps, geliefert wurden {actual} kbps")
