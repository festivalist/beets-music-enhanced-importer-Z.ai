"""Remote-download toolchain (`musik fetch`).

Bridges Spotify links to spotDL, YouTube playlists to the ID-based
yt-dlp worker and other YouTube requests or text searches to SomeDL.
Downloads land in a staging folder under the library root and are then run
through the normal scan/import pipeline.

Job layout: one flat folder per link under <library>/_incoming/. A flat
folder is exactly what scan.py expects — an album link yields consistent
album tags (one album unit, MB match), a playlist link yields mixed tags
(scan's should_split routes those to singletons).
"""

import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
import threading
import time
from dataclasses import dataclass, field

from .outcomes import check_rc
from .paths import bootstrap, incoming_dir, musik_config, reports_dir

VERSION_TIMEOUT = 60
DOWNLOAD_TIMEOUT = 3600  # per job; the bot wants bounded runs

# Retry policy defaults (config.yaml `musik: fetch:` overrides):
# Persistent per-video failures ("YT-DLP download error" on the same videos
# every run) are usually JS-challenge/lockout issues, not rate limits —
# hence the provider switch and low thread count on retries.
FETCH_DEFAULTS = {
    "retry_rounds": 3,          # retry rounds after the initial download
    "retry_cooldown": 60.0,     # seconds to wait before each retry round
    "retry_threads": 1,         # spotdl --threads during retries (initial: 4)
    "retry_audio": "youtube,soundcloud",  # alternate provider order on retries
    "somedl_sleep": 3,          # SomeDL --sleep on retries (randomized by SomeDL)
    # Netscape-format cookies exported from a browser logged into YouTube
    # (Music) Premium. Unlocks 256 kbps for spotDL, fewer bot challenges and
    # age-restricted videos. Empty = anonymous downloads (128 kbps).
    "cookies_file": "",
    # authenticated runs stay gentle: max threads and SomeDL request spacing
    "auth_threads": 2,
    # multiplier on retry_cooldown when a YouTube bot challenge is detected
    "botcheck_cooldown_factor": 5,
}


def fetch_config() -> dict:
    cfg = (musik_config().get("fetch") or {})
    return {k: (cfg.get(k, d)) for k, d in FETCH_DEFAULTS.items()}


def cookie_path(rcfg: dict) -> str | None:
    """Resolved cookies file or None. Relative paths resolve against the
    project dir (the bot may run from anywhere)."""
    raw = str(rcfg.get("cookies_file") or "").strip()
    if not raw:
        return None
    from .paths import PROJECT_DIR

    path = raw if os.path.isabs(raw) else os.path.join(PROJECT_DIR, raw)
    if not os.path.isfile(path):
        print(f"fetch: WARNING cookies_file configured but missing: {path} "
              f"— downloading anonymously")
        return None
    return path

_URL_RE = re.compile(r"https?://\S+", re.I)
_TRAIL_RE = re.compile(r"[)\].,;:!?\"'\u2019\u201d]+$")
_SPOTIFY_HOSTS = ("open.spotify.com", "spotify.link")
_YOUTUBE_HOSTS = ("youtube.com", "music.youtube.com", "youtu.be")


# --------------------------------------------------------------------------
# tool discovery (used by `musik doctor` and the fetch self-test)
# --------------------------------------------------------------------------

def _scripts_dir() -> str:
    # Inside a venv this resolves to .venv\Scripts (win) / .venv/bin (unix),
    # regardless of whether the venv is activated (musik.bat calls the venv
    # python directly, so console scripts are NOT on PATH).
    return sysconfig.get_path("scripts") or os.path.join(sys.prefix, "Scripts")


def spotdl_cmd() -> list[str] | None:
    """Invocation prefix for spotDL (module form: version-proof)."""
    return [sys.executable, "-m", "spotdl"]


def somedl_cmd() -> list[str] | None:
    """Invocation prefix for SomeDL (console script; no __main__)."""
    exe = shutil.which("somedl")
    if exe:
        return [exe]
    for cand in ("somedl.exe", "somedl"):
        path = os.path.join(_scripts_dir(), cand)
        if os.path.isfile(path):
            return [path]
    return None


def tool_versions() -> dict[str, str | None]:
    """Versions of the fetch toolchain; None = missing or broken.

    ffmpeg resolves via PATH after bootstrap() (bundled bin/ first on
    Windows, system package on the Pi).
    """
    bootstrap()
    tools = {
        "spotdl": spotdl_cmd(),
        "somedl": somedl_cmd(),
        "ffmpeg": shutil.which("ffmpeg") and ["ffmpeg"],
    }
    result: dict[str, str | None] = {}
    for name, cmd in tools.items():
        if not cmd:
            result[name] = None
            continue
        flag = "-version" if name == "ffmpeg" else "--version"
        try:
            r = subprocess.run(
                [*cmd, flag], capture_output=True, text=True,
                errors="replace", timeout=VERSION_TIMEOUT,
            )
        except (OSError, subprocess.TimeoutExpired):
            result[name] = None
            continue
        if r.returncode != 0:
            result[name] = None
            continue
        first = (r.stdout or r.stderr or "").strip().splitlines()
        result[name] = first[0][:80] if first else ""
    return result


