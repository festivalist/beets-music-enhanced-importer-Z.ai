"""Project layout and beets bootstrap.

Sets BEETSDIR so beets picks up this project's config.yaml (and finds
discogs_token.json next to it), and points pyacoustid at the bundled
fpcalc.exe. Must run before `import beets` anywhere in the process.
"""

import contextlib
import errno
import os
import socket
import time

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# MUSIK_CONFIG_FILE: the smoke runner points this at a path that does not
# exist, so a local suite run sees what CI sees — no config.yaml of the
# machine, hence no real library a smoke could ever write into.
CONFIG_FILE = (os.environ.get("MUSIK_CONFIG_FILE")
               or os.path.join(PROJECT_DIR, "config.yaml"))
DISCOGS_TOKEN_FILE = os.path.join(PROJECT_DIR, "discogs_token.json")
BIN_DIR = os.path.join(PROJECT_DIR, "bin")
FPCALC = os.path.join(BIN_DIR, "fpcalc.exe")

DEFAULT_STATE_DIR = os.path.join(PROJECT_DIR, "state")
DEFAULT_REPORTS_DIR = os.path.join(PROJECT_DIR, "reports")

_bootstrapped = False


def sync_dir(folder):
    """Make directory entry changes durable where directory fsync is supported."""
    if os.name != "nt":
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def bootstrap() -> None:
    global _bootstrapped
    if _bootstrapped:
        return
    _bootstrapped = True

    # Force this project's beets config; the tool owns the beets setup.
    os.environ["BEETSDIR"] = PROJECT_DIR
    if os.path.isfile(FPCALC):
        os.environ["FPCALC"] = FPCALC
    # replaygain's ffmpeg backend resolves 'ffmpeg' via PATH; put the
    # bundled one first so imports and backfills work without a system-wide
    # ffmpeg installation. Inherited by every subprocess we spawn.
    if os.path.isdir(BIN_DIR):
        os.environ["PATH"] = BIN_DIR + os.pathsep + os.environ.get("PATH", "")
    # Bound every TCP operation process-wide. Not all metadata sources
    # set an explicit requests timeout (musicbrainzngs does not); without
    # this a stalled connection hangs the import forever instead of
    # surfacing as a retryable network error.
    socket.setdefaulttimeout(30)


_YAML_CACHE: dict = {"mtime": None, "data": None}


def _config_data() -> dict:
    """Komplette config.yaml geparst, pro Prozess gecacht (mtime-gate):
    Endpoint-/Monitor-Pfade rufen das pro Anfrage hunderte Male auf —
    yaml.safe_load je Aufruf trieb den HTTP-Handler in CPU-Sättigung
    (Befund 2026-10-20, Story 9.7: Monitor-Tab leer, Endpoint-Timeouts).
    Ein Config-Edit greift trotzdem sofort weiter (mtime-Vergleich vor
    jedem Zugriff)."""
    import yaml

    try:
        mt = os.path.getmtime(CONFIG_FILE)
    except OSError:
        mt = None
    if _YAML_CACHE["data"] is None or mt != _YAML_CACHE["mtime"]:
        try:
            with open(CONFIG_FILE, encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
        except OSError:
            # Fehlendes config.yaml (frischer Checkout, CI, Pre-Setup):
            # Leser arbeiten mit den Defaults; echte CLI-Befehle gate't
            # cli.main() über das Setup-Wizard (Story 6.6/6.3-Fund).
            data = {}
        _YAML_CACHE["data"] = data
        _YAML_CACHE["mtime"] = mt
    return _YAML_CACHE["data"]


def _musik_config() -> dict:
    """Read the `musik:` section of config.yaml (plain yaml, no beets)."""
    return _config_data().get("musik") or {}


def musik_config() -> dict:
    import copy

    # Kopie: die setdefaults unten (und Aufrufer) dürfen den Prozess-
    # Cache nicht mutieren.
    cfg = copy.deepcopy(_musik_config())
    cfg.setdefault(
        "trash_dir", os.path.join(cfg_dir_default_trash(), "_trash")
    )
    cfg.setdefault("state_dir", DEFAULT_STATE_DIR)
    cfg.setdefault("reports_dir", DEFAULT_REPORTS_DIR)
    cfg.setdefault("auto_accept_distance", 0.08)
    cfg.setdefault("review_candidates", 3)
    cfg.setdefault("retry_rounds", 2)
    cfg.setdefault("retry_cooldown_seconds", 20)
    return cfg


def cfg_dir_default_trash() -> str:
    home = os.path.expanduser("~")
    return os.path.join(home, "Music")


def state_dir() -> str:
    return musik_config()["state_dir"]


def reports_dir() -> str:
    d = musik_config()["reports_dir"]
    os.makedirs(d, exist_ok=True)
    return d


def trash_path() -> str:
    """The configured quarantine folder — looked up, never created here
    (`trash_dir()` creates it)."""
    return musik_config()["trash_dir"]


def trash_dir() -> str:
    d = trash_path()
    os.makedirs(d, exist_ok=True)
    return d


def library_root() -> str:
    """The beets `directory:` from config.yaml (plain yaml, no beets)."""
    return _config_data().get("directory") or os.path.join(
        os.path.expanduser("~"), "Music")


def incoming_path() -> str:
    """Staging root for remote downloads (`musik fetch`) — looked up,
    never created here (`incoming_dir()` creates it)."""
    return musik_config().get("incoming_dir") or os.path.join(library_root(), "_incoming")


def incoming_dir() -> str:
    d = incoming_path()
    os.makedirs(d, exist_ok=True)
    return d


def _try_lock(fh) -> bool:
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
            raise
        return False
    return True


@contextlib.contextmanager
def file_lock(path: str, wait: float = 0.0):
    """Non-reentrant file lock, released by the OS even on process death."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    deadline = time.monotonic() + wait
    with open(path, "a+b") as fh:
        while not _try_lock(fh):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                yield False
                return
            time.sleep(min(remaining, 0.025))
        yield True


@contextlib.contextmanager
def ingest_lock(wait: float = 0.0):
    """Hold the ingest lockfile while the block runs — the one the timer
    wraps `musik ingest` in and the bot takes for its actions, so two
    writers never touch the library at once. Yields False when the lock
    stays busy (waited up to `wait` seconds); without fcntl (Windows)
    there is no lock and nothing competes."""
    try:
        import fcntl
    except ImportError:
        yield True
        return
    lock_path = os.path.join(state_dir(), "ingest.lock")
    os.makedirs(os.path.dirname(lock_path), exist_ok=True)
    fh = open(lock_path, "a+")
    try:
        deadline = time.monotonic() + wait
        while True:
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    yield False
                    return
                time.sleep(1)
        try:
            yield True
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)
    finally:
        fh.close()
