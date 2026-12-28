"""Interrupt real quarantine operations on disposable files (Story 12.8)."""
import csv
import errno
import os
import shutil
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import guard, paths, trash


def rows():
    with (target / "manifest.csv").open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def interrupt(src, dst):
    if Path(src).name == "b.mp3":
        raise OSError(errno.ENOSPC, "disk full")
    return move(src, dst)


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    target = root / "_trash"
    paths._config_data = lambda: {"directory": tmp, "musik": {
        "trash_dir": str(target), "state_dir": str(root / "state")}}
    guard.db_rows_under = lambda *a, **kw: []
    a, b = root / "a.mp3", root / "b.mp3"
    a.write_bytes(b"a")
    b.write_bytes(b"b")
    move = shutil.move
    with patch.object(shutil, "move", interrupt):
        try:
            trash.trash_files([str(a), str(b)], "duplicate")
        except OSError as exc:
            assert exc.errno == errno.ENOSPC
        else:
            raise AssertionError("expected ENOSPC")
    assert not a.exists() and b.exists()
    assert (target / "manifest.csv").exists(), "first move has no receipt"
    assert len(rows()) == 1 and rows()[0]["original_path"] == str(a)
    for _ in range(2):
        trash.trash_files([str(a), str(b)], "duplicate")
    assert len(rows()) == 2


@contextmanager
def interrupted():
    try:
        yield
    except OSError as exc:
        assert exc.errno == errno.ENOSPC, exc
    else:
        raise AssertionError("fault was not reached")


def fail(*args):
    raise OSError(errno.ENOSPC, "disk full")


journal = trash.journal
for stage in ("before", "after", "csv", "partial", "committed"):
    for index in (0, 1):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "_trash"
            files = [root / "a.mp3", root / "b.mp3"]
            for f in files:
                f.write_bytes(f.name.encode())
            filenames = list(map(str, files))
            confirm = journal.confirm

            def fault_move(src, dst):
                intent = journal.pending()
                assert intent["id"] and intent["source"] == src and intent["target"] == dst
                if src == filenames[index] and stage == "before":
                    fail()
                move(src, dst)
                if src == filenames[index] and stage == "after":
                    fail()

            def fault_csv(data):
                if data["source"] == filenames[index]:
                    if stage == "csv":
                        fail()
                    if stage in ("partial", "committed"):
                        with patch.object(journal, "clear", fail), interrupted():
                            confirm(data)
                        if stage == "partial":
                            with journal.manifest().open("r+b") as fh:
                                fh.truncate(fh.seek(0, 2) - 7)
                        fail()
                confirm(data)

            with patch.object(shutil, "move", fault_move), patch.object(
                    journal, "confirm", fault_csv), interrupted():
                trash.trash_files(filenames, "duplicate", "test, ä\nline")
            for _ in range(2):
                trash.trash_files(filenames, "duplicate")
                receipts = rows()
                assert [r["original_path"] for r in receipts] == filenames
                assert len({r["detail"].split(" | op=")[1] for r in receipts}) == 2
                for r in receipts:
                    assert Path(r["trash_path"]).read_bytes() == Path(r["original_path"]).name.encode()
                assert journal.pending() is None

for stage in ("partial", "csv", "committed", "orphan", "changed", "ambiguous"):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        target = root / "_trash"
        tracks = [root / "a.mp3", root / "b.mp3"]
        for track in tracks:
            track.write_bytes(b"music")
        if stage == "ambiguous":
            with patch.object(shutil, "move", shutil.copy2):
                try:
                    trash.trash_files([str(tracks[0])], "duplicate")
                except OSError:
                    pass
            for _ in range(2):
                assert trash.empty_trash("snap") == 1
                assert tracks[0].exists() and Path(journal.pending()["target"]).exists()
            continue
        moved = list(map(Path, trash.trash_files(list(map(str, tracks)), "duplicate")))
        if stage in ("changed", "orphan"):
            bad = moved[0] if stage == "changed" else moved[0].with_name("unknown")
            bad.write_bytes(b"other")
            assert trash.empty_trash("snap") == 1
            assert bad.exists() and all(p.exists() for p in moved)
            continue
        if stage == "partial":
            unlink = Path.unlink

            def partial(path):
                unlink(path)
                fail()

            with patch.object(Path, "unlink", partial):
                assert trash.empty_trash("snap") == 1
            assert sum(p.exists() for p in moved) == 1
        else:
            with patch.object(journal, "confirm" if stage == "csv" else "clear", fail):
                assert trash.empty_trash("snap") == 1
            assert not any(p.exists() for p in moved)
        assert trash.empty_trash("other") == 1
        for _ in range(2):
            assert trash.empty_trash("snap") == 0
            assert [r["reason"] for r in rows()] == ["duplicate", "duplicate", "purged"]
            assert journal.pending() is None
print("quarantine interruption and replay checks passed")