# --------------------------------------------------------------------------
# link classification
# --------------------------------------------------------------------------

def _host(url: str) -> str:
    m = re.match(r"https?://([^/]+)/", url + "/", re.I)
    return (m.group(1).lower() if m else url.lower()).removeprefix("www.")


def _resolve_shortlink(url: str) -> str:
    """Follow spotify.link / youtu.be style redirects to the canonical URL."""
    if not any(h in url for h in ("spotify.link",)):
        return url
    try:
        import requests

        r = requests.get(url, timeout=20, allow_redirects=True)
        return r.url or url
    except Exception:
        return url


def classify(text: str) -> list[tuple[str, str]]:
    """Split a message (or CLI arg) into (kind, value) pairs.

    kind is 'spotify', 'youtube' or 'search'. URLs are extracted and
    trailing punctuation stripped; any leftover non-empty text becomes one
    free-text search (SomeDL query).
    """
    pairs: list[tuple[str, str]] = []
    rest = text
    for m in _URL_RE.finditer(text):
        url = _TRAIL_RE.sub("", m.group(0))
        rest = rest.replace(m.group(0), " ")
        kind = _kind_of(url)
        if kind:
            pairs.append((kind, url))
        else:
            pairs.append(("unsupported", url))
    leftover = " ".join(rest.split()).strip()
    if leftover and not pairs:
        pairs.append(("search", leftover))
    return pairs


def _kind_of(url: str) -> str | None:
    host = _host(url)
    if any(h == host or host.endswith("." + h) for h in _SPOTIFY_HOSTS):
        return "spotify"
    if any(h == host or host.endswith("." + h) for h in _YOUTUBE_HOSTS):
        return "youtube"
    return None


# --------------------------------------------------------------------------
# download orchestration
# --------------------------------------------------------------------------

@dataclass
class FetchJob:
    job_id: str
    kind: str        # spotify | youtube | search
    tool: str        # spotdl | somedl | yt_playlist
    query: str       # original link / text
    job_dir: str
    log_path: str
    files: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    returncode: int = -1
    timed_out: bool = False
    added: int = 0  # new beets IDs within this locked job
    outcomes: list[tuple[str, str]] = field(default_factory=list)  # (unit status, label)
    prep_notes: list[str] = field(default_factory=list)  # gap-fill/duplicate notes
    warnings: list[str] = field(default_factory=list)  # bot challenges etc.
    playlists: list[dict] = field(default_factory=list)  # plex playlist states

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out


def _slug(text: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_-]+", "", text)
    return s[:24]


CONTEXT_FILE = "_fetch_job.json"


def write_context(job_dir: str, kind: str, query: str) -> None:
    """Persist the job context INSIDE the staging folder (Story 2.7).

    The dir name truncates the URL slug and carries no query, so a later
    importer (ingest timer after an interrupted bot job, or the resume
    path) could not reconstruct what this staging belongs to. The marker
    travels with the folder: cleanup archives it together with the emptied
    dir, so it never lingers. Best-effort — a fetch job must not fail on
    bookkeeping."""
    try:
        with open(os.path.join(job_dir, CONTEXT_FILE), "w",
                  encoding="utf-8") as fh:
            json.dump({"kind": kind, "query": query,
                       "created": time.time()}, fh, ensure_ascii=False)
    except OSError as e:
        print(f"fetch: context marker failed for {job_dir}: {e}")


