"""One pass over confirmed gaps of an MG album, under the ingest lock."""

import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

from beets import config
from beets.library import Item

from . import fetch, musicgrabber as mg, paths, quality, scan, trash
from .album_import import tokens

_VERSION = re.compile(r"\b(?:remix|edit|free[\W_]*(?:dl|download))\b", re.I)


def _duration_ok(track, seconds, source):
    return bool(track.seconds > 0 and seconds and
                -8 <= seconds - track.seconds <= (45 if source == "soundcloud" else 8))


def candidates(track, rows):
    """MG's regular artist preference is deliberately soft. A gap requires
    positive evidence for the artist, full title and duration together."""
    query = f"{track.artist} - {track.title}"
    seen = set()
    for row in mg.ranked_results(query, rows):
        key = (row["source"], row["video_id"])
        if (key in seen or _VERSION.search(row["title"])
                or not tokens(track.artist) or not tokens(track.title)
                or tokens(row["artist"]) != tokens(track.artist)
                or tokens(row["title"]) != tokens(track.title)
                or not _duration_ok(track, row["duration_secs"], row["source"])):
            continue
        seen.add(key)
        yield row


def _staged_file(job, job_id, existing, pick):
    return mg.reserve_file(job, job_id, existing, pick, "Albums", ".album-gap-",
                           paths.incoming_path())


def _direct_audio(pick, timeout):
    """MG's minimum is server-wide. For a rejected YouTube/SoundCloud
    pick use the existing yt-dlp on that exact source, never a new search.
    Keep the output invisible to the timer until it has passed both gates."""
    if pick["source"] == "youtube" and re.fullmatch(r"[\w-]{11}", pick["video_id"]):
        url = "https://www.youtube.com/watch?v=" + pick["video_id"]
    elif pick["source"] == "soundcloud":
        url = pick.get("source_url") or pick["video_id"]
        parsed = urlsplit(url)
        if (parsed.scheme != "https" or parsed.hostname not in
                ("soundcloud.com", "www.soundcloud.com", "api.soundcloud.com")
                or not parsed.path.strip("/")):
            return None
    else:
        return None
    folder = tempfile.mkdtemp(prefix=".album-gap-", dir=paths.incoming_dir())
    argv = [sys.executable, "-m", "yt_dlp", "--ignore-config", "--no-playlist",
            "--no-progress", "--no-part", "-f", "bestaudio",
            "--remux-video", "webm>opus", "-o", "audio.%(ext)s", "--", url]
    try:
        result = subprocess.run(argv, cwd=folder, capture_output=True, timeout=timeout)
        files = scan.audio_files_in(folder)
        if result.returncode == 0 and len(files) == 1:
            return files[0]
    except subprocess.TimeoutExpired as e:
        _discard(folder, "timeout")
        raise mg.MGJobTimeout("gap download timeout") from e
    _discard(folder, "incomplete download")
    return None


def _discard(folder, reason):
    """Only our private per-candidate directories. Keep even partial
    files in quarantine with a manifest entry, including failed remuxes."""
    directory = Path(folder).resolve()
    if (directory.parent != Path(paths.incoming_path()).resolve()
            or not directory.name.startswith(".album-gap-")):
        raise ValueError("unexpected album gap directory")
    files = [str(p) for p in directory.iterdir() if p.is_file()]
    trash.trash_files(files, "album-gap", reason)
    if not os.listdir(folder):
        os.rmdir(folder)


def _measure(path, edition, track, pick):
    """Search badges are advisory. Verify the delivered audio before
    writing any reference tags. Unknown bitrate never qualifies as 64."""
    source = pick["source"]
    if not _duration_ok(track, scan.file_duration(path), source):
        return 0
    try:
        item = Item.from_path(os.fsencode(path))
    except Exception:
        return 0
    if ((item.title and tokens(item.title) != tokens(track.title))
            or (item.artist and tokens(item.artist) != tokens(track.artist))
            or (item.mb_trackid and item.mb_trackid != track.recording)
            or (item.mb_albumid and item.mb_albumid != edition.release)
            or (item.mb_releasegroupid and item.mb_releasegroupid != edition.group)
            or (item.mb_releasetrackid and track.release_track
                and item.mb_releasetrackid not in (track.release_track, track.recording))
            or (item.isrc and track.isrcs and item.isrc not in track.isrcs)):
        return 0
    return quality.score(path)[-1] // 1000


