"""6.12: exercise both entry points without touching the configured library."""
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from io import StringIO
from itertools import product
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from unittest.mock import Mock, patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import paths, cli, dedupe, engine, plex, trash
from _smoke_support import lent_config_yaml


def matrix():
    for via_cli, fingerprint, dry, apply in product((False, True), repeat=4):
        argv = ["dedupe"]
        if fingerprint:
            argv.append("--fingerprint")
        if dry:
            argv.append("--dry-run")
        if apply:
            argv.append("--apply")
        lib = Mock()
        lib.albums.return_value = []
        lib.items.return_value = []
        with patch.object(engine, "open_library", return_value=lib) as live, \
                patch.object(engine, "library_snapshot",
                             return_value=nullcontext(lib)) as snapshot, \
                patch.object(dedupe, "_dedupe_fingerprint", return_value=0) as fp, \
                patch.object(paths, "ingest_lock", return_value=nullcontext(True)) as lock, \
                patch.object(plex, "run_with_sync", side_effect=lambda fn, *a, **kw: fn(*a)) as sync, \
                redirect_stderr(StringIO()) as errors, redirect_stdout(StringIO()):
            try:
                rc = (cli.main(argv) if via_cli else
                      dedupe.cmd_dedupe(dry_run=dry, fingerprint=fingerprint, apply=apply))
            except SystemExit as exc:
                assert via_cli and dry and apply and exc.code == 2, argv
                assert all(flag in errors.getvalue() for flag in ("--dry-run", "--apply"))
            except ValueError as exc:
                assert not via_cli and dry and apply, argv
                assert all(flag in str(exc) for flag in ("--dry-run", "--apply"))
            else:
                assert not (dry and apply), (argv, fp.call_args)
                assert rc == 0
                assert live.call_count == int(not dry)
                assert snapshot.call_count == int(dry)
                if fingerprint:
                    fp.assert_called_once_with(lib, apply=apply)
                else:
                    fp.assert_not_called()
                    lib.albums.assert_called_once_with()
            if dry:
                sync.assert_not_called()
                lock.assert_not_called()
            if dry and apply:
                live.assert_not_called()
                snapshot.assert_not_called()
                fp.assert_not_called()
                assert not lib.mock_calls
            if via_cli and fingerprint and apply and not dry:
                lock.assert_called_once()
                sync.assert_called_once()


def actual_report(root):
    from beets import config
    from beets.library import Item
    from musik import trash_journal as journal

    database = root / "test #1.db"
    config["library"] = str(database)
    config["directory"] = str(root)
    try:
        dedupe.cmd_dedupe(dry_run=True)
    except sqlite3.OperationalError:
        assert not database.exists()
    else:
        raise AssertionError("dry-run opened a missing library")
    lib = engine.open_library()
    files = []
    try:
        for folder in ("first", "second"):
            path = root / folder / "test.wav"
            path.parent.mkdir()
            with wave.open(str(path), "wb") as stream:
                stream.setparams((1, 2, 8000, 0, "NONE", ""))
                stream.writeframes(bytes(16000))
            files.append(path)
            item = Item.from_path(os.fsencode(path))
            item.artist, item.title = "Artist", "Title"
            item["acoustid_fingerprint"] = "same-complete-test-fingerprint"
            lib.add(item)
    finally:
        lib._close()

    # Leave committed rows in WAL. A plain filesystem copy would miss them.
    db = sqlite3.connect(database)
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("UPDATE items SET title='Visible from WAL'")
        db.commit()
        files.extend([database, Path(str(database) + "-wal")])
        before = {p: p.read_bytes() for p in files}
        with patch.object(journal, "pending") as pending, \
                patch.object(journal, "begin_switch") as begin, \
                patch.object(trash, "trash_files") as move, \
                patch.object(Item, "remove") as remove, patch.object(Item, "store") as store, \
                patch.object(plex, "run_with_sync") as sync, redirect_stdout(StringIO()) as out:
            assert cli.main(["dedupe", "--dry-run"]) == 0
            assert cli.main(["dedupe", "--fingerprint", "--dry-run"]) == 0
            assert "Visible from WAL" in out.getvalue(), out.getvalue()
            for spy in (pending, begin, move, remove, store, sync):
                spy.assert_not_called()
        assert all(p.read_bytes() == contents for p, contents in before.items())
    finally:
        db.close()


with tempfile.TemporaryDirectory() as tmp, lent_config_yaml(tmp):
    matrix()
    actual_report(Path(tmp))
print("6.12: 16 flag combinations and isolated WAL reports OK")