def read_context(job_dir: str) -> dict:
    """Stored context for a staging folder ({} when absent/corrupt)."""
    try:
        with open(os.path.join(job_dir, CONTEXT_FILE),
                  encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


_DIR_KIND_RE = re.compile(
    r"^fetch-\d{8}-\d{6}-(spotify|youtube|search)(?:-\d+)?-")


def job_from_dir(job_dir: str) -> FetchJob:
    """Rebuild a FetchJob from a staging folder on disk (Story 2.7: ingest
    plans + resume path). kind/query come from the context marker, with
    the dir name as fallback for pre-marker folders (kind only — the query
    of an old folder is unrecoverable)."""
    base = os.path.basename(os.path.normpath(job_dir))
    ctx = read_context(job_dir)
    kind = ctx.get("kind")
    if kind not in ("spotify", "youtube", "search"):
        m = _DIR_KIND_RE.match(base)
        kind = m.group(1) if m else "search"
    from .paths import reports_dir
    from .scan import collect_audio_tree

    return FetchJob(
        job_id=base,
        kind=kind,
        tool="spotdl" if kind == "spotify" else "somedl",
        query=str(ctx.get("query") or ""),
        job_dir=os.path.normpath(job_dir),
        log_path=os.path.join(reports_dir(), "fetch", f"{base}.log"),
        files=collect_audio_tree(job_dir),
    )


def _new_job_dir(kind: str, query: str) -> str:
    ts = time.strftime("%Y%m%d-%H%M%S")
    ident = _slug(query.rsplit("/", 1)[-1].split("?")[0]) or kind
    base = os.path.join(incoming_dir(), f"fetch-{ts}-{kind}-{ident}")
    n = 1
    while os.path.exists(base):
        n += 1
        base = os.path.join(
            incoming_dir(), f"fetch-{ts}-{kind}-{ident}-{n}"
        )
    os.makedirs(base)
    return base


def _tool_argv(job: FetchJob, errors_file: str, threads: int | None = None,
               audio: str | None = None, sleep: int | None = None,
               cookies: str | None = None) -> list[str]:
    if job.kind == "spotify":
        # No --archive across jobs: a track downloaded as a single before
        # must not leave a hole in an album later. Within one job dir both
        # tools skip existing files on their own (spotdl overwrite=skip,
        # somedl check_if_file_exists), which is all the retry logic needs.
        argv = [
            *spotdl_cmd(), "download", job.query,
            "--output", os.path.join(job.job_dir, "{artists} - {title}.{output-ext}"),
            "--format", "m4a",
            "--print-errors", "--save-errors", errors_file,
            "--threads", str(threads if threads is not None else 4),
        ]
        # Playlist links: spotDL writes one m3u8 per playlist into the job
        # dir (order + playlist name for the later Plex upload). Must be
        # absolute — spotdl resolves a relative name against its cwd.
        from .playlists import is_playlist_query

        if is_playlist_query(job.query):
            argv += ["--m3u", os.path.join(job.job_dir, "{list}.m3u8")]
        if audio:
            argv += ["--audio", audio]
        if cookies:
            argv += ["--cookie-file", cookies]
        return argv
    if job.tool == "yt_playlist":
        return [sys.executable, "-u", "-m", "musik.yt_playlist",
                os.path.abspath(job.job_dir), cookies or "", str(sleep or 0)]
    # youtube link or free-text search -> SomeDL (flat default template)
    argv = [
        *somedl_cmd(), job.query,
        "-o", job.job_dir,
        "-f", "best/m4a",
        "--disable-report",
    ]
    # watch?v=…&list=… defaults to --get-song (single video); playlist
    # links must download the whole list
    from .playlists import is_playlist_query

    if is_playlist_query(job.query):
        argv += ["--get-playlist"]
    if sleep:
        argv += ["--sleep", str(sleep)]
    if cookies:
        argv += ["--cookies", cookies]
    return argv


def _failed_spotify_urls(errors: list[str]) -> list[str]:
    """Spotify track URLs out of spotDL's error lines (for targeted retries)."""
    urls: list[str] = []
    for line in errors:
        m = re.match(r"(https://open\.spotify\.com/(?:intl-[a-z]{2}/)?track/\S+?)\s+-\s",
                     line)
        if m:
            urls.append(m.group(1))
    return urls


def _retry_argv(job: FetchJob, errors_file: str, rcfg: dict,
                cookies: str | None = None) -> tuple[list[str], int]:
    """(argv, n_targets) for a retry round — only the failed tracks when we
    can identify them, with gentler settings (fewer threads, provider
    fallback / sleep) to get past per-video lockouts."""
    if job.kind == "spotify":
        urls = _failed_spotify_urls(job.errors)
        if urls:
            argv = [
                *spotdl_cmd(), "download", *urls,
                "--output", os.path.join(job.job_dir,
                                         "{artists} - {title}.{output-ext}"),
                "--format", "m4a",
                "--print-errors", "--save-errors", errors_file,
                "--threads", str(rcfg["retry_threads"]),
                # --audio takes separate tokens, not a comma string
                "--audio", *str(rcfg["retry_audio"]).replace(",", " ").split(),
            ]
            if cookies:
                argv += ["--cookie-file", cookies]
            return argv, len(urls)
    # SomeDL (or unparseable spotDL errors): re-run the original query;
    # already-downloaded files are skipped, --sleep adds pacing.
    return (_tool_argv(job, errors_file,
                       threads=rcfg["retry_threads"], sleep=rcfg["somedl_sleep"],
                       cookies=cookies),
            0)


def _kill_tree(proc: subprocess.Popen) -> None:
    """Kill the child AND its grandchildren (spotdl spawns ffmpeg): plain
    proc.kill() only hits the direct child, leaving orphans that keep
    holding file locks in the job dir."""
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True, timeout=15,
            )
        else:
            import signal

            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    try:
        proc.kill()
    except OSError:
        pass