def _deliveries(edition, track, deadline):
    """Exhaust MG's regular sources before attempting a local fallback."""
    def remaining():
        seconds = deadline - time.monotonic()
        if seconds <= 0:
            raise mg.MGJobTimeout("album gap budget exhausted")
        return min(seconds, float(mg.mg_config()["job_timeout"]))

    token, rows = mg.search(f"{track.artist} - {track.title}")
    declined = []
    root = Path(paths.incoming_path()).resolve() / "musicgrabber" / "Albums"
    for pick in candidates(track, rows):
        remaining()
        existing = set(map(Path, scan.collect_audio_tree(str(root))))
        try:
            job_id = mg.download(pick, token, album_track=(edition, track))
            job = mg.wait_for_job(job_id, timeout=remaining())
        except mg.MGJobTimeout:
            raise
        except mg.MGJobFailed as exc:
            if re.search(r"bitrate|kbps", str(exc), re.I):
                declined.append(pick)
            continue
        path = _staged_file(job, job_id, existing, pick)
        if not path:
            raise mg.MGJobFailed("no unique new album file")
        yield path, pick

    for pick in declined:
        path = _direct_audio(pick, remaining())
        if path:
            yield path, pick


def _acquire(edition, track, deadline):
    """Keep the best measured sub-192 copy in reserve until every viable
    source has been tried. A timeout/outage cannot authorize a downgrade."""
    reserve = None
    try:
        for path, pick in _deliveries(edition, track, deadline):
            kbps = _measure(path, edition, track, pick)
            if kbps >= 192:
                return path, kbps, pick["source"]
            if kbps >= 64 and (not reserve or kbps > reserve[1]):
                previous = reserve
                reserve = (path, kbps, pick["source"])
                if not previous:
                    continue
                path = previous[0]
            _discard(os.path.dirname(path), f"{track.label}: rejected candidate")
        chosen, reserve = reserve, None
        return chosen
    finally:
        if reserve:
            _discard(os.path.dirname(reserve[0]), f"{track.label}: unused fallback")


def fill(lib, edition, check):
    """Called only for a single verified partial album. Reuse the ingest
    inserter with this exact album row, bypassing name-based selection."""
    attempts = []
    deadline = time.monotonic() + float(mg.mg_config()["album_job_timeout"])
    mg.ensure_staging_layout()
    for track in check.gaps:
        if time.monotonic() >= deadline:
            break
        note = {"track": track.label}
        attempts.append(note)
        try:
            chosen = _acquire(edition, track, deadline)
        except (mg.MGUnavailable, mg.MGJobFailed, OSError) as exc:
            note["error"] = str(exc)[:160]
            break
        if not chosen:
            continue
        path, kbps, source = chosen
        per_disc = config["per_disc_numbering"].get(bool)
        fields = dict(
            artist=track.artist, title=track.title, mb_trackid=track.recording,
            mb_releasetrackid=track.release_track, mb_albumid=edition.release,
            mb_releasegroupid=edition.group, disc=track.disc,
            disctotal=edition.tracks[-1].disc,
            track=track.position if per_disc else track.index,
            tracktotal=(sum(t.disc == track.disc for t in edition.tracks)
                        if per_disc else len(edition.tracks)),
        )
        inserted, failed = fetch._insert_gap_tracks(
            [path], check.album, lib, verified_fields=fields)
        if failed:
            if os.path.isdir(os.path.dirname(path)):
                _discard(os.path.dirname(path), f"{track.label}: insert failed")
            note["error"] = "insert failed"
            break
        if inserted:
            note.update(kbps=kbps, fallback=kbps < 192, source=source)
    return attempts
