"""One durable in-flight operation per quarantine, serialized across writers."""

import contextlib
import csv
import hashlib
import io
import json
import os
import stat
import tempfile
import time
import uuid
from contextvars import ContextVar
from pathlib import Path

from . import paths
from .paths import sync_dir

HEADER = ["timestamp", "reason", "original_path", "trash_path", "detail"]
PURGED = "purged"
_locked_root = ContextVar("quarantine_root", default=None)


def root():
    # Configuration can be reloaded between operations. Never change
    # journal/manifest paths in the middle of one locked operation.
    return _locked_root.get() or Path(paths.trash_path()).absolute()


def pending_path():
    return root() / ".pending.json"


def manifest():
    return root() / "manifest.csv"


def regular(path):
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise OSError(f"unsafe quarantine file: {path}")
    return True


def file_version(path):
    """JSON-stable identity for a file observed before a later move."""
    st = os.lstat(path)
    return [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns]


def digest(path):
    if not regular(path):
        raise FileNotFoundError(path)
    checksum = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(chunk)
    return checksum.hexdigest()


@contextlib.contextmanager
def locked():
    # Imports can already own ingest.lock. A distinct file serializes all
    # manifest writers without taking that outer lock recursively.
    name = Path(paths.trash_dir()).absolute() / ".trash.lock"
    regular(name)
    with name.open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        token = _locked_root.set(name.parent)
        try:
            yield
        finally:
            _locked_root.reset(token)


def switch_path():
    return root() / ".switch.json"


def pending(name=None):
    name = name or pending_path()
    if not regular(name):
        return None
    data = json.loads(name.read_bytes())
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError(f"unknown quarantine journal: {name}")
    return data


def prepare(reason, source, target, detail, **metadata):
    """Persist the exact CSV record and its byte offset before changing files."""
    path = manifest()
    offset = 0
    if regular(path):
        with path.open("rb") as fh:
            offset = fh.seek(0, os.SEEK_END)
            if offset:
                fh.seek(-1, os.SEEK_END)
                if fh.read() != b"\n":
                    raise ValueError("incomplete manifest without journal")
    op = uuid.uuid4().hex
    data = dict(version=1, id=op, reason=reason, source=str(source),
                target=str(target), offset=offset, detail=detail,
                timestamp=time.strftime("%Y-%m-%d %H:%M:%S"), **metadata)
    _persist(pending_path(), data)
    return data


def _persist(name, data):
    if regular(name):
        raise OSError("unfinished quarantine operation")
    tmp = tempfile.NamedTemporaryFile(dir=name.parent, delete=False)
    try:
        with tmp:
            tmp.write(json.dumps(data).encode())
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp.name, name)
    except BaseException:
        Path(tmp.name).unlink(missing_ok=True)
        raise
    sync_dir(name.parent)


def begin_switch(kind, **fields):
    """The ingest lock spans the switch. Each move still has its own intent."""
    data = dict(version=1, id=uuid.uuid4().hex, kind=kind, **fields)
    with locked():
        if recover_move():
            raise OSError("unfinished quarantine purge")
        _persist(switch_path(), data)
    return data


def end_switch(data):
    with locked():
        if pending(switch_path()) != data:
            raise ValueError("replacement journal changed")
        clear(switch_path())


def clear(name=None):
    name = name or pending_path()
    name.unlink()
    sync_dir(name.parent)


def confirm(data):
    """A crash may have left any prefix, including the complete CSV row."""
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    if not data["offset"]:
        writer.writerow(HEADER)
    suffix = " | op=" + data["id"]
    if "sha256" in data:
        suffix += " sha256=" + data["sha256"]
    writer.writerow([data["timestamp"], data["reason"], data["source"],
                     data["target"], data["detail"] + suffix])
    record = out.getvalue().encode("utf-8" if data["offset"] else "utf-8-sig")
    path = manifest()
    regular(path)
    with path.open("a+b") as fh:
        if fh.seek(0, os.SEEK_END) < data["offset"]:
            raise ValueError("manifest shortened during quarantine operation")
        fh.seek(data["offset"])
        tail = fh.read(len(record) + 1)
        if not record.startswith(tail):
            raise ValueError("manifest conflicts with pending operation")
        fh.seek(0, os.SEEK_END)
        fh.write(record[len(tail):])
        fh.flush()
        os.fsync(fh.fileno())
    sync_dir(path.parent)
    clear()


def recover_move():
    """Never infer success from absence alone, or replay a filesystem move."""
    data = pending()
    if data is None or data["reason"] == PURGED:
        return data
    source, target = Path(data["source"]), Path(data["target"])
    if regular(target):
        finish_move(data)
    elif regular(source) and digest(source) == data["sha256"]:
        clear()  # never moved, caller can retry normally
    else:
        raise ValueError(f"cannot reconcile quarantine move {source} -> {target}")
    return None


def finish_move(data):
    source, target = Path(data["source"]), Path(data["target"])
    if regular(source) or digest(target) != data["sha256"]:
        raise OSError(f"ambiguous quarantine move {source} -> {target}")
    with target.open("r+b" if os.name == "nt" else "rb") as fh:
        os.fsync(fh.fileno())
    sync_dir(target.parent)
    if source.parent.exists():
        sync_dir(source.parent)
    confirm(data)