def _drain(proc: subprocess.Popen, log, tool: str) -> None:
    """Reader thread: keeps stdout moving even when the child goes silent
    (a full pipe would otherwise stall the child's own progress lines)."""
    for line in proc.stdout or []:
        log.write(line)
        log.flush()
        print(f"  [{tool}] {line.rstrip()}")


def _run_logged(argv: list[str], log_path: str, job: FetchJob,
                deadline_s: float | None) -> int:
    """Run a subprocess, streaming output to the log file and console.

    The deadline is enforced from the MAIN thread via wait(timeout=...) —
    a silent child emits no lines, so a line-driven deadline check would
    never fire exactly in the stall case the budget exists for."""
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    timed_out = False
    with open(log_path, "a", encoding="utf-8", errors="replace") as log:
        log.write("$ " + " ".join(argv) + "\n")
        log.flush()
        proc = subprocess.Popen(
            argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", env=env,
            cwd=(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                 if job.tool == "yt_playlist" else os.path.dirname(log_path)),
            start_new_session=(os.name != "nt"),  # own group -> killpg-able
        )
        reader = threading.Thread(
            target=_drain, args=(proc, log, job.tool), daemon=True)
        reader.start()
        try:
            if deadline_s is None:
                proc.wait()
            else:
                try:
                    proc.wait(timeout=max(0.0, deadline_s - time.monotonic()))
                except subprocess.TimeoutExpired:
                    timed_out = True
        finally:
            if proc.poll() is None:
                _kill_tree(proc)
                try:
                    proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    _kill_tree(proc)
                    proc.wait()
        reader.join(timeout=5)
    job.timed_out = timed_out
    if timed_out:
        job.errors.append("job exceeded its time budget and was killed")
    return proc.returncode


def _collect(job: FetchJob, errors_file: str) -> None:
    from .scan import collect_audio_tree

    job.files = collect_audio_tree(job.job_dir)
    # spotDL's --save-errors file accumulates across retry rounds; count
    # unique lines (its timestamp header is not an error) so repeated
    # failures don't inflate the error count.
    if os.path.isfile(errors_file):
        with open(errors_file, encoding="utf-8", errors="replace") as fh:
            job.errors = list(dict.fromkeys(
                l.strip() for l in fh
                if l.strip() and not re.fullmatch(
                    r"\d{4}-\d{2}-\d{2}-\d{2}-\d{2}-\d{2}", l.strip())
            ))
    # SomeDL has no error file; its end-of-run summary carries the count
    # (last occurrence = most recent retry round).
    if job.tool in ("somedl", "yt_playlist") and os.path.isfile(job.log_path):
        with open(job.log_path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        job.errors = [e for e in job.errors if "download(s) failed (details:" not in e]
        failed = re.findall(r"Failed downloads:\s+(\d+)", text)
        if failed and int(failed[-1]) > 0:
            job.errors.append(
                f"{failed[-1]} download(s) failed (details: {job.log_path})"
            )


def _bot_challenge_detected(job: FetchJob) -> bool:
    """YouTube's 'sign in to confirm you're not a bot' gate in errors/log."""
    pat = re.compile(
        r"(?i)sign in to confirm|confirm you.{0,4}re not a bot|not a bot"
    )
    texts = list(job.errors)
    try:
        with open(job.log_path, encoding="utf-8", errors="replace") as fh:
            texts.append(fh.read()[-4000:])
    except OSError:
        pass
    return any(pat.search(t) for t in texts)


def run_fetch(inputs: list[str], timeout_s: float | None = DOWNLOAD_TIMEOUT,
              quiet: bool = False,
              resume_dir: str | None = None,
              on_job_dir=None) -> list[FetchJob]:
    """Download links/searches into fresh staging folders.

    resume_dir (Story 2.7): continue an interrupted job in its ORIGINAL
    staging folder — the tools skip files they already wrote (same-dir
    contract of the retry rounds), so the resume completes the missing
    tracks without re-downloading what survived the interruption.
    on_job_dir: callback fired right after a job folder exists, so the
    bot can persist the staging dir on its job record BEFORE the long
    download runs (that record is what makes a later restart bounce
    resumable instead of 'send the link again')."""
    bootstrap()
    missing = [k for k, v in tool_versions().items() if not v]
    if missing:
        raise RuntimeError(
            f"fetch tools missing: {', '.join(missing)} — re-run install.bat"
        )

    pairs: list[tuple[str, str]] = []
    for arg in inputs:
        pairs.extend(classify(arg))
    unsupported = [v for k, v in pairs if k == "unsupported"]
    pairs = [(k, _resolve_shortlink(v) if k == "spotify" else v)
             for k, v in pairs if k != "unsupported"]
    if unsupported:
        for u in unsupported:
            print(f"unsupported source (not Spotify/YouTube): {u}")
    if resume_dir is not None and len(pairs) != 1:
        raise ValueError("resume_dir needs exactly one supported input")

    log_dir = os.path.join(reports_dir(), "fetch")
    os.makedirs(log_dir, exist_ok=True)

    jobs: list[FetchJob] = []
    from .playlists import is_playlist_query
    from .yt_playlist import MANIFEST

    for kind, query in pairs:
        tool = "spotdl" if kind == "spotify" else "somedl"
        if resume_dir is not None:
            job_dir = os.path.normpath(resume_dir)
        else:
            job_dir = _new_job_dir(kind, query)
        if kind == "youtube" and is_playlist_query(query):
            # Keep interrupted legacy jobs on their original file layout.
            if not resume_dir or os.path.isfile(os.path.join(job_dir, MANIFEST)):
                tool = "yt_playlist"
        write_context(job_dir, kind, query)
        job = FetchJob(
            job_id=os.path.basename(job_dir),
            kind=kind, tool=tool, query=query,
            job_dir=job_dir,
            log_path=os.path.join(log_dir, f"{os.path.basename(job_dir)}.log"),
        )
        if on_job_dir is not None:
            try:
                on_job_dir(job)
            except Exception as e:  # bookkeeping must not kill the job
                print(f"fetch: on_job_dir callback failed: {e}")
        errors_file = os.path.join(log_dir, f"{os.path.basename(job_dir)}.errors")
        print(f"fetch: [{tool}] {query}")
        print(f"  -> {job.job_dir}")

        # Retry rounds: YouTube per-video failures (JS challenges without
        # Deno, bot lockouts, throttling) are often transient or
        # provider-specific. Failed tracks are retried targeted, with a
        # cooldown, lower thread count and alternate audio providers.
        # Existing files in the job dir are skipped, so this is idempotent.
        rcfg = fetch_config()
        cookies = cookie_path(rcfg)
        if cookies:
            print(f"  using YouTube cookies: {cookies} "
                  f"(threads<={rcfg['auth_threads']}, paced)")
        # authenticated runs stay gentle from the very first request
        init_threads = min(4, int(rcfg["auth_threads"])) if cookies else None
        init_sleep = int(rcfg["somedl_sleep"]) if cookies else None
        deadline = time.monotonic() + timeout_s if timeout_s else None
        job.returncode = _run_logged(
            _tool_argv(job, errors_file, threads=init_threads,
                       sleep=init_sleep, cookies=cookies),
            job.log_path, job, deadline_s=deadline,
        )
        _collect(job, errors_file)
        rounds_left = rcfg["retry_rounds"]
        while rounds_left > 0 and (job.errors or job.returncode != 0):
            if deadline is not None and time.monotonic() > deadline:
                job.errors.append("time budget exhausted before retry")
                break
            prev = (len(job.files), len(job.errors))
            argv, n_targets = _retry_argv(job, errors_file, rcfg, cookies=cookies)
            targets = f"{n_targets} fehlgeschlagene Track(s)" if n_targets \
                else "komplette Anfrage"
            cooldown = float(rcfg["retry_cooldown"])
            if _bot_challenge_detected(job):
                cooldown *= float(rcfg["botcheck_cooldown_factor"])
                note = (f"YouTube-Bot-Prüfung erkannt — Pause auf "
                        f"{cooldown:.0f}s verlängert")
                print(f"  ⚠ {note}")
                job.warnings.append(note)
            print(f"  retry in {cooldown:.0f}s "
                  f"({targets}, runde {rcfg['retry_rounds'] - rounds_left + 1}) …")
            time.sleep(cooldown)
            with open(job.log_path, "a", encoding="utf-8") as log:
                log.write(f"\n===== retry round {rcfg['retry_rounds'] - rounds_left + 1} =====\n")
            job.returncode = _run_logged(
                argv, job.log_path, job,
                deadline_s=deadline,  # ONE job-wide budget, not per round
            )
            _collect(job, errors_file)
            rounds_left -= 1
            if (len(job.files), len(job.errors)) == prev:
                print("  no progress, stopping retries")
                break
        jobs.append(job)
        print(f"  done: {len(job.files)} file(s), {len(job.errors)} error line(s), "
              f"rc={job.returncode}")
    return jobs


def cmd_fetch(inputs: list[str], self_test: bool = False,
              do_import: bool = False) -> int:
    if self_test:
        ok = True
        for name, ver in tool_versions().items():
            print(f"{name}: {ver if ver else 'MISSING'}")
            ok = ok and bool(ver)
        return 0 if ok else 1

    jobs = run_fetch(inputs)
    if not jobs:
        print("fetch: nothing to download (no supported link or search text)")
        return 1
    failed = [j for j in jobs if not j.ok or not j.files]
    print()
    for j in jobs:
        status = "OK" if (j.ok and j.files) else "INCOMPLETE"
        print(f"fetch {status}: {j.query}")
        print(f"  {len(j.files)} track(s) in {j.job_dir}")
        if j.errors:
            print(f"  {len(j.errors)} error line(s): {j.log_path}")
    if do_import:
        for j in jobs:
            if j.files:
                _import_job(j)
            print()
            print(summarize_job(j))
    return 1 if failed else 0


# --------------------------------------------------------------------------
# import chain (fetch --import, and the bot's job worker)
# --------------------------------------------------------------------------

def _imported_label(u: dict) -> str:
    """Human label for an imported unit, preferring what the decider chose."""
    seen: list[str] = []
    for r in u.get("file_results") or []:
        c = r.get("chosen") or {}
        g = r.get("guessed") or {}
        artist = c.get("artist") or g.get("artist")
        album = c.get("album") or g.get("album")
        if not artist:
            continue
        if album:
            year = c.get("year")
            seen.append(f"{artist} - {album}" + (f" ({year})" if year else ""))
        else:
            seen.append(f"{artist} - {c.get('track_title') or album}")
    if seen:
        head = seen[0]
        return head if len(seen) == 1 else f"{head} (+{len(seen) - 1})"
    g = u.get("guessed") or {}
    if g.get("artist") or g.get("album"):
        return f"{g.get('artist', '?')} - {g.get('album', '?')}"
    artists = u.get("artists_seen") or []
    return artists[0] if artists else os.path.basename(u.get("path", ""))


def _insert_gap_tracks(files: list[str], target, lib, *,
                       verified_fields=None) -> tuple[list[str], list[str]]:
    """Insert missing tracks of an album that is already in the library.

    Bypasses the import engine (which decides duplicates at album level and
    would discard them wholesale): items get the existing album_id, move to
    the template path inside the album folder, then per-track replaygain +
    art embedding. Returns (inserted, failed) file paths.
    """
    from beets.library import Item

    inserted: list[str] = []
    inserted_ids: list[int] = []
    failed: list[str] = []
    for f in files:
        item = None
        try:
            item = Item.from_path(os.fsencode(f))
            source = item.path
            item.album_id = target.id
            # Align album-level fields with the album row so the paths
            # template resolves into the existing album folder.
            item.albumartist = target.albumartist
            item.album = target.album
            if not item.original_year:
                item.original_year = target.original_year or target.year
            if not item.disc:
                item.disc = 1  # validated single-disc download
            if not item.disctotal:
                item.disctotal = target.disctotal
            if not item.year:
                item.year = target.year
            if verified_fields:
                # Story 2.11: only a validated, single MG gap comes with
                # release metadata. Write while the file is in staging.
                item.update(verified_fields)
                item.write()
            # add first (move requires a DB row), move second; a failed
            # move must not leave a phantom row pointing into staging
            item.add(lib)
            item.move(with_album=False)  # stores the new path
            if item.path == source:
                raise OSError("gap track did not leave staging")
            inserted.append(f)
            inserted_ids.append(item.id)
        except Exception as e:
            print(f"import: gap insert failed for {f}: {e}")
            if item is not None and item.id is not None:
                # A DB store can fail *after* the physical move. Retain
                # the new gap file with its origin before removing its row.
                if item.path != source:
                    from .trash import trash_files

                    saved = trash_files([os.fsdecode(item.path)], "album-gap",
                                        f"failed insert from {f} into album {target.id}")
                    if not saved:
                        raise OSError(f"gap recovery failed: {f} -> {item.path!r}") from e
                item.remove(delete=False, with_album=False)
            failed.append(f)

    if inserted:
        bootstrap()
        env = dict(os.environ)
        # Without --file, embedart interprets id as an ALBUM id. Both
        # commands must only touch the inserted item, even on multi-disc.
        commands = [("replaygain",)]
        if target.artpath and os.path.isfile(os.fsdecode(target.artpath)):
            commands.append(("embedart", "-y", "-f", os.fsdecode(target.artpath)))
        for item_id in inserted_ids:
            for args in commands:
                try:
                    subprocess.run(
                        [sys.executable, "-m", "beets", *args, f"id:{item_id}"],
                        env=env, capture_output=True, timeout=300,
                    )
                except subprocess.TimeoutExpired:
                    # tracks are imported and stored; only the analysis
                    # backfill is skipped (same contract as enrich_albums)
                    print(f"import: gap backfill {args[0]} timed out for "
                          f"item {item_id} (album_id:{target.id})")
    return inserted, failed


def prepare_units(root: str, *, playlist_dirs=()) -> list[str]:
    """Plan a whole pending unit before moving any of it. Ambiguous units
    stay intact for the importer, single-track misses become singletons."""
    from . import state as state_mod
    from .engine import open_library
    from .gapfill import AlbumIndex
    from .scan import openable
    from .trash import trash_files

    st = state_mod.load()
    root_key = state_mod.norm_key(root)
    playlists = [state_mod.norm_key(d) for d in playlist_dirs]
    notes: list[str] = []
    changed = False
    index = None
    for key, u in state_mod.units(st).items():
        k = state_mod.norm_key(key)
        files = u.get("files") or []
        if (not state_mod.path_under(k, root_key) or not files
                or u.get("status") != "pending" or u.get("split_into_singletons")
                or u.get("singleton") or u.get("kind") == "playlist"):
            continue

        # A playlist can be entirely from one album. Also cover a direct
        # entry inside MG staging where no parent playlist plan was made.
        parts = k.casefold().split(os.sep)
        playlist = (any(state_mod.path_under(k, p) for p in playlists)
                    or ("musicgrabber", "playlists") in zip(parts, parts[1:])
                    or "mg-playlist" in (u.get("hints") or []))
        plan = None
        if not playlist and not u.get("unreadable_files"):
            if index is None:
                lib = open_library()
                index = AlbumIndex(lib)
            plan = index.plan(u["path"], files)
        if plan is None:
            if len(files) == 1:
                u["singleton"] = True
                changed = True
            continue

        target = plan.album
        artist, album = target.albumartist, target.album
        label = f"{artist} - {album}"
        if plan.known:
            moved = trash_files(plan.known, "duplicate",
                                f"re-download of a track already in the library ({label})")
            if len(moved) != len(plan.known):
                raise OSError(f"incomplete duplicate move for {label}")
        changed = True
        u["files"] = []
        u["n_files"] = 0
        if not plan.gaps:
            # Coverage of this download is not proof of a complete edition.
            state_mod.set_status(u, "duplicate",
                                 "all downloaded tracks already in the library")
            u["guessed"] = {"artist": artist, "album": album}
            notes.append(f"• {label}: {len(plan.known)} Re-Download(s) bereits vorhanden")
            continue

        inserted, failed = _insert_gap_tracks(plan.gaps, target, lib)
        # Pre-move failures are still available to the importer. Post-move
        # failures are in the manifest, never retry a vanished staging path.
        remaining = [f for f in failed if os.path.isfile(openable(f))]
        u["files"] = remaining
        u["n_files"] = len(remaining)
        if inserted and not failed:
            state_mod.set_status(u, "auto", f"{len(inserted)} gap track(s) inserted "
                                 "into the existing album")
            u["guessed"] = {"artist": artist, "album": album}
            notes.append(f"• {label}: {len(inserted)} fehlende Track(s) "
                         "ins vorhandene Album ergänzt")
        elif len(remaining) < len(failed):
            reason = (f"{len(failed) - len(remaining)} Einfügung(en) "
                      "fehlgeschlagen, siehe _trash/manifest.csv")
            notes.append(f"• {label}: {reason}")
            if not remaining:
                state_mod.set_status(u, "error", reason)
        elif inserted:
            notes.append(f"• {label}: {len(inserted)} Track(s) ergänzt, "
                         f"{len(remaining)} über normalen Import")

    if changed:
        state_mod.save(st)
    return notes


def _import_job(job: FetchJob) -> list[tuple[str, str]]:
    """Run the full non-interactive chain for one fetch job's folder.

    scan -> import (decider auto-accepts; ambiguous units land in review)
    -> asis fallback for review/unmatched units with complete tags
    -> cleanup of the emptied staging folder. Returns (status, label)
    for every unit under the job dir.
    """
    from . import asis as asis_mod
    from . import cleanup as cleanup_mod
    from . import engine
    from . import playlists as playlists_mod
    from . import scan as scan_mod
    from . import state as state_mod

    root = os.path.normpath(job.job_dir)
    print(f"import: scanning {root}")
    # Playlist context: sidecar order/name from the (still present)
    # staging files, item-id snapshot before anything touches the DB —
    # gap-fill in prepare_units writes to beets too, so this comes first.
    pl_specs = playlists_mod.prepare(job)
    ids_before = playlists_mod.snapshot_ids()
    check_rc("Scan", scan_mod.cmd_scan(root))

    # Gap-aware pre-pass: album already in the library -> only missing
    # tracks stay in the unit; single-track units (no such album) become
    # singletons -> Singles\ path, not a one-track "album" folder.
    playlist = pl_specs or playlists_mod.is_playlist_query(job.query)
    prep_notes = prepare_units(root, playlist_dirs=[root] if playlist else [])
    job.prep_notes = prep_notes
    for note in prep_notes:
        print(f"import: {note}")

    print("import: running import (musicbrainz chain)")
    check_rc("Import", engine.cmd_import(only=root))
    print("import: asis fallback for review/unmatched units")
    check_rc("As-is", asis_mod.cmd_asis(only=root, automatic=True))
    # beets already removes emptied source dirs after the move; cleanup
    # only has work left when files remained (corrupt leftovers, .nfo junk).
    if os.path.isdir(root):
        cleanup_mod.cmd_cleanup(root=root)

    st = state_mod.load()
    outcomes = []
    root_key = os.path.normcase(root)
    albums: list[tuple[str, str]] = []
    for key, u in sorted(state_mod.units(st).items()):
        k = state_mod.norm_key(key)
        if not state_mod.path_under(k, root_key):
            continue
        outcomes.append((u.get("status", "?"), _imported_label(u)))
        # A gap-only import has consumed the whole file list and already
        # ran per-ID backfills. A name query could touch another edition.
        if (u.get("status") in ("auto", "asis") and not u.get("singleton")
                and u.get("files") and not u.get("split_into_singletons")):
            # as-is units carry identity in `guessed`/`candidates` (chosen
            # is null); auto album units in file_results->chosen.
            c = (u.get("chosen")
                 or ((u.get("file_results") or [{}])[0].get("chosen"))
                 or (u.get("candidates") or [{}])[0]
                 or {})
            g = u.get("guessed") or {}
            artist = c.get("artist") or g.get("artist")
            album = c.get("album") or g.get("album")
            if album:
                albums.append((artist or "", album))

    # As-is imports skip the autotag pipeline's art/genre stages; the files
    # carry embedded covers from the downloaders, but the album row still
    # wants genres and a cover file. Both backfills only fill gaps.
    if albums:
        print("import: enriching art/genre for imported albums")
        enrich_albums(albums)

    counts: dict[str, int] = {}
    for status, _ in outcomes:
        counts[status] = counts.get(status, 0) + 1
    print("import outcome:", ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    for status, label in outcomes:
        print(f"  [{status}] {label}")
    job.outcomes = outcomes
    after = playlists_mod.snapshot_ids()
    if ids_before is not None and after is not None:
        job.added = len(after - ids_before)
    # map playlist entries to their final library paths -> m3u + state
    # (never fails the import; bot/cli upload it after the plex refresh)
    job.playlists = playlists_mod.build(job, pl_specs, ids_before)
    return outcomes


def enrich_albums(albums: list[tuple[str, str]]) -> None:
    """Targeted lastgenre + fetchart backfill for freshly imported albums."""
    # bootstrap() (not yet run when called standalone) puts bin/ with
    # ffmpeg on PATH; without it replaygain dies at plugin init and beets
    # swallows the error (2.13 plugin behavior) without running anything.
    bootstrap()
    env = dict(os.environ)

    for artist, album in dict.fromkeys(albums):
        # NOTE: beets treats quotes inside a query value literally
        # (albumartist:"X" matches nothing) — pass values unquoted, one
        # argv element each.
        query = [f"album:{album}"]
        if artist:
            query.insert(0, f"albumartist:{artist}")
        for what in ("lastgenre", "fetchart"):
            try:
                r = subprocess.run(
                    [sys.executable, "-m", "beets", what, *query],
                    env=env, capture_output=True, text=True,
                    errors="replace", timeout=600,
                )
            except subprocess.TimeoutExpired:
                print(f"  {what} backfill timed out for {artist} - {album}")
                continue
            if r.returncode != 0:
                err = (r.stderr or r.stdout or "").strip()[:120]
                print(f"  {what} backfill failed for {artist} - {album}: {err}")


def summarize_job(job: "FetchJob") -> str:
    """One-paragraph result summary (bot messages, session reports)."""
    from . import playlists as playlists_mod

    lines = [f"{job.query}"]
    lines.append(f"{len(job.files)} Track(s) heruntergeladen")
    failed = len(job.errors)
    if failed:
        lines.append(f"{failed} Fehler/fehlgeschlagene Track(s) — Log: {job.log_path}")
    if job.timed_out:
        lines.append("Zeitlimit erreicht, Job wurde abgebrochen")
    lines.extend(f"⚠️ {w}" for w in job.warnings)
    lines.extend(job.prep_notes)
    for status, label in job.outcomes:
        note = {
            "auto": "importiert (MusicBrainz-Match)",
            "asis": "importiert (eigene Tags)",
            "duplicate": "Duplikat — bessere Kopie existierte schon",
        }.get(status, f"Status {status} — liegt weiter in _incoming")
        if not job.added and status in ("auto", "asis", "review-apply"):
            note = f"Status {status} — kein beets-Zugang bestätigt"
        lines.append(f"• {label}: {note}")
    if job.playlists and not job.files:
        lines.append("Playlist aus dem vorhandenen Bestand erstellt.")
    elif not job.outcomes and not job.prep_notes:
        lines.append("kein Import (nichts Klassifizierbares heruntergeladen)")
    for pl in job.playlists:
        lines.append(f"🎵 {playlists_mod.summarize(pl)}")
    return "\n".join(lines)
